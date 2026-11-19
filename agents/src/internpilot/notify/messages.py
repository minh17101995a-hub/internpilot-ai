"""Message templates and idempotency keys. Pure functions: structured input in, a finished message out."""

from __future__ import annotations

import hashlib
import html
import re
from dataclasses import dataclass
from urllib.parse import urlsplit

MAX_ITEMS = 15
_SECRET_QUERY = re.compile(r"(^|[?&])(token|signature|sig|x-amz-[\w-]+|expires|key|apikey|api_key|access_token)=", re.IGNORECASE)
_STORAGE_HOST = re.compile(r"(supabase\.co/storage|/storage/v1/|amazonaws\.com|blob\.core\.windows\.net|storage\.googleapis\.com)",
                           re.IGNORECASE)


class NotifyBlocked(Exception):
    """The message must not be built or sent (failed QA, unsafe link, missing evidence)."""

    def __init__(self, code: str, message: str):
        super().__init__(f"{code}: {message}")
        self.code = code


@dataclass(frozen=True)
class OpportunityItem:
    job_key: str
    employer: str
    role: str
    score: float
    fit: str                      # one or two sentences from the evaluation; never CV text
    conditions: tuple[str, ...]   # what is still open (owner review, employer declarations, ...)
    jd_url: str                   # the employer's official posting
    review_path: str              # path inside the authenticated app, e.g. /jobs/<id>
    earlier_record: str = ""      # the owner's history record for this role, e.g. "GCP-01 (CV prepared, not submitted)"


@dataclass(frozen=True)
class DigestInput:
    owner_ref: str                # opaque owner reference (never an email address)
    local_date: str               # YYYY-MM-DD in the schedule's time zone
    app_base_url: str
    items: tuple[OpportunityItem, ...]
    already_notified: frozenset[str] = frozenset()
    scanned: int = 0
    excluded: int = 0


@dataclass(frozen=True)
class CvReadyInput:
    owner_ref: str
    app_base_url: str
    job_key: str
    employer: str
    role: str
    resume_version: int
    cv_sha256: str
    qa_status: str
    jd_url: str
    review_path: str              # /review/<package id>: the app checks the session, then issues a short-lived link
    conditions: tuple[str, ...] = ()


@dataclass(frozen=True)
class Message:
    kind: str                     # daily_digest | cv_ready
    idempotency_key: str
    subject: str
    text: str
    html: str
    job_keys: tuple[str, ...]

    @property
    def payload_sha256(self) -> str:
        return hashlib.sha256((self.subject + "\x1f" + self.text).encode()).hexdigest()


def _key(*parts: object) -> str:
    return hashlib.sha256("\x1f".join(str(p) for p in parts).encode()).hexdigest()


def official_link(url: str) -> str:
    p = urlsplit(url)
    if p.scheme != "https" or not p.hostname:
        raise NotifyBlocked("UNSAFE_LINK", "the posting link must be an https address")
    if _SECRET_QUERY.search(p.query) or _STORAGE_HOST.search(url):
        raise NotifyBlocked("UNSAFE_LINK", "the posting link looks like a storage or signed address")
    return url


def app_link(base: str, path: str) -> str:
    """A link into the authenticated app. Never a storage address and never a link that carries a credential."""
    b = urlsplit(base)
    if b.scheme != "https" and b.hostname not in ("localhost", "127.0.0.1"):
        raise NotifyBlocked("UNSAFE_LINK", "APP_BASE_URL must be https (or localhost in development)")
    if not path.startswith("/") or "//" in path or "?" in path or "#" in path or ".." in path:
        raise NotifyBlocked("UNSAFE_LINK", "app links are plain paths without query strings")
    url = base.rstrip("/") + path
    if _STORAGE_HOST.search(url):
        raise NotifyBlocked("UNSAFE_LINK", "a notification never links to storage")
    return url


def _lines(conditions: tuple[str, ...]) -> list[str]:
    return [f"  - {c}" for c in conditions] if conditions else ["  - none recorded"]


def digest_message(d: DigestInput) -> Message | None:
    """The daily digest, or ``None`` when there is nothing new and relevant to report (no email is sent)."""
    fresh = [i for i in d.items if i.job_key not in d.already_notified]
    fresh.sort(key=lambda i: (-i.score, i.employer.lower(), i.job_key))
    if not fresh:
        return None
    shown = fresh[:MAX_ITEMS]
    n = len(fresh)
    subject = f"InternPilot: {n} new relevant {'opportunity' if n == 1 else 'opportunities'} ({d.local_date})"
    text = [f"New relevant opportunities found on {d.local_date}.",
            "Nothing has been applied to. Each item needs your review.", ""]
    rows: list[str] = []
    for i in shown:
        jd, review = official_link(i.jd_url), app_link(d.app_base_url, i.review_path)
        earlier = [f"  Earlier record: {i.earlier_record}"] if i.earlier_record else []
        text += [f"{i.employer}: {i.role} (score {i.score:g}/100)", f"  Fit: {i.fit}", *earlier, "  Still open:", *_lines(i.conditions),
                 f"  Official posting: {jd}", f"  Review in InternPilot (sign-in required): {review}", ""]
        conds = "".join(f"<li>{html.escape(c)}</li>" for c in i.conditions) or "<li>none recorded</li>"
        rows.append(f"<h3>{html.escape(i.employer)}: {html.escape(i.role)} <small>(score {i.score:g}/100)</small></h3>"
                    f"<p>{html.escape(i.fit)}</p>"
                    + (f"<p>Earlier record: {html.escape(i.earlier_record)}</p>" if i.earlier_record else "")
                    + f"<p>Still open:</p><ul>{conds}</ul>"
                    f'<p><a href="{html.escape(jd, quote=True)}">Official posting</a> · '
                    f'<a href="{html.escape(review, quote=True)}">Review in InternPilot</a> (sign-in required)</p>')
    if n > len(shown):
        text.append(f"{n - len(shown)} more in the review queue.")
    footer = (f"Scanned {d.scanned} postings; {d.excluded} excluded on eligibility. The score ranks work to review; "
              "it is not a chance of an offer. InternPilot never submits applications.")
    text.append(footer)
    body = ("<p>Nothing has been applied to. Each item needs your review.</p>" + "".join(rows)
            + (f"<p>{n - len(shown)} more in the review queue.</p>" if n > len(shown) else "") + f"<p><small>{html.escape(footer)}</small></p>")
    return Message("daily_digest", _key("daily_digest", d.owner_ref, d.local_date), subject, "\n".join(text), body,
                   tuple(i.job_key for i in fresh))


def cv_ready_message(c: CvReadyInput) -> Message:
    """Detailed alert for one tailored CV. Refused unless the document passed QA."""
    if c.qa_status != "passed":
        raise NotifyBlocked("QA_NOT_PASSED", "a CV-ready alert is sent only for a document that passed QA")
    if not re.fullmatch(r"[0-9a-f]{64}", c.cv_sha256) or c.resume_version < 1:
        raise NotifyBlocked("EVIDENCE_REQUIRED", "the alert needs the version and hash of the QA-passed PDF")
    jd, review = official_link(c.jd_url), app_link(c.app_base_url, c.review_path)
    subject = f"InternPilot: CV ready for review, {c.employer}: {c.role} (v{c.resume_version})"
    text = [f"A tailored CV passed document QA and is ready for your review: {c.employer}: {c.role}.",
            f"Version {c.resume_version}; PDF fingerprint {c.cv_sha256[:12]}.", "",
            "Still open before you apply:", *_lines(c.conditions), "",
            f"Preview and download (sign-in required): {review}", f"Official posting: {jd}", "",
            ("You apply yourself on the employer's site. InternPilot never submits applications, and opening the "
             "posting does not mark anything as submitted.")]
    conds = "".join(f"<li>{html.escape(x)}</li>" for x in c.conditions) or "<li>none recorded</li>"
    body = (f"<p>A tailored CV passed document QA and is ready for your review: <strong>{html.escape(c.employer)}: "
            f"{html.escape(c.role)}</strong>.</p><p>Version {c.resume_version}; PDF fingerprint {c.cv_sha256[:12]}.</p>"
            f"<p>Still open before you apply:</p><ul>{conds}</ul>"
            f'<p><a href="{html.escape(review, quote=True)}">Preview and download</a> (sign-in required) · '
            f'<a href="{html.escape(jd, quote=True)}">Official posting</a></p>'
            "<p><small>You apply yourself on the employer's site. InternPilot never submits applications.</small></p>")
    return Message("cv_ready", _key("cv_ready", c.owner_ref, c.job_key, c.resume_version, c.cv_sha256), subject,
                   "\n".join(text), body, (c.job_key,))
