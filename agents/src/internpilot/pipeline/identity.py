"""Job identity, canonical URLs and change detection for discovery (InternPilot 2.0).

A posting is identified by employer, requisition id, location and canonical URL. Two records are the same posting when
they share an ATS identity, or the same employer + requisition id + location, or the same canonical URL. Every
observation is kept as a timestamped snapshot so that a later run can tell new, changed, reopened and closed postings
apart. Read-only: nothing here fetches anything.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata
from dataclasses import dataclass
from typing import Literal
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

TRACKING_PARAMS = re.compile(
    r"^(utm_.*|gh_src|source|src|ref|referrer|referer|channel|lever-source(?:\[\])?|lever-origin|trk|trackingid"
    r"|mc_cid|mc_eid|fbclid|gclid|msclkid|igshid)$",
    re.IGNORECASE,
)
_ATS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("greenhouse", re.compile(r"^(?:boards|job-boards)(?:\.eu)?\.greenhouse\.io/(?P<site>[^/]+)/jobs/(?P<id>\d+)")),
    ("lever", re.compile(r"^jobs(?:\.eu)?\.lever\.co/(?P<site>[^/]+)/(?P<id>[0-9a-fA-F-]{36})")),
    ("workable", re.compile(r"^apply\.workable\.com/(?P<site>[^/]+)/j/(?P<id>[0-9A-Za-z]+)")),
)
ChangeKind = Literal["new", "unchanged", "changed", "reopened", "closed"]


def canonical_url(url: str) -> str:
    """https only; lower-case host; no fragment, default port or tracking parameters; stable parameter order."""
    parts = urlsplit(url.strip())
    if parts.scheme.lower() != "https" or not parts.hostname:
        raise ValueError("an official posting URL must be https with a host")
    host = parts.hostname.lower()
    if parts.port not in (None, 443):
        host = f"{host}:{parts.port}"
    path = re.sub(r"/{2,}", "/", parts.path) or "/"
    if len(path) > 1:
        path = path.rstrip("/")
    query = urlencode(sorted((k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
                             if not TRACKING_PARAMS.match(k)))
    return urlunsplit(("https", host, path, query, ""))


def ats_identity(url: str) -> tuple[str, str, str] | None:
    """(provider, site, job id) for the ATS boards whose public URLs carry a stable id; otherwise ``None``."""
    c = canonical_url(url)
    rest = c[len("https://"):]
    for provider, rx in _ATS:
        m = rx.match(rest)
        if m:
            return provider, m.group("site").lower(), m.group("id").lower() if provider == "lever" else m.group("id")
    return None


def norm_text(s: str | None) -> str:
    s = unicodedata.normalize("NFKC", s or "").lower()
    s = re.sub(r"[^\w\s]", " ", s, flags=re.UNICODE)
    return re.sub(r"\s+", " ", s).strip()


def _sha(*parts: str) -> str:
    return hashlib.sha256("\x1f".join(parts).encode()).hexdigest()


@dataclass(frozen=True)
class JobIdentity:
    canonical_key: str            # provider:site:id, req:employer:requisition or url:employer:hash
    identity_sha256: str          # employer | requisition id | location | canonical URL
    employer: str
    requisition_id: str | None
    location: str
    url: str
    basis: Literal["ats", "requisition", "url"]

    def same_posting(self, other: JobIdentity) -> bool:
        if self.canonical_key == other.canonical_key or self.url == other.url:
            return True
        return bool(self.requisition_id) and (self.employer, self.requisition_id, self.location) == (
            other.employer, other.requisition_id, other.location)


def job_identity(employer: str, requisition_id: str | None, location: str | None, url: str) -> JobIdentity:
    emp, loc, curl = norm_text(employer), norm_text(location), canonical_url(url)
    if not emp:
        raise ValueError("employer is required for a job identity")
    req = re.sub(r"\s+", "", requisition_id).lower() if requisition_id and requisition_id.strip() else None
    ats = ats_identity(curl)
    if ats:
        key, basis = f"{ats[0]}:{ats[1]}:{ats[2]}", "ats"
    elif req:
        key, basis = f"req:{emp.replace(' ', '-')}:{req}", "requisition"
    else:
        key, basis = f"url:{emp.replace(' ', '-')}:{_sha(curl)[:16]}", "url"
    return JobIdentity(key, _sha(emp, req or "", loc, curl), emp, req, loc, curl, basis)  # type: ignore[arg-type]


@dataclass(frozen=True)
class Snapshot:
    """One timestamped observation of a posting. ``listed`` False means a successful read did not show it."""

    canonical_key: str
    observed_at: str
    source_url: str
    listed: bool
    title: str = ""
    location: str = ""
    description_sha256: str | None = None
    source_updated_at: str | None = None

    @property
    def content_sha256(self) -> str:
        return _sha(norm_text(self.title), norm_text(self.location), self.description_sha256 or "")


@dataclass(frozen=True)
class Change:
    kind: ChangeKind
    fields: tuple[str, ...] = ()


def detect_change(previous: Snapshot | None, current: Snapshot) -> Change:
    """Compare the latest stored snapshot with a new successful observation of the same posting."""
    if previous is not None and previous.canonical_key != current.canonical_key:
        raise ValueError("snapshots belong to different postings")
    if previous is None:
        return Change("new" if current.listed else "closed")
    if not current.listed:
        return Change("closed" if previous.listed else "unchanged")
    if not previous.listed:
        return Change("reopened")
    fields = tuple(name for name, a, b in (
        ("title", norm_text(previous.title), norm_text(current.title)),
        ("location", norm_text(previous.location), norm_text(current.location)),
        ("description", previous.description_sha256, current.description_sha256),
    ) if a != b)
    return Change("changed", fields) if fields else Change("unchanged")
