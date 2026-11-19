"""History manifest: one record per earlier opportunity, with original identifiers, file hashes and provenance."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from internpilot.pipeline.identity import canonical_url, job_identity, norm_text
from internpilot.pipeline.state import State

Status = Literal["SUBMITTED_USER_CONFIRMED", "CV_PREPARED_NOT_SUBMITTED", "RESEARCHED", "EXCLUDED", "NOT_PURSUED"]
FileKind = Literal["cv_docx", "cv_pdf", "note", "dashboard", "tracker", "report", "other"]
MatchLevel = Literal["exact", "probable"]

# How a historical status sits in the 2.0 state machine. Nothing here is inferred from files.
STATE_OF: dict[str, State] = {
    "SUBMITTED_USER_CONFIRMED": State.SUBMITTED_USER_CONFIRMED,
    "CV_PREPARED_NOT_SUBMITTED": State.READY_FOR_OWNER_REVIEW,
    "RESEARCHED": State.EVALUATED,
    "EXCLUDED": State.INELIGIBLE,
    "NOT_PURSUED": State.REJECTED_BY_OWNER,
}


class HistoryError(Exception):
    """The history manifest is missing, malformed or inconsistent."""


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class HistoryFile(_Model):
    path: str = Field(min_length=1)                 # relative to the private root; the original file name is kept
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    bytes: int = Field(ge=0)
    kind: FileKind

    @model_validator(mode="after")
    def _relative(self) -> HistoryFile:
        if self.path.startswith(("/", "~")) or ".." in Path(self.path).parts:
            raise ValueError("file paths are relative to the private root")
        return self


class OwnerConfirmation(_Model):
    """The owner's own report that an application was submitted. Recorded as reported; not independently verified."""

    reported_on: date
    channel: str = Field(min_length=2)
    submitted_on: date | None = None                # only when the owner stated the date
    verification: Literal["not_independently_verified", "receipt_on_file"] = "not_independently_verified"


class HistoryRecord(_Model):
    record_id: str = Field(pattern=r"^[A-Z0-9][A-Z0-9_-]{1,39}$")
    group: str = Field(min_length=1)
    employer: str = Field(min_length=1)
    role_title: str = Field(min_length=1)
    location: str | None = None
    requisition_id: str | None = None
    posting_url: str | None = Field(default=None, pattern=r"^https://")
    status: Status
    owner_confirmation: OwnerConfirmation | None = None
    exclusion_reason: str | None = None
    files: tuple[HistoryFile, ...] = ()
    evaluation: dict[str, Any] = Field(default_factory=dict)   # recorded findings, as recorded at the time
    conditions: tuple[str, ...] = ()
    provenance: tuple[str, ...] = Field(min_length=1)
    notes: str = ""

    @model_validator(mode="after")
    def _status_rules(self) -> HistoryRecord:
        if self.status == "SUBMITTED_USER_CONFIRMED" and self.owner_confirmation is None:
            raise ValueError(f"{self.record_id}: a submitted status needs the owner's confirmation; files never imply one")
        if self.status != "SUBMITTED_USER_CONFIRMED" and self.owner_confirmation is not None:
            raise ValueError(f"{self.record_id}: an owner confirmation is recorded only with the submitted status")
        if self.status == "EXCLUDED" and not (self.exclusion_reason or "").strip():
            raise ValueError(f"{self.record_id}: an excluded record needs its reason")
        return self

    @property
    def has_cv(self) -> bool:
        return any(f.kind in ("cv_docx", "cv_pdf") for f in self.files)

    def row_sha256(self) -> str:
        body = json.dumps(self.model_dump(mode="json"), sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        return hashlib.sha256(body.encode()).hexdigest()


class MissingFile(_Model):
    name: str
    expected: str
    note: str = ""


class HistoryManifest(_Model):
    schema_version: Literal["1.0"]
    manifest_version: str = Field(min_length=1)
    generated_on: date
    baseline: dict[str, int] = Field(default_factory=dict)     # expected counts, e.g. {"SUBMITTED_USER_CONFIRMED": 16}
    group_baseline: dict[str, int] = Field(default_factory=dict)
    records: tuple[HistoryRecord, ...]
    missing_files: tuple[MissingFile, ...] = ()

    @model_validator(mode="after")
    def _unique(self) -> HistoryManifest:
        ids = [r.record_id for r in self.records]
        dup = sorted({i for i in ids if ids.count(i) > 1})
        if dup:
            raise ValueError(f"duplicate record ids: {dup}")
        return self

    def counts(self) -> dict[str, int]:
        out: dict[str, int] = {}
        for r in self.records:
            out[r.status] = out.get(r.status, 0) + 1
        return dict(sorted(out.items()))

    def group_counts(self) -> dict[str, int]:
        out: dict[str, int] = {}
        for r in self.records:
            out[r.group] = out.get(r.group, 0) + 1
        return dict(sorted(out.items()))

    def baseline_problems(self) -> list[str]:
        c, g = self.counts(), self.group_counts()
        out = [f"status {k}: expected {v}, found {c.get(k, 0)}" for k, v in sorted(self.baseline.items()) if c.get(k, 0) != v]
        out += [f"group {k}: expected {v}, found {g.get(k, 0)}" for k, v in sorted(self.group_baseline.items()) if g.get(k, 0) != v]
        return out

    def sha256(self) -> str:
        body = json.dumps(self.model_dump(mode="json"), sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        return hashlib.sha256(body.encode()).hexdigest()


def load_manifest(path: str | Path) -> HistoryManifest:
    p = Path(path)
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError as e:
        raise HistoryError(f"history manifest not found: {p.name}") from e
    except json.JSONDecodeError as e:
        raise HistoryError(f"history manifest is not valid JSON (line {e.lineno})") from e
    try:
        return HistoryManifest.model_validate(data)
    except ValidationError as e:
        where = "; ".join(".".join(str(x) for x in err["loc"][:3]) + ": " + err["type"] for err in e.errors()[:8])
        raise HistoryError(f"history manifest failed validation ({e.error_count()} problem(s)): {where}") from e


@dataclass(frozen=True)
class FileProblem:
    record_id: str
    path: str
    problem: Literal["missing", "hash_mismatch", "size_mismatch"]


def verify_files(manifest: HistoryManifest, root: str | Path) -> list[FileProblem]:
    """Compare every listed file with the copy under `root`. Read-only: nothing is created, repaired or rewritten."""
    base, out = Path(root), []
    for r in manifest.records:
        for f in r.files:
            p = base / f.path
            if not p.is_file():
                out.append(FileProblem(r.record_id, f.path, "missing"))
            elif p.stat().st_size != f.bytes:
                out.append(FileProblem(r.record_id, f.path, "size_mismatch"))
            elif hashlib.sha256(p.read_bytes()).hexdigest() != f.sha256:
                out.append(FileProblem(r.record_id, f.path, "hash_mismatch"))
    return out


@dataclass(frozen=True)
class HistoryMatch:
    record_id: str
    status: str
    level: MatchLevel
    has_cv: bool

    @property
    def blocks_recommendation(self) -> bool:
        """A role the owner reports as submitted is never recommended again (exact matches only)."""
        return self.level == "exact" and self.status == "SUBMITTED_USER_CONFIRMED"

    @property
    def blocks_new_cv(self) -> bool:
        """An existing package is never replaced or duplicated automatically."""
        return self.level == "exact" and (self.has_cv or self.status in ("SUBMITTED_USER_CONFIRMED", "NOT_PURSUED"))


def _url_key(url: str | None) -> str | None:
    if not url:
        return None
    try:
        return canonical_url(url)
    except ValueError:
        return None


class HistoryIndex:
    """Match a discovered posting to earlier records. Exact = same canonical posting; probable = same employer and title."""

    def __init__(self, records: tuple[HistoryRecord, ...]):
        self._records = records
        self._by_key: dict[str, HistoryRecord] = {}
        self._by_url: dict[str, HistoryRecord] = {}
        self._by_req: dict[tuple[str, str], HistoryRecord] = {}
        self._by_name: dict[tuple[str, str], list[HistoryRecord]] = {}
        for r in records:
            if r.posting_url:
                try:
                    ident = job_identity(r.employer, r.requisition_id, r.location, r.posting_url)
                    self._by_key.setdefault(ident.canonical_key, r)
                except ValueError:
                    pass
                u = _url_key(r.posting_url)
                if u:
                    self._by_url.setdefault(u, r)
            if r.requisition_id:
                self._by_req.setdefault((norm_text(r.employer), r.requisition_id.strip().lower()), r)
            self._by_name.setdefault((norm_text(r.employer), norm_text(r.role_title)), []).append(r)

    @classmethod
    def from_manifest(cls, m: HistoryManifest) -> HistoryIndex:
        return cls(m.records)

    def match(self, *, employer: str, title: str, requisition_id: str | None = None, url: str | None = None,
              location: str | None = None) -> HistoryMatch | None:
        hit: HistoryRecord | None = None
        if url:
            try:
                hit = self._by_key.get(job_identity(employer, requisition_id, location, url).canonical_key)
            except ValueError:
                hit = None
            hit = hit or self._by_url.get(_url_key(url) or "")
        if hit is None and requisition_id:
            hit = self._by_req.get((norm_text(employer), requisition_id.strip().lower()))
        if hit is not None:
            return HistoryMatch(hit.record_id, hit.status, "exact", hit.has_cv)
        same = self._by_name.get((norm_text(employer), norm_text(title)), [])
        if same:
            rank = {"SUBMITTED_USER_CONFIRMED": 0, "CV_PREPARED_NOT_SUBMITTED": 1, "NOT_PURSUED": 2, "EXCLUDED": 3, "RESEARCHED": 4}
            r = min(same, key=lambda x: (rank[x.status], x.record_id))
            return HistoryMatch(r.record_id, r.status, "probable", r.has_cv)
        return None


def _norm_db(s: str) -> str:
    """Same normalisation as apps/web/src/lib/history/match.ts (normaliseText)."""
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", s.lower())).strip()


def _norm_url_db(u: str | None) -> str | None:
    return re.sub(r"/+$", "", re.sub(r"[?#].*$", "", u.lower())) if u else None


def import_plan(manifest: HistoryManifest) -> dict[str, Any]:
    """Rows for `prior_opportunities`, one per record, keyed by the record's own hash so a re-import inserts nothing.

    `submission_state` is always `unknown`: the database accepts a submission only from the signed-in owner with a
    date and a statement (`record_prior_submission`). The plan lists which records the owner reported as submitted so
    they can be confirmed there; it never writes them as submitted.
    """
    rows: list[dict[str, Any]] = []
    for r in manifest.records:
        key: str | None = None
        if r.posting_url:
            try:
                ident = job_identity(r.employer, r.requisition_id, r.location, r.posting_url)
                key = ident.canonical_key if ident.basis == "ats" else None
            except ValueError:
                key = None
        note = {"SUBMITTED_USER_CONFIRMED": "owner-reported as submitted; confirm in History with the date",
                "CV_PREPARED_NOT_SUBMITTED": "CV package prepared; not reported as submitted",
                "RESEARCHED": "researched only", "EXCLUDED": f"excluded: {r.exclusion_reason}",
                "NOT_PURSUED": "not pursued by the owner"}[r.status]
        rows.append({
            "source_ref": r.record_id, "employer": r.employer, "employer_normalized": _norm_db(r.employer),
            "role_title": r.role_title, "title_normalized": _norm_db(r.role_title), "location_claimed": r.location,
            "posting_url": r.posting_url, "posting_url_normalized": _norm_url_db(r.posting_url),
            "ats_requisition_id": r.requisition_id, "canonical_key": key,
            "research_stage": "cv_drafted" if r.has_cv else "researched", "submission_state": "unknown",
            "cv_version_ref": next((Path(f.path).name for f in r.files if f.kind == "cv_pdf"), None),
            "source_snapshot_date": manifest.generated_on.isoformat(), "source_row_sha256": r.row_sha256(),
            "notes": f"[{r.group}] {note}", "pipeline_state": STATE_OF[r.status].value,
        })
    seen: dict[str, str] = {}
    for row in rows:  # two records on one requisition: only the first keeps the unique key, the owner reviews the rest
        k = row["canonical_key"]
        if k and k in seen:
            row["canonical_key"], row["notes"] = None, row["notes"] + f"; same posting as {seen[k]}"
        elif k:
            seen[k] = row["source_ref"]
    return {"plan_version": "1.0", "package_sha256": manifest.sha256(), "manifest_version": manifest.manifest_version,
            "counts": {"rows": len(rows), **manifest.counts()},
            "owner_reported_submitted": sorted(r.record_id for r in manifest.records if r.status == "SUBMITTED_USER_CONFIRMED"),
            "missing_files": [m.model_dump() for m in manifest.missing_files], "rows": rows}


_COLUMNS = ("source_ref", "employer", "employer_normalized", "role_title", "title_normalized", "location_claimed",
            "posting_url", "posting_url_normalized", "ats_requisition_id", "canonical_key", "research_stage",
            "submission_state", "cv_version_ref", "source_snapshot_date", "source_row_sha256", "notes")


def apply_plan(conn: Any, owner_id: Any, plan: dict[str, Any]) -> dict[str, int]:
    """Insert the planned rows. Idempotent: the batch is keyed by the manifest hash and each row by its own hash.

    For a local database or a test harness. A hosted import follows the owner-authorised runbook and is not run here.
    """
    if any(row["submission_state"] != "unknown" for row in plan["rows"]):
        raise HistoryError("an import never writes a submission")
    batch = conn.execute(
        "insert into public.import_batches(owner_id, kind, package_sha256, status, applied_at, counts)"
        " values (%s,'candidate_package',%s,'applied',now(),%s::jsonb)"
        " on conflict (owner_id, package_sha256) do update set status = public.import_batches.status returning id",
        (owner_id, plan["package_sha256"], json.dumps(plan["counts"]))).fetchone()[0]
    inserted = 0
    for row in plan["rows"]:
        cur = conn.execute(
            f"insert into public.prior_opportunities(owner_id, import_batch_id, {', '.join(_COLUMNS)})"
            f" values (%s,%s,{', '.join(['%s'] * len(_COLUMNS))}) on conflict (owner_id, source_row_sha256) do nothing",
            (owner_id, batch, *(row[c] for c in _COLUMNS)))
        inserted += cur.rowcount
    return {"rows": len(plan["rows"]), "inserted": inserted, "already_present": len(plan["rows"]) - inserted}
