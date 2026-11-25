#!/usr/bin/env python3
"""P4.4 Gate F: save the staging evidence, show that the staging project is gone, retire its local secrets (docs/v2/28).

    python scripts/staging_close.py --repo-root <repo> --expect-ref <ref> index --out <repo copy>/docs/v2/P44_EVIDENCE_INDEX.json
    ... archive                         # owner: private/internpilot2/archive/p44_staging_<UTC>.tar.gz and its SHA-256
    ... bundle [--branch <name>]        # owner: one file holding every commit of the branch (git bundle), same folder
    ... verify [--archive <path>] [--bundle <path>] [--index <path>]
    ... gone                            # owner, after deleting the project in the dashboard: one evidence file
    ... retire [--execute-retire]       # owner, after `gone` passed: removes the local staging secrets

Only `gone` contacts anything, and only the staging project's two endpoints: one database connection attempt and one
GET of Auth's public settings with the publishable key. It writes nothing there. Every other command is local.

- `index` holds names, sizes and SHA-256 values, and for run records the phase, start time and counts. Never content.
- `archive` takes the evidence folder, the approval record and the CA certificate. It never takes staging.env, the
  login files or anything outside the two staging folders, and it refuses while any file holds a secret.
- `gone` passes only on answers that mean "no such project". A wrong password, a missing network and any answer it
  does not know are not a pass. It cannot tell a deleted project from a paused one.
- `retire` removes staging.env, the ge_owner_login_*.json files and the ge_files_* folders, and nothing else. It
  refuses without a passing `gone` record and an archive that holds every earlier evidence file unchanged.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tarfile
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

SCRIPTS = Path(__file__).resolve().parent
ROOT = SCRIPTS.parent
sys.path.insert(0, str(ROOT / "agents" / "src"))
sys.path.insert(0, str(SCRIPTS))

import ge_validate as ge
import psycopg
import staging_validate as sv

from internpilot.api_keys import api_key_checks, api_url_check
from internpilot.targets import (
    StagingTarget,
    TargetRefused,
    ca_file_state,
    checked_repo_root,
    dsn_secrets,
    preconnect_checks,
    resolve_staging,
    scrub,
)

PRIVATE = Path("private") / "internpilot2"
EVIDENCE, STAGING, ARCHIVE = PRIVATE / "staging_evidence", PRIVATE / "staging", PRIVATE / "archive"
ENV_FILE, APPROVAL = STAGING / "staging.env", STAGING / "APPROVED_TARGET.json"
INDEX_FILE = Path("docs") / "v2" / "P44_EVIDENCE_INDEX.json"
BRANCH = "p44/gate-d-tooling"
ARCHIVE_GLOB, BUNDLE_GLOB = "p44_staging_*.tar.gz", "p44_branch_*.bundle"
GONE, RETIRED = "staging-gone", "staging-retired"
FORBIDDEN_NAMES = re.compile(r"(^|/)(staging\.env|\.env[^/]*|ge_owner_login_[^/]*)$")
PATTERNS = {
    "a connection string": re.compile(r"postgres(?:ql)?://"),
    "a secret-key-shaped value": re.compile(r"sb_secret_[A-Za-z0-9_-]{8,}"),
    "a publishable-key-shaped value": re.compile(r"sb_publishable_[A-Za-z0-9_-]{8,}"),
    "a token-shaped value": re.compile(r"eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\."),
}
README = ("InternPilot AI, P4.4: evidence of the staging validation (gates B to F) on the disposable Supabase project.\n"
          "evidence/ holds the validators' records, config/ the owner's approval record and the CA certificate, and\n"
          "INDEX.json the name, size and SHA-256 of each file. Check a copy with: scripts/staging_close.py verify.\n"
          "Private: it names the project and its host and synthetic test users. It holds no password, key or token.\n")


class Refused(Exception):
    """Nothing was written or removed."""


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def stamp() -> str:
    return datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")


# ---- the files G-F is about ---------------------------------------------------------------------------------------

def evidence_files(root: Path) -> list[Path]:
    """Every record in the evidence folder: regular .json files directly in it, never a link."""
    folder = root / EVIDENCE
    if not folder.is_dir():
        raise Refused("the staging evidence folder does not exist")
    odd = sorted(p.name for p in folder.iterdir() if p.name != ".DS_Store" and (p.is_symlink() or not p.is_file() or p.suffix != ".json"))
    if odd:
        raise Refused("the evidence folder holds something that is not a plain .json file: " + ", ".join(odd[:5]))
    return sorted(p for p in folder.iterdir() if p.suffix == ".json")


def config_files(root: Path) -> list[Path]:
    """The owner's approval record and the CA certificate(s): certificates only, never a private key."""
    out = [root / APPROVAL] if (root / APPROVAL).is_file() and not (root / APPROVAL).is_symlink() else []
    for p in sorted((root / STAGING).glob("*.crt")) if (root / STAGING).is_dir() else []:
        if not p.is_symlink() and ca_file_state(p)[0] == "ok":
            out.append(p)
    return out


def member_name(root: Path, path: Path) -> str:
    """The name a file has inside the archive: evidence/<name> or config/<name>."""
    return f"{'evidence' if path.parent == root / EVIDENCE else 'config'}/{path.name}"


def entry(path: Path) -> dict[str, Any]:
    data = path.read_bytes()
    row: dict[str, Any] = {"name": path.name, "bytes": len(data), "sha256": sha256_bytes(data)}
    if path.suffix == ".json":
        try:
            j = json.loads(data)
        except ValueError as e:
            raise Refused(f"{path.name} is not valid JSON") from e
        if isinstance(j, dict) and "phase" in j:
            row.update({k: j.get(k) for k in ("phase", "started_at", "passed", "failed")})
    return row


def build_index(root: Path, ref: str) -> dict[str, Any]:
    """Names, sizes, SHA-256 and run counts. No content of any file, and no time of its own: the same files always give
    the same index."""
    ev, cfg = [entry(p) for p in evidence_files(root)], [entry(p) for p in config_files(root)]
    return {"format": 1,
            "what": "P4.4 staging evidence: name, size and SHA-256 of each private file; run records with their counts",
            "project": ref[:4] + "…",
            "evidence": ev, "config": cfg,
            "totals": {"files": len(ev) + len(cfg), "bytes": sum(e["bytes"] for e in ev + cfg),
                       "run_records": sum(1 for e in ev if "phase" in e)}}


# ---- secrets ------------------------------------------------------------------------------------------------------

def known_secrets(root: Path, ref: str) -> dict[str, str] | None:
    """The values that must never be in a record, by kind: read from the staging env file and the login files. None
    once the env file is retired; the retire record then lists what was scanned while the values were still here."""
    env = root / ENV_FILE
    if not env.is_file():
        return None
    try:
        t = resolve_staging(env, root, expect_ref=ref, need_api=True)
    except TargetRefused as e:
        raise Refused(f"the staging configuration does not resolve: {e}") from e
    out = {f"the database password or connection string ({i})": s for i, s in enumerate(sorted(dsn_secrets(t.dsn)))}
    out.update({"the secret key": str(t.secret_key), "the publishable key": str(t.publishable_key)})
    for p in sorted((root / STAGING).glob("ge_owner_login_*.json")):
        try:
            pw = json.loads(p.read_text(encoding="utf-8")).get("password")
        except (OSError, ValueError):
            pw = None
        if pw:
            out[f"a synthetic password ({p.stem[-8:]})"] = str(pw)
    return {k: v for k, v in out.items() if v and len(v) >= 4}


def scan_text(text: str, secrets: dict[str, str] | None) -> list[str]:
    """Kinds of secret found in `text`: by value where the values are known, and always by shape."""
    found = [kind for kind, value in (secrets or {}).items() if value in text]
    found += [kind for kind, shape in PATTERNS.items() if shape.search(text)]
    return sorted({re.sub(r" \(\w+\)$", "", f) for f in found})


def scan_files(files: list[Path], secrets: dict[str, str] | None) -> dict[str, list[str]]:
    out = {}
    for p in files:
        kinds = scan_text(p.read_bytes().decode("utf-8", "replace"), secrets)
        if kinds:
            out[p.name] = kinds
    return out


def newest_record(root: Path, phase: str) -> tuple[dict[str, Any] | None, str]:
    for p in sorted((root / EVIDENCE).glob(f"{phase}_*.json"), reverse=True):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(d, dict) and d.get("phase") == phase:
            return d, p.name
    return None, f"no {phase} record"


def scanned_before(root: Path, files: list[Path]) -> list[str]:
    """After the env file is retired: the files that the retire run did NOT scan at exactly these bytes. Empty means
    every file was scanned by value while the secrets were still on this machine."""
    rec, _ = newest_record(root, RETIRED)
    scanned = (rec or {}).get("scanned") or {}
    return [p.name for p in files if not p.name.startswith(RETIRED + "_")
            and scanned.get(member_name(root, p)) != sha256_file(p)]


def clean_or_refuse(root: Path, ref: str, files: list[Path]) -> str:
    """The scan every archive needs. Returns how it was done; raises Refused with kinds and file names, never values."""
    secrets = known_secrets(root, ref)
    findings = scan_files(files, secrets)
    if findings:
        raise Refused("a secret was found; nothing was written: " + "; ".join(f"{n}: {', '.join(k)}" for n, k in sorted(findings.items())))
    if secrets is None:
        missed = scanned_before(root, files)
        if missed:
            raise Refused("the staging env file is gone and these files were not scanned by value before it was retired: "
                          + ", ".join(missed[:5]))
        return "by shape now, and by value when the secrets were retired"
    return f"by value ({len(secrets)} values) and by shape"


# ---- archive, bundle, verify --------------------------------------------------------------------------------------

def _plain(info: tarfile.TarInfo) -> tarfile.TarInfo:
    info.uid = info.gid = 0
    info.uname = info.gname = ""
    info.mode = 0o600
    return info


def _write_private(path: Path, data: bytes) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(data)


def write_archive(root: Path, ref: str, when: str | None = None) -> tuple[Path, dict[str, Any], str]:
    """One .tar.gz of the evidence, the two config files, the index and a note, plus its SHA-256, under
    private/internpilot2/archive/ with mode 600. Nothing is written when the scan finds a secret."""
    ev, cfg = evidence_files(root), config_files(root)
    private = (root / PRIVATE).resolve()
    outside = [p.name for p in ev + cfg if private not in p.resolve().parents]
    if outside:
        raise Refused("a file would come from outside private/internpilot2: " + ", ".join(outside))
    how = clean_or_refuse(root, ref, ev + cfg)
    index = build_index(root, ref)
    folder = root / ARCHIVE
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = folder / f"p44_staging_{when or stamp()}.tar.gz"
    if path.exists() or path.with_name(path.name + ".sha256").exists():
        raise Refused(f"{path.name} already exists; archives are never overwritten")
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for p in ev:
            tar.add(p, arcname=f"evidence/{p.name}", recursive=False, filter=_plain)
        for p in cfg:
            tar.add(p, arcname=f"config/{p.name}", recursive=False, filter=_plain)
        for name, text in (("INDEX.json", json.dumps(index, indent=1, ensure_ascii=False) + "\n"), ("README.txt", README)):
            data = text.encode("utf-8")
            info = _plain(tarfile.TarInfo(name))
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    data = buf.getvalue()
    _write_private(path, data)
    _write_private(path.with_name(path.name + ".sha256"), f"{sha256_bytes(data)}  {path.name}\n".encode())
    return path, index, how


def write_bundle(root: Path, branch: str, when: str | None = None) -> tuple[Path, str]:
    """`git bundle create` of one branch: every commit reachable from it, in one file, with its SHA-256. Reads the
    repository; changes nothing in it."""
    env = {**os.environ, "GIT_OPTIONAL_LOCKS": "0"}
    tip = subprocess.run(["git", "-C", str(root), "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}"],
                         capture_output=True, text=True, check=False, env=env)
    if tip.returncode != 0:
        raise Refused(f"the repository has no branch {branch}")
    folder = root / ARCHIVE
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = folder / f"p44_branch_{when or stamp()}.bundle"
    if path.exists():
        raise Refused(f"{path.name} already exists; bundles are never overwritten")
    made = subprocess.run(["git", "-C", str(root), "bundle", "create", str(path), f"refs/heads/{branch}"],
                          capture_output=True, text=True, check=False, env=env)
    if made.returncode != 0 or not path.is_file():
        raise Refused("git bundle create failed: " + (made.stderr.strip().splitlines() or ["no output"])[-1][:160])
    os.chmod(path, 0o600)
    _write_private(path.with_name(path.name + ".sha256"), f"{sha256_file(path)}  {path.name}\n".encode())
    return path, tip.stdout.strip()


def checksum_check(path: Path) -> tuple[str, bool, str]:
    side = path.with_name(path.name + ".sha256")
    if not side.is_file():
        return (f"{path.name} has its SHA-256 file next to it", False, "missing")
    want = side.read_text(encoding="utf-8").split()[:1]
    got = sha256_file(path)
    return (f"{path.name} equals its recorded SHA-256", want == [got], got[:16] + "…")


def verify_archive(archive: Path, index: dict[str, Any]) -> list[tuple[str, bool, str]]:
    """An archive against an index, file by file. Read-only."""
    out = [checksum_check(archive)]
    members: dict[str, bytes] = {}
    bad: list[str] = []
    with tarfile.open(archive, mode="r:gz") as tar:
        for m in tar.getmembers():
            if not m.isfile() or m.name.startswith(("/", "..")) or ".." in m.name.split("/"):
                bad.append(m.name)
                continue
            f = tar.extractfile(m)
            members[m.name] = f.read() if f is not None else b""
    allowed = [n for n in members if n in ("INDEX.json", "README.txt") or re.fullmatch(r"(evidence|config)/[^/]+", n)]
    out.append(("it holds only evidence/, config/, INDEX.json and README.txt, as plain files", not bad and len(allowed) == len(members),
                ", ".join((bad + [n for n in members if n not in allowed])[:4])))
    forbidden = [n for n in members if FORBIDDEN_NAMES.search(n)]
    out.append(("it holds no env file and no login file", not forbidden, ", ".join(forbidden[:4])))
    for part in ("evidence", "config"):
        want = {e["name"]: (e["bytes"], e["sha256"]) for e in index.get(part, [])}
        got = {n.split("/", 1)[1]: (len(b), sha256_bytes(b)) for n, b in members.items() if n.startswith(part + "/")}
        missing, extra = sorted(set(want) - set(got)), sorted(set(got) - set(want))
        differ = sorted(n for n in set(want) & set(got) if want[n] != got[n])
        out.append((f"{part}: every file of the index is in the archive, byte for byte, and nothing else ({len(want)} files)",
                    not (missing or extra or differ),
                    "; ".join(f"{k} {v[:3]}" for k, v in (("missing", missing), ("extra", extra), ("differ", differ)) if v)))
    try:
        inner = json.loads(members.get("INDEX.json", b"null"))
    except ValueError:
        inner = None
    out.append(("the index inside the archive equals this index", isinstance(inner, dict)
                and all(inner.get(k) == index.get(k) for k in ("evidence", "config", "totals")), ""))
    shapes = {n: scan_text(b.decode("utf-8", "replace"), None) for n, b in members.items()}
    hits = {n: k for n, k in shapes.items() if k}
    out.append(("no file in it has the shape of a secret (keys, tokens, connection strings)", not hits,
                "; ".join(f"{n}: {', '.join(k)}" for n, k in sorted(hits.items()))[:160]))
    return out


def verify_bundle(root: Path, bundle: Path) -> list[tuple[str, bool, str]]:
    r = subprocess.run(["git", "-C", str(root), "bundle", "verify", str(bundle)], capture_output=True, text=True, check=False,
                       env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"})
    text = (r.stdout + r.stderr).strip()
    return [checksum_check(bundle),
            (f"git accepts {bundle.name} as a complete bundle", r.returncode == 0 and "complete history" in text,
             (text.splitlines() or [""])[-1][:120])]


def newest(root: Path, pattern: str) -> Path | None:
    found = sorted((root / ARCHIVE).glob(pattern)) if (root / ARCHIVE).is_dir() else []
    return found[-1] if found else None


# ---- gone -----------------------------------------------------------------------------------------------------------

def classify_db(error: str | None) -> tuple[str, str]:
    """('exists' | 'gone' | 'unproven', why) from the result of one connection attempt. Only the pooler's own answer
    that it knows no such project or user counts as gone."""
    if error is None:
        return "exists", "the database accepted the connection"
    fatal = re.findall(r"FATAL:\s*(.+)", error)
    if not fatal:
        return "unproven", "no answer from the pooler (network, timeout or TLS)"
    if any(re.search(r"password authentication failed", f, re.IGNORECASE) for f in fatal):
        return "exists", "the pooler found the project and refused the password"
    if all(re.search(r"tenant\b.*\bnot found", f, re.IGNORECASE) for f in fatal):
        return "gone", "the pooler knows no such project or user"
    return "unproven", "the pooler answered with an error this check does not know"


def classify_api(status: int, body: Any) -> tuple[str, str]:
    """The same three outcomes from one GET of Auth's public settings."""
    text = ge.message(body)
    if status == 200 and isinstance(body, dict) and ("external" in body or "disable_signup" in body):
        return "exists", "Auth still returns the project's settings"
    if status == 0:
        if re.search(r"nodename nor servname|name or service not known|no address associated|getaddrinfo|name resolution",
                     text, re.IGNORECASE):
            return "gone", "the API host no longer resolves"
        return "unproven", "the request could not be made"
    if re.search(r"paused", text, re.IGNORECASE):
        return "exists", f"HTTP {status}: the project is paused, not deleted"
    if status in (404, 410) or (status >= 400 and re.search(r"not found|does not exist|no such project", text, re.IGNORECASE)):
        return "gone", f"HTTP {status}: the host no longer serves this project"
    return "unproven", f"HTTP {status}: an answer this check does not know"


def probe_db(target: StagingTarget, connect: Callable[..., Any]) -> tuple[str | None, list[str]]:
    """One connection attempt, closed at once. Returns (error text or None, the pooler's FATAL lines without secrets)."""
    try:
        conn = connect(target.dsn, connect_timeout=15, application_name="internpilot-gone")
    except psycopg.Error as e:
        text = scrub(str(e), sv.SECRETS)
        return text, [f.strip()[:160] for f in re.findall(r"FATAL:\s*(.+)", text)][:6]
    conn.close()
    return None, []


def phase_gone(target: StagingTarget, ev: sv.Evidence, *, connect: Callable[..., Any], api: Any) -> None:
    sv.say("## the database endpoint (one connection attempt, nothing sent after it)")
    error, fatal = probe_db(target, connect)
    db, why_db = classify_db(error)
    ev.data["db_probe"] = {"outcome": db, "why": why_db, "fatal": fatal}
    sv.check("the database endpoint no longer knows this project", db == "gone", why_db)
    sv.say("## the API host (one GET of Auth's public settings, publishable key)")
    status, body = api.call("GET", "/auth/v1/settings")
    kind, why_api = classify_api(int(status), body)
    if kind == "gone" and status == 0 and db == "unproven":
        kind, why_api = "unproven", "the API host does not resolve, but the pooler was not reached either: no network?"
    ev.data["api_probe"] = {"outcome": kind, "why": why_api, "status": int(status),
                            "answer": scrub(ge.message(body), sv.SECRETS)[:160]}
    sv.check("the API host no longer serves this project", kind == "gone", why_api)
    ev.data["note"] = "deleted or paused cannot be told apart from here; that is the owner's statement from the dashboard"
    if db == "exists" or kind == "exists":
        sv.say("  the project still answers: it has not been deleted")


# ---- retire ---------------------------------------------------------------------------------------------------------

def retire_targets(root: Path) -> list[Path]:
    """What `retire` removes: the staging env file, the synthetic owners' login files, the synthetic file folders."""
    s = root / STAGING
    if not s.is_dir():
        return []
    out = [s / "staging.env"] if (s / "staging.env").exists() else []
    out += sorted(s.glob("ge_owner_login_*.json"))
    out += sorted(p for p in s.glob("ge_files_*"))
    return out


def retire_problems(root: Path, targets: list[Path]) -> list[str]:
    """Why a target may not be removed: a link, something outside the staging folder, or a folder with more than plain files."""
    home = (root / STAGING).resolve()
    bad = []
    for p in targets:
        if p.is_symlink() or p.resolve().parent != home:
            bad.append(f"{p.name}: a link or outside the staging folder")
        elif p.is_dir() and any(c.is_symlink() or not c.is_file() for c in p.iterdir()):
            bad.append(f"{p.name}: holds something that is not a plain file")
        elif not p.is_dir() and not p.is_file():
            bad.append(f"{p.name}: not a plain file")
    return bad


def gone_record(root: Path, ref: str) -> tuple[bool, str]:
    rec, name = newest_record(root, GONE)
    ok = (rec is not None and rec.get("failed") == 0 and rec.get("ref_sha256") == sha256_bytes(ref.encode())
          and (rec.get("db_probe") or {}).get("outcome") == "gone" and (rec.get("api_probe") or {}).get("outcome") == "gone")
    return ok, name


def archive_covers(root: Path) -> tuple[bool, str, str | None]:
    """The newest archive equals its SHA-256 and holds every evidence file now on disk, unchanged, except the records
    written after it (the `gone` records). Returns (ok, detail, archive name)."""
    arc = newest(root, ARCHIVE_GLOB)
    if arc is None:
        return False, "no archive", None
    if not checksum_check(arc)[1]:
        return False, f"{arc.name} does not equal its SHA-256", arc.name
    with tarfile.open(arc, mode="r:gz") as tar:
        inside = {}
        for m in tar.getmembers():
            f = tar.extractfile(m) if m.isfile() else None
            if f is not None and m.name.startswith("evidence/"):
                inside[m.name.split("/", 1)[1]] = sha256_bytes(f.read())
    later = (GONE + "_", RETIRED + "_")
    missing = [p.name for p in evidence_files(root) if p.name not in inside and not p.name.startswith(later)]
    changed = [p.name for p in evidence_files(root) if p.name in inside and inside[p.name] != sha256_file(p)]
    return not (missing or changed), "; ".join(f"{k} {v[:3]}" for k, v in (("missing", missing), ("changed", changed)) if v) or arc.name, arc.name


def phase_retire(root: Path, ref: str, execute: bool) -> int:
    sv.say("## retire the local staging secrets" + ("" if execute else " — dry run, nothing is removed"))
    targets = retire_targets(root)
    rel = [str(p.relative_to(root / PRIVATE)) + ("/" if p.is_dir() else "") for p in targets]
    sv.say("  to remove: " + (", ".join(rel) or "nothing"))
    if not targets:
        sv.say("  nothing to retire")
        return 0
    ok = sv.check("every target is a plain file or a folder of plain files inside the staging folder", not retire_problems(root, targets),
                  "; ".join(retire_problems(root, targets))[:160])
    gone_ok, gone_name = gone_record(root, ref)
    ok &= sv.check("a passing staging-gone record for this project is on file", gone_ok, gone_name)
    covered, detail, arc_name = archive_covers(root)
    ok &= sv.check("the newest archive equals its SHA-256 and holds every earlier evidence file unchanged", covered, detail)
    files = evidence_files(root) + config_files(root)          # everything a later archive will hold
    scan = "no evidence or config file holds a secret, by value and by shape (the last scan with the values)"
    try:
        secrets = known_secrets(root, ref)
        findings = scan_files(files, secrets)
        ok &= sv.check(scan, secrets is not None and not findings,
                       f"{len(files)} files" if not findings else ", ".join(sorted(findings)))
    except Refused as e:
        ok &= sv.check(scan, False, str(e)[:160])
    if not ok:
        sv.say("REFUSED: a check above failed; nothing was removed")
        return 1
    if not execute:
        sv.say("  (dry run; --execute-retire removes the files listed above)")
        return 0
    ev = sv.Evidence(root / EVIDENCE, RETIRED)
    ev.data.update({"ref_sha256": sha256_bytes(ref.encode()), "scanned": {member_name(root, p): sha256_file(p) for p in files},
                    "archive": arc_name, "gone_record": gone_name})
    removed = []
    for p in targets:
        if p.is_dir():
            for c in sorted(p.iterdir()):
                c.unlink()
            p.rmdir()
        else:
            p.unlink()
        removed.append(rel[targets.index(p)])
    ev.data["removed"] = removed
    ev.data["kept"] = sorted(str(p.relative_to(root / PRIVATE)) for p in config_files(root)) + [str(EVIDENCE.relative_to(PRIVATE)) + "/"]
    sv.check("every listed file is gone", not any(p.exists() for p in targets), f"{len(removed)} removed")
    sv.check("the staging configuration no longer resolves: no command can target the project", known_secrets(root, ref) is None)
    path = ev.finish()
    sv.say(f"  record: {path.name}")
    return 0 if all(ok for _, ok, _ in sv.RESULTS) else 1


# ---- command line ---------------------------------------------------------------------------------------------------

def show(checks: list[tuple[str, bool, str]]) -> bool:
    """Print every check (no short-circuit), then decide."""
    results = [sv.check(*c) for c in checks]
    return all(results)


def main(argv: list[str] | None = None, *, connect: Callable[..., Any] | None = None,
         api_factory: Callable[[StagingTarget], Any] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--repo-root", required=True, help="the checkout whose private/ folder holds the staging files and evidence")
    ap.add_argument("--expect-ref", required=True, help="the staging project ref, typed for this command")
    sub = ap.add_subparsers(dest="command", required=True)
    p = sub.add_parser("index", help="names, sizes and SHA-256 of the evidence; read-only on private/")
    p.add_argument("--out", required=True, help="where to write the index (a file in the repository, for commit)")
    sub.add_parser("archive", help="write the private archive and its SHA-256")
    p = sub.add_parser("bundle", help="write a git bundle of one branch next to the archive")
    p.add_argument("--branch", default=BRANCH)
    p = sub.add_parser("verify", help="compare an archive (and a bundle) with the index; read-only")
    p.add_argument("--archive", help="default: the newest one in private/internpilot2/archive")
    p.add_argument("--bundle", help="also check this bundle, or 'newest'")
    p.add_argument("--index", help=f"default: {INDEX_FILE} next to this script's tree")
    sub.add_parser("gone", help="after the deletion: one connection attempt and one GET against the staging endpoints")
    p = sub.add_parser("retire", help="remove the local staging secrets; a dry run without --execute-retire")
    p.add_argument("--execute-retire", action="store_true")
    a = ap.parse_args(argv)
    sv.RESULTS.clear()
    sv.LINES.clear()
    sv.SECRETS.clear()
    sv.say(f"# P4.4 G-F — {a.command} — {datetime.now().astimezone().isoformat(timespec='seconds')}")
    ref = a.expect_ref.strip().lower()
    try:
        root = checked_repo_root(a.repo_root)
        if not re.fullmatch(r"[a-z0-9]{20}", ref):
            raise Refused("--expect-ref is not a Supabase project ref (20 lowercase letters or digits)")
        if a.command == "index":
            index = build_index(root, ref)
            out = Path(a.out).expanduser().resolve()
            if (root / "private").resolve() in out.parents:
                raise Refused("the index is for the repository, not for private/")
            out.write_text(json.dumps(index, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
            sv.say(f"index written: {out.name}: {index['totals']['files']} files, {index['totals']['bytes']:,} bytes, "
                   f"{index['totals']['run_records']} run records")
            return 0
        if a.command == "archive":
            path, index, how = write_archive(root, ref)
            sv.say(f"archive written: {path.relative_to(root)} ({path.stat().st_size:,} bytes; {index['totals']['files']} files; "
                   f"scanned {how})")
            return 0 if show(verify_archive(path, index)) else 1
        if a.command == "bundle":
            path, tip = write_bundle(root, a.branch)
            sv.say(f"bundle written: {path.relative_to(root)} ({path.stat().st_size:,} bytes; {a.branch} at {tip[:7]})")
            return 0 if show(verify_bundle(root, path)) else 1
        if a.command == "verify":
            index_path = Path(a.index).expanduser() if a.index else ROOT / INDEX_FILE
            if not index_path.is_file():
                raise Refused(f"no index at {index_path.name}; run `index` first")
            index = json.loads(index_path.read_text(encoding="utf-8"))
            arc = Path(a.archive).expanduser() if a.archive else newest(root, ARCHIVE_GLOB)
            if arc is None or not arc.is_file():
                raise Refused("no archive to verify")
            sv.say(f"archive: {arc.name}; index: {index['totals']['files']} files")
            ok = show(verify_archive(arc, index))
            if a.bundle:
                bun = newest(root, BUNDLE_GLOB) if a.bundle == "newest" else Path(a.bundle).expanduser()
                if bun is None or not bun.is_file():
                    raise Refused("no bundle to verify")
                ok &= show(verify_bundle(root, bun))
            return 0 if ok else 1
        if a.command == "retire":
            return phase_retire(root, ref, a.execute_retire)
        # gone: the only command that contacts anything
        target = resolve_staging(root / ENV_FILE, root, expect_ref=ref, need_api=True)
        sv.SECRETS.extend(target.secrets())
        sv.say(f"target: {target.label()}")
        ev = sv.Evidence(root / EVIDENCE, GONE)
        ev.data["ref_sha256"] = sha256_bytes(ref.encode())
        sv.say("## pre-connection target verification (nothing has been contacted yet)")
        if not show([*preconnect_checks(target, root), api_url_check(target), *api_key_checks(target)]):
            sv.say("REFUSED: the target does not match the owner's approval; nothing was contacted")
            ev.data["refused"] = "pre-connection verification failed"
            ev.finish()
            return 2
        api = api_factory(target) if api_factory else ge.Api(str(target.api_url), str(target.publishable_key), str(target.secret_key))
        phase_gone(target, ev, connect=connect or psycopg.connect, api=api)
        path = ev.finish()
        failed = [n for n, ok, _ in sv.RESULTS if not ok]
        sv.say(f"\n## {len(sv.RESULTS) - len(failed)} passed, {len(failed)} failed — evidence: {path.name}")
        return 0 if not failed else 1
    except (Refused, TargetRefused) as e:
        sv.say(f"REFUSED: {e}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
