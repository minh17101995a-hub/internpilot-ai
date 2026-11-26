"""Owner resolutions: the owner's explicit decisions on held opportunities, in a private append-only file (report 55,
finding 5).

The file lives beside the other private inputs (for example `private/internpilot2/owner_resolutions.json`) and every
daily run reads it, so a decision persists across run folders. Each entry names the posting and the JD snapshot it
was made on: when the posting changes, the entry no longer matches and the role is assessed again. Entries are chained
by SHA-256, so an edited or removed entry makes the file fail to load.

Kinds:
- `resolve`: named blocking checks are settled, with a written reason and a basis. Only the checks in RESOLVABLE can be
  resolved, and only with the bases listed for each. A hard failure ("fail"), a mandatory skill gap (R-SKILL), an
  experience range (R-EXPERIENCE), the language gate, an exclusion-list match, a stale posting and a possible repeat
  of a submitted application are never resolvable here. A resolution is recorded as an owner decision on the
  posting; it never adds a skill or any other fact to the candidate's profile or evidence.
- `reject`: the owner rejects the posting (an owner-only state change).
- `redraft_cv`: the owner asks for a new version of a CV that is waiting for review. The run makes it only when the
  CV's content would change; an unchanged CV is not made again.
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from internpilot.pipeline.state import MIN_REASON
from internpilot.screening.requirements import Check

Kind = Literal["resolve", "reject", "redraft_cv"]
Basis = Literal["employer_confirmation", "owner_fact", "owner_accepts_gap"]
BASIS_WORDS: dict[str, str] = {"employer_confirmation": "the employer confirmed", "owner_fact": "a fact you confirmed",
                               "owner_accepts_gap": "you accept this open point"}
# the blocking checks an owner may resolve, and the bases each accepts. Anything else is never resolvable here.
RESOLVABLE: dict[str, frozenset[str]] = {
    "R-PERIOD": frozenset({"employer_confirmation", "owner_fact", "owner_accepts_gap"}),
    "R-DEGREE": frozenset({"employer_confirmation", "owner_fact"}),
    "R-SCHOOL": frozenset({"employer_confirmation", "owner_fact"}),
    # a stated graduation cohort is the employer's eligibility condition: never settled by accepting the gap
    "R-COHORT": frozenset({"employer_confirmation", "owner_fact"}),
    "R-LOCATION": frozenset({"employer_confirmation"}),
    "R-ACADEMIC": frozenset({"employer_confirmation", "owner_fact"}),
    "R-CLEARANCE": frozenset({"employer_confirmation", "owner_fact"}),
    "R-AUTH": frozenset({"employer_confirmation", "owner_fact"}),
    "R-ROLE": frozenset({"employer_confirmation", "owner_fact"}),
}
NEVER_RESOLVABLE = ("R-SKILL", "R-EXPERIENCE")
SCHEMA_VERSION = "1.0"


class ResolutionError(Exception):
    """The resolutions file is malformed, its chain is broken, or an entry is not allowed."""


class Resolution(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(pattern=r"^res-\d{4}$")
    kind: Kind
    posting_key: str = Field(min_length=3)
    snapshot_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    check_ids: tuple[str, ...] = ()
    basis: Basis | None = None
    reason: str = Field(min_length=MIN_REASON)
    owner: str = Field(min_length=1)
    decided_on: str = Field(pattern=r"^20\d{2}-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$")
    prev_sha256: str = Field(default="", pattern=r"^([0-9a-f]{64})?$")
    entry_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def _rules(self) -> Resolution:
        if self.kind == "resolve":
            if not self.check_ids or self.basis is None:
                raise ValueError("a resolve entry names its check ids and its basis")
            for cid in self.check_ids:
                if cid not in RESOLVABLE:
                    raise ValueError(f"{cid} is not resolvable by the owner")
                if self.basis not in RESOLVABLE[cid]:
                    raise ValueError(f"{cid} cannot be resolved on the basis {self.basis}")
            if len(set(self.check_ids)) != len(self.check_ids):
                raise ValueError("a check id is named twice")
        elif self.check_ids or self.basis is not None:
            raise ValueError(f"a {self.kind} entry names no check ids and no basis")
        if self.entry_sha256 != entry_digest(self.model_dump(exclude={"entry_sha256"})):
            raise ValueError(f"entry {self.id}: its fingerprint does not match its content")
        return self


def entry_digest(fields: Mapping[str, Any]) -> str:
    body = {k: (list(v) if isinstance(v, tuple) else v) for k, v in fields.items() if k != "entry_sha256"}
    return hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


class ResolutionSet:
    """The entries of one file, in order, with their chain verified."""

    def __init__(self, entries: Sequence[Resolution] = (), file_version: int = 0) -> None:
        self.entries = tuple(entries)
        self.file_version = file_version
        prev = ""
        for e in self.entries:
            if e.prev_sha256 != prev:
                raise ResolutionError(f"entry {e.id}: the chain is broken (an entry was edited, removed or reordered)")
            prev = e.entry_sha256
        ids = [e.id for e in self.entries]
        if len(ids) != len(set(ids)):
            raise ResolutionError("an entry id is used twice")

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> ResolutionSet:
        if data.get("schema_version") != SCHEMA_VERSION or not isinstance(data.get("entries"), list):
            raise ResolutionError(f"not an owner-resolutions file (schema {SCHEMA_VERSION} with an entries list)")
        try:
            entries = [Resolution.model_validate(e) for e in data["entries"]]
        except ValidationError as e:
            where = "; ".join(".".join(str(x) for x in err["loc"]) + ": " + err["msg"] for err in e.errors()[:6])
            raise ResolutionError(f"an entry failed validation: {where}") from None
        version = data.get("file_version")
        if not isinstance(version, int) or version != len(entries):
            raise ResolutionError("file_version must equal the number of entries")
        return cls(entries, version)

    @classmethod
    def load(cls, path: Path) -> ResolutionSet:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError as e:
            raise ResolutionError(f"owner resolutions not found: {path.name}") from e
        except json.JSONDecodeError as e:
            raise ResolutionError(f"owner resolutions are not valid JSON (line {e.lineno})") from e
        return cls.from_dict(data)

    def to_dict(self) -> dict[str, Any]:
        return {"schema_version": SCHEMA_VERSION, "file_version": self.file_version,
                "entries": [e.model_dump(mode="json") for e in self.entries]}

    def save(self, path: Path) -> None:
        """Atomic write, mode 600."""
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".resolutions_", suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(self.to_dict(), f, indent=1, ensure_ascii=False)
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)

    def appended(self, **fields: Any) -> tuple[ResolutionSet, Resolution]:
        """A new set with one more entry, chained to the last. Raises ResolutionError when the entry is not allowed."""
        known = ("kind", "posting_key", "snapshot_sha256", "check_ids", "basis", "reason", "owner", "decided_on")
        unknown = sorted(set(fields) - set(known))
        if unknown:
            raise ResolutionError(f"unknown entry fields: {', '.join(unknown)}")
        body: dict[str, Any] = {k: fields.get(k) for k in known}
        body["check_ids"] = tuple(body["check_ids"] or ())
        body["id"] = f"res-{len(self.entries) + 1:04d}"
        body["prev_sha256"] = self.entries[-1].entry_sha256 if self.entries else ""
        try:
            entry = Resolution.model_validate({**body, "entry_sha256": entry_digest(body)})
        except ValidationError as e:
            raise ResolutionError("; ".join(err["msg"] for err in e.errors()[:4])) from None
        return ResolutionSet((*self.entries, entry), self.file_version + 1), entry

    def for_key(self, key: str) -> tuple[Resolution, ...]:
        return tuple(e for e in self.entries if e.posting_key == key)

    def matching(self, key: str, snapshot_sha256: str | None, kind: str) -> tuple[Resolution, ...]:
        """The entries of one kind for this posting and exactly this JD snapshot."""
        return tuple(e for e in self.entries if e.posting_key == key and e.kind == kind and e.snapshot_sha256 == snapshot_sha256)

    def sha_for_key(self, key: str) -> str:
        """Part of a posting's evaluation inputs, so a new decision makes the run look at the posting again."""
        return hashlib.sha256("\x1f".join(e.entry_sha256 for e in self.for_key(key)).encode()).hexdigest()


def apply_resolutions(checks: Sequence[Check], entries: Sequence[Resolution]) -> tuple[tuple[Check, ...], tuple[str, ...]]:
    """Turn blocking unknowns that a matching `resolve` entry names into non-blocking conditions, marked as resolved by
    the owner. Never touches a failed or passing check, a non-blocking one, or a check outside RESOLVABLE."""
    out: list[Check] = []
    applied: list[str] = []
    for c in checks:
        e = next((x for x in entries if x.kind == "resolve" and c.id in x.check_ids), None)
        if e is not None and e.basis is not None and c.outcome == "unknown" and c.blocking \
                and c.id in RESOLVABLE and e.basis in RESOLVABLE[c.id]:
            out.append(replace(c, blocking=False, reason=f"resolved by you on {e.decided_on} ({e.id}; "
                                                         f"{BASIS_WORDS[e.basis]}): {c.reason}"))
            applied.append(e.id)
        else:
            out.append(c)
    return tuple(out), tuple(dict.fromkeys(applied))
