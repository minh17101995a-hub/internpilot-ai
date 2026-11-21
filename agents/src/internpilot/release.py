"""The deployment sequence of database migrations (P4.4 G-C3): db/release/sequence.json.

Proposal ids (``NNN_slug``) are stable names and say nothing about order. The 14-digit UTC version is the deployment
order: it is assigned when a proposal is approved for deployment and is always later than every version already
deployed, so ``supabase db push`` applies the files in the approved order without ``--include-all`` and without
``migration repair``. A deployment file is ``<version>_<name>.sql``, staged byte-identical from its source into a
temporary push folder; the CLI records the history row (version, name). supabase/migrations keeps 001-006 until the
production decision, so no production tool can push a proposal by accident.

Approved order: baseline 001-006, then 009 (privilege hardening), then 007 (pipeline), then 008 (upload hardening).
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[3]
MANIFEST = REPO / "db" / "release" / "sequence.json"
VERSION = re.compile(r"^\d{14}$")


@dataclass(frozen=True)
class Entry:
    id: str
    name: str
    source: str
    sha256: str
    version: str | None = None

    @property
    def filename(self) -> str:
        if not self.version:
            raise ValueError(f"{self.name} has no deployment version yet")
        return f"{self.version}_{self.name}.sql"

    def with_version(self, version: str) -> Entry:
        return Entry(self.id, self.name, self.source, self.sha256, version)

    def path(self, repo: Path = REPO) -> Path:
        return repo / self.source


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def load(path: Path = MANIFEST) -> dict[str, list[Entry]]:
    raw: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    keys = ("id", "name", "source", "sha256", "version")
    return {k: [Entry(**{f: e.get(f) for f in keys}) for e in raw.get(k, [])] for k in ("sequence", "planned", "reverts")}


def problems(m: dict[str, list[Entry]] | None = None, repo: Path = REPO) -> list[str]:
    """Every rule the manifest must satisfy (empty = sound): versions well-formed and strictly increasing in deployment
    order, names unique, sources present and byte-identical to their pinned SHA-256, the baseline equal to the six
    applied migrations, planned and revert entries without a version (assigned on approval)."""
    from internpilot import dbcheck

    m = m or load()
    out: list[str] = []
    seq = m["sequence"]
    versions = [e.version or "" for e in seq]
    if any(not VERSION.match(v) for v in versions):
        out.append(f"malformed version in {versions}")
    if versions != sorted(versions) or len(set(versions)) != len(versions):
        out.append(f"versions are not strictly increasing: {versions}")
    names = [e.name for e in seq + m["planned"] + m["reverts"]]
    if len(set(names)) != len(names):
        out.append("duplicate names")
    if [e.filename for e in seq[:6]] != list(dbcheck.APPLIED_MIGRATIONS):
        out.append("the first six entries are not the applied migrations 001-006")
    for e in seq[:6]:
        if e.sha256 != dbcheck.APPLIED_MIGRATION_SHA256.get(e.filename):
            out.append(f"{e.name}: not the pinned hash of the applied file")
    for e in seq + m["planned"] + m["reverts"]:
        p = e.path(repo)
        if not p.is_file():
            out.append(f"{e.name}: source {e.source} missing")
        elif _sha(p) != e.sha256:
            out.append(f"{e.name}: {e.source} does not match its pinned SHA-256")
    out += [f"{e.name}: a version is assigned only on approval" for e in m["planned"] + m["reverts"] if e.version]
    return out


def entry(name_or_id: str, m: dict[str, list[Entry]] | None = None) -> Entry:
    m = m or load()
    for e in m["sequence"] + m["planned"] + m["reverts"]:
        if name_or_id in (e.id, e.name):
            return e
    raise KeyError(name_or_id)


def prefix(through: str, m: dict[str, list[Entry]] | None = None) -> list[Entry]:
    """The deployed sequence up to and including `through` (an id or a name)."""
    m = m or load()
    seq = m["sequence"]
    idx = next(i for i, e in enumerate(seq) if through in (e.id, e.name))
    return seq[:idx + 1]


def stage(entries: list[Entry], repo: Path = REPO) -> Path:
    """A temporary Supabase project folder holding exactly `entries`, byte-identical to their sources, under their
    deployment file names (nothing else: no seed, no config)."""
    names = [e.filename for e in entries]
    if names != sorted(names):
        raise ValueError(f"not in deployment order: {names}")
    tmp = Path(tempfile.mkdtemp(prefix="internpilot-release-"))
    mig = tmp / "supabase" / "migrations"
    mig.mkdir(parents=True)
    for e in entries:
        dest = mig / e.filename
        shutil.copyfile(e.path(repo), dest)
        if _sha(dest) != e.sha256:
            shutil.rmtree(tmp, ignore_errors=True)
            raise RuntimeError(f"staged {e.filename} does not match its pinned SHA-256")
    return tmp


def statement_digests(path: Path = MANIFEST) -> dict[str, str]:
    """version -> SHA-256 of the statements the pinned Supabase CLI records in its history for that file (measured by
    pushing the pinned files with the pinned CLI, scripts/gc3_sequence_rehearsal.py)."""
    raw: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return {e["version"]: e["cli_statements_sha256"] for e in raw.get("sequence", []) if e.get("cli_statements_sha256")}
