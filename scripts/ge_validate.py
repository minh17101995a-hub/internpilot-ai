#!/usr/bin/env python3
"""P4.4 Gate E: behaviour on the disposable staging project with synthetic users and files (docs/v2/25).

    python scripts/ge_validate.py --repo-root <repo> --staging-env <file> --expect-ref <ref> \\
        --expect-server-fingerprint <fp> --phase ge-preflight          # read-only
    ... --phase ge-run --execute-ge                                     # the owner's instruction "EXECUTE G-E ON STAGING"
    ... --phase ge-status                                               # read-only record of the end state

ge-preflight and ge-status use a read-only database session and API calls that cannot write. ge-run writes synthetic
data only: two users under example.test, created confirmed through the admin API so that no email is sent; user A
registered as the app owner; a profile version, a fact, documents and files made at run time; a --demo pipeline replay;
one worker heartbeat. It keeps what it creates (docs/v2/25, option A), stops at the first failed check, and never
retries or cleans up. A's password goes to one git-ignored file with mode 600 for the browser part; no secret is printed
and none reaches the evidence file.

A staging target needs STAGING_SUPABASE_URL, STAGING_SECRET_KEY and STAGING_PUBLISHABLE_KEY in the staging env file.
--local-dsn is for the offline rehearsal only (scripts/ge_rehearsal.py), which supplies an emulated API.
"""

from __future__ import annotations

import argparse
import base64
import binascii
import contextlib
import hashlib
import io
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any, cast

SCRIPTS = Path(__file__).resolve().parent
ROOT = SCRIPTS.parent
sys.path.insert(0, str(ROOT / "agents" / "src"))
sys.path.insert(0, str(SCRIPTS))

import psycopg
import staging_validate as sv

from internpilot import dbcheck, ge_files, privileges, privprobe
from internpilot.pipeline.db_sync import SyncReport, sync_store
from internpilot.pipeline.run import Store
from internpilot.targets import (
    LocalTarget,
    StagingTarget,
    TargetRefused,
    assert_connected_as,
    checked_repo_root,
    dsn_secrets,
    preconnect_checks,
    resolve_local,
    resolve_staging,
)

PHASES = ("ge-preflight", "ge-run", "ge-status")
EMAIL_DOMAIN = "example.test"
DEMO_NOW = "2026-11-23T09:00:00+08:00"          # fixed, so every replay of the synthetic run has the same content
LIMIT = dbcheck.UPLOAD_LIMIT_BYTES
READ_TABLES = sorted(privileges.TARGET_008["tables"]["authenticated"])     # the 21 relations a signed-in user may read
SERVICE_READS = sorted(privileges.TARGET_008["tables"]["service_role"])
REFERENCE_TABLE = "pipeline_transitions"        # read_pipeline_transitions: every signed-in user, the 51 reference rows
ZERO = "00000000-0000-0000-0000-000000000000"
LOGIN_DIR = Path("private") / "internpilot2" / "staging"
GE_BEFORE_SNAPSHOT = "G-E_snapshot_before.json"
DECISION = "Synthetic G-E owner decision on a synthetic posting"


class Stop(Exception):
    """A failed check in the write run: nothing after it runs (docs/v2/25, section 7)."""


def must(name: str, ok: bool, detail: str = "") -> bool:
    if not sv.check(name, ok, detail):
        raise Stop(name)
    return True


# ---- the HTTP services ----------------------------------------------------------------------------------------------

def _decode(raw: bytes, content_type: str) -> Any:
    if raw and content_type == "application/json":
        try:
            return json.loads(raw)
        except ValueError:
            return raw
    return raw


class Api:
    """Supabase's HTTP services for one project: Auth, the Data API (PostgREST) and Storage. The key goes in the
    `apikey` header. A key in the legacy JWT format is also sent as the bearer token, as Supabase's own clients do; a
    user's session token takes its place. One attempt per call, a 30-second timeout, no retry."""

    def __init__(self, base_url: str, publishable: str, secret: str, *, timeout: float = 30.0) -> None:
        self.base, self.publishable, self.secret, self.timeout = base_url.rstrip("/"), publishable, secret, timeout

    def headers(self, key: str, token: str | None) -> dict[str, str]:
        apikey = self.secret if key == "secret" else self.publishable
        h = {"apikey": apikey}
        bearer = token or (apikey if apikey.startswith("eyJ") else None)
        if bearer:
            h["Authorization"] = f"Bearer {bearer}"
        return h

    def call(self, method: str, path: str, body: Any = None, *, key: str = "publishable", token: str | None = None,
             headers: dict[str, str] | None = None) -> tuple[int, Any]:
        h = {**self.headers(key, token), **(headers or {})}
        data = None
        if isinstance(body, (bytes, bytearray)):
            data = bytes(body)
        elif body is not None:
            data = json.dumps(body).encode()
            h.setdefault("Content-Type", "application/json")
        req = urllib.request.Request(self.base + path, data=data, method=method, headers=h)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                return r.status, _decode(r.read(), r.headers.get_content_type())
        except urllib.error.HTTPError as e:
            return e.code, _decode(e.read(), e.headers.get_content_type() if e.headers else "")
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            return 0, {"error": type(e).__name__, "message": str(getattr(e, "reason", e))[:160]}


def message(body: Any) -> str:
    if isinstance(body, dict):
        return " ".join(str(body.get(k) or "") for k in ("message", "msg", "error", "error_description", "hint")).strip()
    if isinstance(body, (bytes, bytearray)):
        return bytes(body[:200]).decode("utf-8", "replace")
    return str(body)[:200]


def sqlstate(body: Any) -> str:
    return str(body.get("code") or "") if isinstance(body, dict) else ""


def storage_code(body: Any) -> str:
    return str(body.get("statusCode") or "") if isinstance(body, dict) else ""


def denied(st: int) -> bool:
    """Storage and the Data API refuse with one of these; Storage often answers 400 with the real status inside."""
    return st in (400, 401, 403, 404)


def permission_refused(st: int, body: Any) -> bool:
    """PostgREST's answer to a missing grant: SQLSTATE 42501, HTTP 401 without a session and 403 with one."""
    return st in (401, 403) and sqlstate(body) == "42501"


def too_large(st: int, body: Any) -> bool:
    return st == 413 or (st == 400 and (storage_code(body) == "413"
                                        or bool(re.search(r"too large|maximum allowed size|EntityTooLarge", message(body), re.IGNORECASE))))


def wrong_type(st: int, body: Any) -> bool:
    return st == 415 or (st == 400 and (storage_code(body) == "415" or bool(re.search(r"mime", message(body), re.IGNORECASE))))


def is_uuid(v: Any) -> bool:
    try:
        uuid.UUID(str(v))
        return True
    except ValueError:
        return False


def upload_token(body: Any) -> str | None:
    if not isinstance(body, dict):
        return None
    if body.get("token"):
        return str(body["token"])
    q = urllib.parse.parse_qs(urllib.parse.urlsplit(str(body.get("url") or "")).query)
    found = q.get("token")
    return found[0] if found else None


# ---- what earlier gates left on file ----------------------------------------------------------------------------------

def recorded_008_evidence(ev_dir: Path) -> tuple[dict[str, Any] | None, str]:
    """The newest passing 008 execute evidence: migrate-008, pushed, no failed check, with S2 and the whole-database
    digest it recorded after the commit."""
    for p in sorted(ev_dir.glob("migrate-008_*.json"), reverse=True):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if (d.get("phase") == "migrate-008" and d.get("failed") == 0 and d.get("cli_push_output")
                and d.get("S2_digest") and d.get("snapshot_digest_after")):
            return d, p.name
    return None, "no passing 008 execute evidence found"


def recorded_ge_runs(ev_dir: Path) -> list[tuple[str, dict[str, Any]]]:
    """Every ge-run evidence file that records at least one synthetic user, oldest first: what G-E has written."""
    out = []
    for p in sorted(ev_dir.glob("ge-run_*.json")):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if d.get("phase") == "ge-run" and (d.get("created") or {}).get("users"):
            out.append((p.name, d))
    return out


def ge_user_ids(runs: list[tuple[str, dict[str, Any]]]) -> set[str]:
    return {u["id"] for _, d in runs for u in d["created"]["users"].values() if u.get("id")}


# ---- entry checks (read-only) ------------------------------------------------------------------------------------------

def outside_unchanged(conn: Any, ev: sv.Evidence) -> bool:
    outside0 = ev.load_json(sv.G008_BEFORE_OUTSIDE)
    if not sv.check("the snapshot of everything outside public taken before 008 is on file", outside0 is not None,
                    sv.G008_BEFORE_OUTSIDE):
        return False
    want = {**outside0, "policies_outside": [*outside0.get("policies_outside", []), *dbcheck.expected_008()["policies"]]}
    od = privprobe.snapshot_differences(want, sv._as_lists(privprobe.outside_snapshot(conn)))
    return sv.check("outside public nothing changed since 008, its one policy aside (Supabase's schemas, roles, memberships, "
                    "default privileges and policies)", not od, "; ".join(od[:2]))


def entry_db_checks(conn: Any, target: LocalTarget | StagingTarget, ev: sv.Evidence, fp: str,
                    runs: list[tuple[str, dict[str, Any]]]) -> bool:
    """The state 008 left. Before the first G-E run: exactly that, with no data. After a recorded G-E run: the same
    schema, grants and history, with that run's synthetic data allowed (ge-status accounts for it)."""
    data_allowed = bool(runs)
    ok = sv.g008_state_checks(conn, target, ev, fp, data_allowed=data_allowed)
    rec, source = recorded_008_evidence(ev.dir)
    ok &= sv.check("the 008 execute evidence is in the evidence folder (migrate-008: pushed, every check passed)", rec is not None, source)
    inv = dbcheck.snapshot_digest(sv._as_lists(dbcheck.catalogue_snapshot(conn)))
    ok &= sv.check("no schema change since 008: the inventory with its grants equals S2 in the 008 execute evidence",
                   rec is not None and rec.get("S2_digest") == inv, f"{inv[:12]}…")
    if data_allowed:
        sv.say(f"  note: {len(runs)} recorded G-E run(s) left synthetic data; ge-status compares the whole database")
    else:
        snap = sv.connect_snapshot(conn)
        same = rec is not None and rec.get("snapshot_digest_after") == dbcheck.snapshot_digest(snap)
        ok &= sv.check("nothing changed since 008: the whole-database snapshot equals the one in the 008 execute evidence",
                       same, f"{dbcheck.snapshot_digest(snap)[:12]}…")
        if same and ev.load_json(GE_BEFORE_SNAPSHOT) is None:
            ev.save_json(GE_BEFORE_SNAPSHOT, snap)          # the reference ge-status compares with
    ok &= outside_unchanged(conn, ev)
    return ok


def entry_api_checks(api: Any) -> bool:
    """Read-only: each call either reads or is refused before anything runs."""
    st, body = api.call("GET", "/auth/v1/settings")
    ok = sv.check("Auth answers the publishable key (its public settings)", st == 200 and isinstance(body, dict), f"HTTP {st}")
    flag = body.get("disable_signup") if isinstance(body, dict) else None
    ok &= sv.check("new sign-ups are off (Auth reports disable_signup)", flag is True, f"disable_signup={flag}")
    st, body = api.call("GET", "/storage/v1/bucket", key="secret")
    got = (sorted([b.get("id"), b.get("public"), b.get("file_size_limit"), sorted(b.get("allowed_mime_types") or [])] for b in body)
           if st == 200 and isinstance(body, list) else None)
    want = sorted([b[0], b[1], b[2], sorted(cast("list[str]", b[3]))] for b in dbcheck.BUCKETS_AFTER_008)
    ok &= sv.check("Storage answers the secret key and reports the three private buckets with 008's limits", got == want,
                   f"HTTP {st}" + ("" if got == want else f" {str(got)[:120]}"))
    st, body = api.call("POST", "/rest/v1/rpc/reject_candidate_document", {"p_document_id": ZERO, "p_reason": "malformed"})
    ok &= sv.check("the Data API knows 008's function: without a session it is refused for permission (401), not unknown (404)",
                   st == 401 and sqlstate(body) == "42501", f"HTTP {st} {sqlstate(body)}")
    st, body = api.call("GET", "/rest/v1/opportunity_pipeline?select=job_id&limit=1")
    ok &= sv.check("the Data API knows 007's tables: without a session a read is refused for permission (401), not unknown (404)",
                   st == 401 and sqlstate(body) == "42501", f"HTTP {st} {sqlstate(body)}")
    return ok


# ---- the database parts of the run -----------------------------------------------------------------------------------

def register_owner(conn: Any, user_id: str, known: set[str]) -> tuple[bool, str]:
    """Make `user_id` the app owner. An empty app_owner is filled; an owner that an earlier recorded G-E run created is
    replaced; any other owner is never touched. Returns (done, what happened)."""
    with conn.transaction():
        row = conn.execute("select owner_id::text from public.app_owner for update").fetchone()
        if row is None:
            conn.execute("insert into public.app_owner(owner_id) values (%s)", (user_id,))
            return True, "registered; app_owner was empty"
        if row[0] not in known:
            return False, "app_owner holds a user that no recorded G-E run created; it was not replaced"
        conn.execute("delete from public.app_owner")
        conn.execute("insert into public.app_owner(owner_id) values (%s)", (user_id,))
        return True, "registered in place of an earlier G-E run's synthetic owner"


def replay_demo(conn: Any, target: LocalTarget | StagingTarget) -> tuple[SyncReport, str] | None:
    """The synthetic --demo daily run (fictional candidate, synthetic postings, no CV, nothing sent), replayed for the
    app owner through pipeline_transition() in one transaction. The temporary state folder is removed afterwards."""
    from internpilot.cli import daily_run

    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = daily_run.main(["--demo", "--no-cv", "--now", DEMO_NOW], root=ROOT)
    out = buf.getvalue()
    m = re.search(r"^details:\s+(\S+)/run_report_", out, re.MULTILINE)
    if rc != 0 or m is None:
        return None
    state_dir = Path(m.group(1))
    try:
        store = Store.load(state_dir / "state.json")
        with conn.transaction():
            rep = sync_store(conn, store, target=target)
    finally:
        shutil.rmtree(state_dir, ignore_errors=True)
    states = re.search(r"^states:\s+(.*)$", out, re.MULTILINE)
    return rep, states.group(1).strip() if states else ""


def worker_env(target: LocalTarget | StagingTarget, tag: str) -> dict[str, str]:
    """Nothing inherited apart from PATH and HOME; every outward action off; this tree's code first on the path."""
    return {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": os.environ.get("HOME", "/tmp"), "LANG": "C.UTF-8",
            "LC_ALL": "C.UTF-8", "PYTHONPATH": str(ROOT / "agents" / "src"), "PYTHONDONTWRITEBYTECODE": "1",
            "SUPABASE_DATABASE_URL": target.dsn, "SUBMISSION_MODE": "disabled", "WORKER_MODE": "dry_run",
            "MODEL_CALLS_ENABLED": "false", "ENABLE_REAL_JOB_FETCH": "false", "DAILY_APPLICATION_LIMIT": "0",
            "EMAIL_DELIVERY_MODE": "disabled", "WORKER_ID": f"ge-{tag}"}


def worker_code(target: LocalTarget | StagingTarget, tag: str) -> Path | None:
    """Where the worker's `internpilot` package is imported from, with exactly the worker's environment."""
    r = subprocess.run([sys.executable, "-B", "-c", "import internpilot; print(internpilot.__file__)"], cwd=ROOT / "agents",
                       env=worker_env(target, tag), capture_output=True, text=True, timeout=60, check=False)
    return Path(r.stdout.strip()).resolve() if r.returncode == 0 and r.stdout.strip() else None


def worker_once(target: LocalTarget | StagingTarget, what: str, tag: str) -> subprocess.CompletedProcess[str]:
    """The worker, from this tree's code (not the virtual environment's installed copy), with every outward action off."""
    return subprocess.run([sys.executable, "-B", "-m", "internpilot.worker", "--once", what], cwd=ROOT / "agents",
                          env=worker_env(target, tag), capture_output=True, text=True, timeout=180, check=False)


# ---- the write run ------------------------------------------------------------------------------------------------------

class GeRun:
    """Section 4 of docs/v2/25, in order. Every step that writes is followed by checks; the first failure stops the run."""

    def __init__(self, api: Any, conn: Any, target: LocalTarget | StagingTarget, ev: sv.Evidence, *,
                 runs: list[tuple[str, dict[str, Any]]], files_dir: Path, private_root: Path,
                 sleep: Callable[[float], None] = time.sleep) -> None:
        self.api, self.conn, self.target, self.ev, self.runs, self.sleep = api, conn, target, ev, runs, sleep
        self.files_dir, self.private_root = files_dir, private_root
        self.tag = secrets.token_hex(4)
        self.user: dict[str, dict[str, str]] = {}
        self.tok: dict[str, str] = {}
        self.docs: dict[str, dict[str, str]] = {}
        self.created: dict[str, Any] = {"tag": self.tag, "users": {}, "owner": None, "documents": {}, "replay": None,
                                        "login_file": None, "files_dir": None}
        ev.data["created"] = self.created

    # -- request helpers
    def _who(self, who: str | None) -> tuple[str, str | None]:
        return ("secret" if who == "service" else "publishable"), (self.tok.get(who) if who in ("A", "B") else None)

    def rest(self, method: str, path: str, body: Any = None, who: str | None = None, prefer: str | None = None) -> tuple[int, Any]:
        key, token = self._who(who)
        st, out = self.api.call(method, "/rest/v1" + path, body, key=key, token=token, headers={"Prefer": prefer} if prefer else None)
        return int(st), out

    def rpc(self, fn: str, args: dict[str, Any], who: str | None) -> tuple[int, Any]:
        return self.rest("POST", f"/rpc/{fn}", args, who)

    def storage(self, method: str, path: str, body: Any = None, who: str | None = None,
                headers: dict[str, str] | None = None) -> tuple[int, Any]:
        key, token = self._who(who)
        st, out = self.api.call(method, "/storage/v1" + path, body, key=key, token=token, headers=headers)
        return int(st), out

    def signed_upload(self, who: str, bucket: str, key: str, data: bytes, content_type: str) -> tuple[int, Any, bool]:
        st, body = self.storage("POST", f"/object/upload/sign/{bucket}/{key}", {}, who)
        tok = upload_token(body) if st == 200 else None
        if not tok:
            return st, body, False
        st, body = self.storage("PUT", f"/object/upload/sign/{bucket}/{key}?token={urllib.parse.quote(tok, safe='')}", data, who,
                                {"Content-Type": content_type})
        return st, body, True

    def stored(self, bucket: str, key: str) -> bool:
        row = self.conn.execute("select exists (select 1 from storage.objects where bucket_id = %s and name = %s)", (bucket, key)).fetchone()
        return bool(row and row[0])

    def status(self, doc: str) -> str | None:
        st, body = self.rest("GET", f"/candidate_documents?id=eq.{doc}&select=status", None, "A")
        return body[0]["status"] if st == 200 and isinstance(body, list) and body else None

    def register(self, label: str, kind: str, content_type: str, size: int) -> tuple[str, str, str]:
        st, body = self.rpc("register_candidate_document", {"p_kind": kind, "p_content_type": content_type, "p_size_bytes": size,
                                                             "p_label": f"ge-{label}"}, "A")
        row = body[0] if st == 200 and isinstance(body, list) and body and isinstance(body[0], dict) else {}
        doc, key = str(row.get("document_id") or ""), str(row.get("storage_key") or "")
        bucket = "application-receipts" if kind == "application_receipt" else "candidate-originals"
        must(f"A registers the '{label}' document; the database assigns its key in A's folder", is_uuid(doc)
             and key.startswith(self.user["A"]["id"] + "/"), f"HTTP {st}")
        self.docs[label] = {"id": doc, "key": key, "bucket": bucket}
        self.created["documents"][label] = {"id": doc, "bucket": bucket, "key": key}
        return doc, key, bucket

    # -- steps
    def run(self) -> None:
        for step in (self.users, self.owner, self.sign_in, self.owner_functions, self.uploads, self.limits, self.rejection,
                     self.pipeline, self.worker, self.read_matrix, self.browser_files):
            sv.say(f"## {step.__doc__}")
            step()

    def users(self) -> None:
        """synthetic users (admin API; created confirmed, so no email is sent)"""
        for name in ("A", "B"):
            email, pw = f"ge-{name.lower()}-{self.tag}@{EMAIL_DOMAIN}", secrets.token_urlsafe(24)
            sv.SECRETS.append(pw)
            st, body = self.api.call("POST", "/auth/v1/admin/users", {"email": email, "password": pw, "email_confirm": True}, key="secret")
            uid = str(body.get("id") or "") if isinstance(body, dict) else ""
            if is_uuid(uid):
                self.created["users"][name] = {"id": uid, "email": email}
                self.user[name] = {"id": uid, "email": email, "password": pw}
            must(f"synthetic user {name} is created through the admin API, already confirmed, under {EMAIL_DOMAIN}",
                 st in (200, 201) and is_uuid(uid) and isinstance(body, dict) and bool(body.get("email_confirmed_at")),
                 f"HTTP {st} {'' if is_uuid(uid) else message(body)[:80]}")

    def owner(self) -> None:
        """owner registration (database)"""
        a = self.user["A"]["id"]
        done, how = register_owner(self.conn, a, ge_user_ids(self.runs))
        row = self.conn.execute("select owner_id::text from public.app_owner").fetchone()
        if done:
            self.created["owner"] = a
        must("user A is the app owner", done and row is not None and row[0] == a, how)

    def sign_in(self) -> None:
        """password sign-in"""
        for name in ("A", "B"):
            st, body = self.api.call("POST", "/auth/v1/token?grant_type=password",
                                     {"email": self.user[name]["email"], "password": self.user[name]["password"]})
            tok = str(body.get("access_token") or "") if isinstance(body, dict) else ""
            if tok:
                sv.SECRETS.extend(t for t in (tok, str(body.get("refresh_token") or "")) if t)
                self.tok[name] = tok
            must(f"{name} signs in with the password and the publishable key", st == 200 and bool(tok), f"HTTP {st}")

    def owner_functions(self) -> None:
        """owner functions and refusals (Data API)"""
        a = self.user["A"]["id"]
        st, pid = self.rpc("create_profile_version", {"p_career_brief": {"tracks": ["Synthetic"], "fixture": True}}, "A")
        must("A creates a profile version through the owner function", st == 200 and is_uuid(pid), f"HTTP {st}")
        st, body = self.rest("POST", "/evidence_facts", {"owner_id": a, "profile_id": pid, "category": "skill",
                                                        "claim": "Synthetic G-E fact, not a real claim", "source_ref": "ge:synthetic"},
                             "A", "return=representation")
        fid = body[0].get("id") if st == 201 and isinstance(body, list) and body and isinstance(body[0], dict) else None
        must("A inserts an unverified synthetic fact through 009's column grants", is_uuid(fid), f"HTTP {st}")
        st, _ = self.rpc("verify_fact", {"p_fact_id": fid, "p_verified": True}, "A")
        must("A verifies the fact through the owner function", st in (200, 204), f"HTTP {st}")
        st, body = self.rest("PATCH", f"/evidence_facts?id=eq.{fid}", {"claim": "tampered"}, "A", "return=representation")
        must("A cannot edit a verified fact directly: no row changes", st == 200 and body == [], f"HTTP {st}")
        st, body = self.rpc("set_profile_eligibility", {"p_work_auth_status": "owner_confirmed", "p_school_eligibility_status": "unknown",
                                                        "p_availability_start": None, "p_availability_end": None,
                                                        "p_attestation": False, "p_attestation_text": None}, "A")
        must("eligibility without the owner's attestation is refused (ATTESTATION_REQUIRED)", st >= 400 and "ATTESTATION_REQUIRED" in message(body),
             f"HTTP {st}")
        st, body = self.rest("PATCH", f"/candidate_profiles?id=eq.{pid}", {"work_auth_status": "owner_confirmed"}, "A")
        must("A cannot set work_auth_status by a direct update (no grant)", permission_refused(st, body), f"HTTP {st} {sqlstate(body)}")
        st, body = self.rpc("enqueue_work_item", {"p_kind": "execute_application", "p_payload": {}, "p_idempotency_key": f"ge-{self.tag}-x"}, "A")
        must("execute_application cannot be queued by the owner (KIND_NOT_ALLOWED)", st >= 400 and "KIND_NOT_ALLOWED" in message(body), f"HTTP {st}")
        st, body = self.rest("POST", "/approvals", {"owner_id": a, "package_id": str(uuid.uuid4()), "decision": "rejected"}, "A")
        must("A cannot write approvals directly (no grant)", permission_refused(st, body), f"HTTP {st} {sqlstate(body)}")
        st, body = self.rpc("create_profile_version", {"p_career_brief": {}}, "B")
        must("B is refused by the owner functions (NOT_OWNER)", st >= 400 and "NOT_OWNER" in message(body), f"HTTP {st}")
        st, body = self.rpc("approve_package", {"p_package_id": str(uuid.uuid4()), "p_expected_package_sha256": "a" * 64,
                                                "p_expected_cv_sha256": "a" * 64, "p_expected_answers_sha256": "a" * 64,
                                                "p_package_version": 1, "p_execution_mode": "assisted", "p_explicit_confirm": True,
                                                "p_consent_text": "synthetic"}, "B")
        must("B cannot approve a package (NOT_OWNER)", st >= 400 and "NOT_OWNER" in message(body), f"HTTP {st}")

    def uploads(self) -> None:
        """uploads, signed URLs and privacy (002)"""
        data = ge_files.pdf()
        doc, key, bucket = self.register("valid", "original_cv", ge_files.PDF, len(data))
        st, body, _ = self.signed_upload("A", bucket, key, data, ge_files.PDF)
        must("A uploads a valid synthetic PDF to its registered key through a signed URL", st == 200, f"HTTP {st} {message(body)[:60]}")
        st, _ = self.rpc("mark_candidate_document_uploaded", {"p_document_id": doc, "p_sha256": hashlib.sha256(data).hexdigest()}, "A")
        must("A records it as uploaded with its hash", st in (200, 204) and self.status(doc) == "uploaded", f"HTTP {st}")
        st, body = self.storage("POST", f"/object/sign/{bucket}/{key}", {"expiresIn": 3}, "A")
        signed = str(body.get("signedURL") or "") if isinstance(body, dict) else ""
        must("A creates a 3-second signed download URL", st == 200 and bool(signed), f"HTTP {st}")
        st, body = self.api.call("GET", "/storage/v1" + signed)
        must("the signed URL returns the same bytes before it expires", st == 200 and body == data, f"HTTP {st}")
        self.sleep(5)
        st, _ = self.api.call("GET", "/storage/v1" + signed)
        must("the signed URL is refused after it expires", denied(st), f"HTTP {st}")
        st, _ = self.api.call("GET", f"/storage/v1/object/public/{bucket}/{key}")
        must("the public URL is refused (private bucket)", denied(st), f"HTTP {st}")
        st, _ = self.storage("POST", f"/object/sign/{bucket}/{key}", {"expiresIn": 60}, "B")
        must("B cannot sign A's object", denied(st), f"HTTP {st}")
        st, _ = self.storage("GET", f"/object/authenticated/{bucket}/{key}", None, "B")
        must("B cannot download A's object", denied(st), f"HTTP {st}")
        st, _ = self.storage("GET", f"/object/authenticated/{bucket}/{key}", None, None)
        must("without a session A's object cannot be downloaded", denied(st), f"HTTP {st}")
        b_key = f"{self.user['B']['id']}/{uuid.uuid4()}.pdf"
        st, _, sent = self.signed_upload("B", bucket, b_key, data, ge_files.PDF)
        must("B, who is not the owner, cannot store a file even in its own folder (refused when the URL is requested or "
             "when the file is sent)", denied(st) and not self.stored(bucket, b_key), f"HTTP {st} {'at upload' if sent else 'at signing'}")

    def limits(self) -> None:
        """bucket limits, enforced by Storage (008)"""
        _, key, bucket = self.register("oversize", "original_cv", ge_files.PDF, LIMIT)
        st, body, signed = self.signed_upload("A", bucket, key, ge_files.sized_pdf(LIMIT + 1), ge_files.PDF)
        must(f"Storage refuses a file one byte over the {LIMIT:,}-byte limit", signed and too_large(st, body),
             f"HTTP {st} {storage_code(body)} {message(body)[:60]}")
        must("nothing was stored for it", not self.stored(bucket, key))
        data = ge_files.pdf()
        _, key, bucket = self.register("wrong-type", "original_cv", ge_files.PDF, len(data))
        st, body, signed = self.signed_upload("A", bucket, key, data, ge_files.PNG)
        must("Storage refuses a type outside candidate-originals' list (PNG), although the database registered the document",
             signed and wrong_type(st, body), f"HTTP {st} {storage_code(body)} {message(body)[:60]}")
        must("nothing was stored for it", not self.stored(bucket, key))
        for label, content_type, data in (("receipt-png", ge_files.PNG, ge_files.png()), ("receipt-jpeg", ge_files.JPEG, ge_files.jpeg())):
            _, key, bucket = self.register(label, "application_receipt", content_type, len(data))
            st, body, _ = self.signed_upload("A", bucket, key, data, content_type)
            must(f"application-receipts accepts a {content_type} receipt", st == 200 and self.stored(bucket, key), f"HTTP {st} {message(body)[:60]}")

    def rejection(self) -> None:
        """the rejection path (008)"""
        bad = ge_files.broken_pdf()
        doc, key, bucket = self.register("broken", "original_cv", ge_files.PDF, len(bad))
        st, body, _ = self.signed_upload("A", bucket, key, bad, ge_files.PDF)
        must("A uploads a broken synthetic PDF (Storage does not inspect content)", st == 200 and self.stored(bucket, key), f"HTTP {st}")
        args = {"p_document_id": doc, "p_reason": "malformed"}
        st, body = self.rpc("reject_candidate_document", args, "B")
        must("B cannot reject A's upload (NOT_OWNER)", st >= 400 and "NOT_OWNER" in message(body), f"HTTP {st}")
        st, body = self.rpc("reject_candidate_document", args, "service")
        must("the secret key cannot call reject_candidate_document() (no EXECUTE)", permission_refused(st, body), f"HTTP {st} {sqlstate(body)}")
        st, body = self.rpc("reject_candidate_document", args, None)
        must("without a session it cannot be called either", permission_refused(st, body), f"HTTP {st} {sqlstate(body)}")
        st, body = self.rpc("reject_candidate_document", {"p_document_id": doc, "p_reason": "because"}, "A")
        must("a reason outside the fixed list is refused (VALIDATION: reason)", st >= 400 and "VALIDATION: reason" in message(body), f"HTTP {st}")
        must("after these refusals the upload is still pending", self.status(doc) == "pending")
        st, _ = self.rpc("reject_candidate_document", args, "A")
        must("A marks the upload failed through 008's function", st in (200, 204) and self.status(doc) == "failed", f"HTTP {st}")
        st, body = self.storage("DELETE", f"/object/{bucket}", {"prefixes": [key]}, "A")
        names = [o.get("name") for o in body if isinstance(o, dict)] if isinstance(body, list) else None
        must("A deletes the failed upload's object, and Storage lists exactly that object as deleted", st == 200 and names == [key],
             f"HTTP {st} {len(names or [])} listed")
        must("the object is gone from Storage", not self.stored(bucket, key))
        valid = self.docs["valid"]
        st, body = self.storage("DELETE", f"/object/{valid['bucket']}", {"prefixes": [valid["key"]]}, "A")
        must("an uploaded document's object cannot be deleted: Storage deletes nothing and lists nothing", st == 200 and body == [],
             f"HTTP {st} {body if isinstance(body, list) else message(body)[:60]}")
        must("the uploaded object is still there", self.stored(valid["bucket"], valid["key"]))
        st, body = self.rpc("reject_candidate_document", {"p_document_id": valid["id"], "p_reason": "malformed"}, "A")
        must("an uploaded document cannot be rejected afterwards (NOT_FOUND_OR_NOT_PENDING)",
             st >= 400 and "NOT_FOUND_OR_NOT_PENDING" in message(body), f"HTTP {st}")

    def pipeline(self) -> None:
        """the 007 pipeline: synthetic replay, reads, one owner decision"""
        replayed = replay_demo(self.conn, self.target)
        must("the synthetic --demo run completes (fictional candidate, synthetic postings, no CV, nothing sent)", replayed is not None)
        assert replayed is not None
        rep, states = replayed
        self.created["replay"] = {**rep.__dict__, "states": states}
        must("the synthetic --demo run replays for owner A, every state change through pipeline_transition()",
             rep.jobs == 9 and rep.registered == 9 and rep.transitions_applied > 0, json.dumps(rep.__dict__))
        a = self.user["A"]["id"]
        st, rows = self.rest("GET", "/opportunity_pipeline?select=job_id,state,owner_id", None, "A")
        must("A reads its 9 opportunities through the Data API", st == 200 and isinstance(rows, list) and len(rows) == 9
             and all(r.get("owner_id") == a for r in rows), f"HTTP {st} {len(rows) if isinstance(rows, list) else '?'}")
        for table in ("job_snapshots", "opportunity_events"):
            st, body = self.rest("GET", f"/{table}?select=owner_id", None, "A")
            must(f"A reads its {table}", st == 200 and isinstance(body, list) and len(body) >= 9 and all(r.get("owner_id") == a for r in body),
                 f"HTTP {st} {len(body) if isinstance(body, list) else '?'}")
        st, body = self.rest("GET", "/opportunity_pipeline?select=job_id", None, "B")
        must("B reads none of A's opportunities", st == 200 and body == [], f"HTTP {st}")
        short = [r for r in rows if r.get("state") == "SHORTLISTED"]
        must("the replay left at least one SHORTLISTED opportunity for the owner's decision", bool(short), str(sorted({r.get('state') for r in rows})))
        job, key = short[0]["job_id"], f"ge-{self.tag}-decision"
        args = {"p_job_id": job, "p_to_state": "REJECTED_BY_OWNER", "p_payload": {"reason": DECISION}, "p_idempotency_key": key}
        st, body = self.rpc("pipeline_transition", args, "B")
        must("B cannot move A's opportunity (NOT_OWNER)", st >= 400 and "NOT_OWNER" in message(body), f"HTTP {st}")
        st, body = self.rpc("pipeline_transition", args, "A")
        must("A makes an owner-only decision through the Data API: SHORTLISTED to REJECTED_BY_OWNER",
             st == 200 and isinstance(body, dict) and body.get("applied") is True and body.get("actor") == "owner", f"HTTP {st} {body if isinstance(body, dict) else ''}")
        st, body = self.rpc("pipeline_transition", args, "A")
        must("repeating it with the same key changes nothing (idempotent)", st == 200 and isinstance(body, dict) and body.get("applied") is False, f"HTTP {st}")
        st, body = self.rpc("pipeline_transition", {**args, "p_to_state": "SHORTLISTED", "p_idempotency_key": key + "-back"}, "A")
        must("a move the state machine does not allow is refused (INVALID_TRANSITION)", st >= 400 and "INVALID_TRANSITION" in message(body), f"HTTP {st}")
        probe = {"p_job_id": str(uuid.uuid4()), "p_to_state": "CLOSED", "p_payload": {"reason": "F1 probe on no existing job"},
                 "p_idempotency_key": f"ge-{self.tag}-f1"}
        st, body = self.rpc("pipeline_transition", probe, "service")
        f1 = "UNAUTHENTICATED" in message(body)
        must("a service call through the Data API writes nothing (F1: refused as unauthenticated, or not found if the platform "
             "marks it as a service call)", st >= 400 and (f1 or "NOT_FOUND" in message(body)),
             f"HTTP {st} {'F1 confirmed: UNAUTHENTICATED' if f1 else message(body)[:60]}")
        self.created["f1"] = "confirmed" if f1 else "not reproduced"

    def worker(self) -> None:
        """the worker against this database (dry run; submissions disabled)"""
        a = self.user["A"]["id"]
        src = worker_code(self.target, self.tag)
        must("the worker imports this tree's code, not another checkout's installed copy",
             src is not None and (ROOT / "agents" / "src").resolve() in src.parents, str(src.parent.name if src else "not importable"))
        r = worker_once(self.target, "heartbeat", self.tag)
        must("the worker records a heartbeat, from this tree's code", r.returncode == 0 and "heartbeat recorded" in r.stdout, f"exit {r.returncode}")
        self.conn.execute("select public.enqueue_system_work(%s, 'heartbeat', '{}'::jsonb, %s)", (a, f"hb:{self.tag}"))
        try:
            self.conn.execute("select public.enqueue_system_work(%s, 'execute_application', '{}'::jsonb, %s)", (a, f"exec:{self.tag}"))
            refused, detail = False, "no error raised"
        except psycopg.Error as e:
            refused, detail = "SUBMISSION_DISABLED" in str(e), str(e).splitlines()[0][:80]
        must("execute_application cannot be queued even by the system (SUBMISSION_DISABLED)", refused, detail)
        r = worker_once(self.target, "drain", self.tag)
        row = self.conn.execute("select status from public.work_items where owner_id = %s and kind = 'heartbeat'", (a,)).fetchone()
        must("the worker drains the queued heartbeat item", r.returncode == 0 and row is not None and row[0] == "succeeded",
             f"exit {r.returncode} status={row[0] if row else None}")

    def read_matrix(self) -> None:
        """what each role reads now, table by table (section 4)"""
        a = self.user["A"]["id"]
        mine = {"candidate_documents": len(self.docs), "opportunity_pipeline": 9, "app_owner": 1}
        for table in READ_TABLES:
            st, body = self.rest("GET", f"/{table}?select=*&limit=1000", None, None)
            must(f"{table}: no session is refused (401)", st == 401 and sqlstate(body) == "42501", f"HTTP {st}")
            st, body = self.rest("GET", f"/{table}?select=*&limit=1000", None, "B")
            want = dbcheck.transition_count() if table == REFERENCE_TABLE else 0
            must(f"{table}: B reads {want} rows", st == 200 and isinstance(body, list) and len(body) == want,
                 f"HTTP {st} {len(body) if isinstance(body, list) else '?'}")
            st, body = self.rest("GET", f"/{table}?select=*&limit=1000", None, "A")
            n = len(body) if isinstance(body, list) else -1
            must(f"{table}: A reads only its own rows" + (f" ({mine[table]})" if table in mine else ""),
                 st == 200 and n >= 0 and all(r.get("owner_id", a) == a for r in body) and (table not in mine or n == mine[table]),
                 f"HTTP {st} {n}")
            st, body = self.rest("GET", f"/{table}?select=*&limit=1", None, "service")
            if table in SERVICE_READS:
                sv.say(f"  [INFO] {table}: the secret key's read answered HTTP {st} (granted by 009; its result is recorded, not judged)")
                self.ev.data.setdefault("service_reads", {})[table] = st
            else:
                must(f"{table}: the secret key is refused (no grant)", permission_refused(st, body), f"HTTP {st} {sqlstate(body)}")
        st, body = self.rest("GET", "/opportunity_pipeline?select=owner_id,job_id", None, "service")
        must("the secret key reads the two key columns of opportunity_pipeline (009's column grant)", st == 200 and isinstance(body, list)
             and len(body) >= 9, f"HTTP {st} {len(body) if isinstance(body, list) else '?'}")

    def browser_files(self) -> None:
        """the files for the browser part (git-ignored, mode 600; nothing printed)"""
        folder = self.files_dir
        folder.mkdir(parents=True, exist_ok=True)
        login = folder / f"ge_owner_login_{self.tag}.json"
        fd = os.open(login, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"note": "synthetic, staging-only G-E user for the browser part (docs/v2/25); not a real person",
                       "email": self.user["A"]["email"], "password": self.user["A"]["password"], "user_id": self.user["A"]["id"],
                       "tag": self.tag}, f, indent=1)
        files = folder / f"ge_files_{self.tag}"
        files.mkdir(mode=0o700)
        for name, (data, _) in ge_files.browser_set().items():
            (files / name).write_bytes(data)
            (files / name).chmod(0o600)
        self.created["login_file"], self.created["files_dir"] = str(login), str(files)
        private = self.private_root.resolve()
        must(f"A's login and the synthetic files are written inside {private.name}/ with mode 600 (git-ignored on the Mac)",
             private in login.resolve().parents and (login.stat().st_mode & 0o777) == 0o600
             and all((p.stat().st_mode & 0o777) == 0o600 for p in files.iterdir()), login.name)


# ---- phases --------------------------------------------------------------------------------------------------------------

def phase_preflight(conn: Any, target: LocalTarget | StagingTarget, ev: sv.Evidence, fp: str, api: Any) -> None:
    sv.say("## ge-preflight (read-only)")
    if not sv.session_read_only(conn, "this session is read-only (the server refuses any write, DDL included)"):
        return
    runs = recorded_ge_runs(ev.dir)
    entry_db_checks(conn, target, ev, fp, runs)
    sv.readonly_probe_checks(conn, ev, "authorization", target="008")
    sv.say("## the services (read-only calls)")
    entry_api_checks(api)
    sv.say("  (read-only; the write run needs the owner's instruction 'EXECUTE G-E ON STAGING' and --execute-ge)")


def phase_run(conn: Any, target: LocalTarget | StagingTarget, ev: sv.Evidence, fp: str, api: Any, *, files_dir: Path,
              private_root: Path, sleep: Callable[[float], None]) -> None:
    sv.say("## ge-run: entry checks, repeated immediately before the first write")
    runs = recorded_ge_runs(ev.dir)
    ok = entry_db_checks(conn, target, ev, fp, runs)
    ok &= sv.readonly_probe_checks(conn, ev, "authorization_before", target="008")
    ok &= entry_api_checks(api)
    if not ok:
        sv.say("REFUSED: a check above failed; nothing was written")
        return
    run = GeRun(api, conn, target, ev, runs=runs, files_dir=files_dir, private_root=private_root, sleep=sleep)
    try:
        run.run()
        sv.say(f"## done: synthetic data kept (docs/v2/25, option A); run tag {run.tag}")
    except Stop as e:
        sv.say(f"STOP at: {e}. What was created stays and is listed in the evidence; no retry, no cleanup (docs/v2/25, section 7)")
    except Exception as e:  # noqa: BLE001 - recorded as a failed check; nothing more runs, nothing is retried
        sv.check("the run completed without an unexpected error", False, f"{type(e).__name__}: {str(e).splitlines()[0][:120] if str(e) else ''}")
        sv.say("STOP: unexpected error. What was created stays and is listed in the evidence; no retry, no cleanup")


def phase_status(conn: Any, target: LocalTarget | StagingTarget, ev: sv.Evidence, fp: str) -> None:
    sv.say("## ge-status (read-only)")
    if not sv.session_read_only(conn, "this session is read-only (the server refuses any write, DDL included)"):
        return
    runs = recorded_ge_runs(ev.dir)
    sv.check("a G-E run is on file", bool(runs), ", ".join(n for n, _ in runs) or "none")
    sv.g008_state_checks(conn, target, ev, fp, data_allowed=True)
    rec, source = recorded_008_evidence(ev.dir)
    inv = dbcheck.snapshot_digest(sv._as_lists(dbcheck.catalogue_snapshot(conn)))
    sv.check("no schema change since 008: the inventory with its grants equals S2 in the 008 execute evidence",
             rec is not None and rec.get("S2_digest") == inv, source)
    outside_unchanged(conn, ev)
    before = ev.load_json(GE_BEFORE_SNAPSHOT)
    if sv.check("the whole-database snapshot taken before the first G-E run is on file", before is not None, GE_BEFORE_SNAPSHOT):
        changes = sv.snapshot_changes(before, sv.connect_snapshot(conn))
        ev.data["changes"] = changes
        sv.check("whole-database comparison: only the counts of auth users and storage objects changed (data, never schema)",
                 set(changes) <= {"auth_users", "storage_objects"}, ", ".join(sorted(changes)))
    ids = ge_user_ids(runs)
    users = [r[0] for r in conn.execute("select id::text from auth.users").fetchall()]
    sv.check(f"every auth user is a synthetic G-E user under {EMAIL_DOMAIN}", set(users) <= ids and conn.execute(
        "select count(*) from auth.users where email not like %s", (f"%@{EMAIL_DOMAIN}",)).fetchone()[0] == 0, f"{len(users)} user(s)")
    last = runs[-1][1]["created"] if runs else {}
    row = conn.execute("select owner_id::text from public.app_owner").fetchone()
    sv.check("the app owner is user A of the latest G-E run", row is not None and row[0] == (last.get("users", {}).get("A") or {}).get("id"),
             runs[-1][0] if runs else "")
    sv.readonly_probe_checks(conn, ev, "authorization", target="008")
    ev.data["end_state"] = {
        "auth_users": len(users),
        "objects_by_bucket": dict(conn.execute("select bucket_id, count(*) from storage.objects group by 1 order by 1").fetchall()),
        "documents_by_status": dict(conn.execute("select status, count(*) from public.candidate_documents group by 1 order by 1").fetchall()),
        "rows": {t: n for t, n in dbcheck.table_rows(conn).items() if n},
    }
    sv.say("  end state: " + json.dumps(ev.data["end_state"], default=str)[:400])


# ---- command line --------------------------------------------------------------------------------------------------------

def api_url_check(target: StagingTarget) -> tuple[str, bool, str]:
    parts = urllib.parse.urlsplit(target.api_url or "")
    ok = (parts.scheme == "https" and parts.hostname == f"{target.project_ref}.supabase.co" and parts.path in ("", "/")
          and not parts.query and not parts.port)
    return ("the API URL is https://<this project>.supabase.co, nothing else", ok, (parts.hostname or "?").replace(target.project_ref, target.project_ref[:4] + "…"))


def key_kind(key: str, ref: str) -> str:
    """What a Supabase API key is, read offline: 'publishable' or 'secret' (the current formats), 'anon' or
    'service_role' (a legacy JWT key of exactly this project), else 'unknown'. The key itself is never shown."""
    if key.startswith("sb_publishable_"):
        return "publishable"
    if key.startswith("sb_secret_"):
        return "secret"
    parts = key.split(".")
    if len(parts) == 3 and key.startswith("eyJ"):
        try:
            claims = json.loads(base64.urlsafe_b64decode(parts[1] + "=" * (-len(parts[1]) % 4)))
        except (ValueError, binascii.Error):
            return "unknown"
        if isinstance(claims, dict) and claims.get("ref") == ref and claims.get("role") in ("anon", "service_role"):
            return str(claims["role"])
    return "unknown"


def api_key_checks(target: StagingTarget) -> list[tuple[str, bool, str]]:
    """Offline: each key is the kind its name says, so a swapped pair or another project's legacy key is refused
    before anything is contacted, and the secret key can never reach the browser through the publishable slot."""
    pub = key_kind(target.publishable_key or "", target.project_ref)
    sec = key_kind(target.secret_key or "", target.project_ref)
    return [("STAGING_PUBLISHABLE_KEY is a publishable key (sb_publishable_..., or this project's legacy anon key)",
             pub in ("publishable", "anon"), pub),
            ("STAGING_SECRET_KEY is a secret key (sb_secret_..., or this project's legacy service_role key)",
             sec in ("secret", "service_role"), sec)]


def main(argv: list[str] | None = None, *, api_factory: Callable[[Any], Any] | None = None,
         sleep: Callable[[float], None] = time.sleep) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--staging-env", help="explicit staging env file (STAGING_* names), owner-approved")
    ap.add_argument("--expect-ref", help="the approved staging project ref, typed for this command")
    ap.add_argument("--repo-root", help="the InternPilot checkout whose private/ folder holds the staging files and evidence")
    ap.add_argument("--local-dsn", help="offline rehearsal only: a throwaway local database, with an emulated API")
    ap.add_argument("--phase", required=True, choices=PHASES)
    ap.add_argument("--expect-server-fingerprint", help="SHA-256 of the server's system identifier (G-B evidence)")
    ap.add_argument("--execute-ge", action="store_true", help="ge-run only: write synthetic data (owner's 'EXECUTE G-E ON STAGING')")
    ap.add_argument("--evidence-dir", help="default: <repo root>/private/internpilot2/staging_evidence")
    ap.add_argument("--files-dir", help="--local-dsn only: where the rehearsal writes the synthetic login and files")
    a = ap.parse_args(argv)
    sv.RESULTS.clear()
    sv.LINES.clear()
    sv.SECRETS.clear()
    sv.say(f"# P4.4 G-E — phase={a.phase} — {datetime.now().astimezone().isoformat(timespec='seconds')}")
    fp = (a.expect_server_fingerprint or "").strip().lower()
    if not re.fullmatch(r"[0-9a-f]{64}", fp):
        sv.say("REFUSED: --expect-server-fingerprint <64 hex characters> is required (G-B evidence)")
        return 2
    if a.execute_ge and a.phase != "ge-run":
        sv.say(f"REFUSED: --execute-ge does not belong to --phase {a.phase}")
        return 2
    if a.files_dir and not a.local_dsn:
        sv.say("REFUSED: --files-dir is for the offline rehearsal only; on staging the files go to private/internpilot2/staging")
        return 2
    if a.phase == "ge-run" and not a.execute_ge:
        sv.say("REFUSED: ge-run writes synthetic data; it needs --execute-ge, on the owner's instruction 'EXECUTE G-E ON STAGING'. "
               "The read-only checks are --phase ge-preflight")
        return 2
    try:
        root = checked_repo_root(a.repo_root) if a.repo_root else ROOT
        if a.staging_env and a.local_dsn:
            raise TargetRefused("give either --staging-env or --local-dsn, not both")
        if a.staging_env:
            staging = resolve_staging(a.staging_env, root, expect_ref=a.expect_ref, need_api=True)
            sv.SECRETS.extend(staging.secrets())
            target: LocalTarget | StagingTarget = staging
        elif a.local_dsn:
            if a.expect_ref:
                raise TargetRefused("--expect-ref belongs to --staging-env, not to a local rehearsal")
            if api_factory is None or not a.files_dir:
                raise TargetRefused("a local target has no Supabase services; only the rehearsal (scripts/ge_rehearsal.py) runs "
                                    "it, with an emulated API and --files-dir")
            sv.SECRETS.extend(dsn_secrets(a.local_dsn))
            target = resolve_local(a.local_dsn)
        else:
            raise TargetRefused("no target: pass --staging-env <file> and --expect-ref <ref>")
    except TargetRefused as e:
        sv.say(f"REFUSED: {e}")
        return 2
    sv.say(f"target: {target.label()}")
    ev = sv.Evidence(Path(a.evidence_dir) if a.evidence_dir else root / "private" / "internpilot2" / "staging_evidence", a.phase)
    if isinstance(target, StagingTarget):
        sv.say("## pre-connection target verification (nothing has been contacted yet)")
        shown = [sv.check(n, ok, d) for n, ok, d in [*preconnect_checks(target, root), api_url_check(target), *api_key_checks(target)]]
        if not all(shown):
            sv.say("REFUSED: the target does not match the owner's approval; no connection was opened")
            ev.data["refused"] = "pre-connection verification failed"
            ev.finish()
            return 2
        ev.data["preconnect"] = [{"check": n, "ok": ok, "detail": d} for n, ok, d in sv.RESULTS]
        api = Api(str(target.api_url), str(target.publishable_key), str(target.secret_key))
    else:
        assert api_factory is not None
        api = api_factory(target)
    try:
        with psycopg.connect(target.dsn, autocommit=True, application_name="internpilot-ge", connect_timeout=15) as conn:
            if isinstance(target, StagingTarget):
                assert_connected_as(conn, target)          # the open connection is the approved endpoint
            if a.phase == "ge-preflight":
                phase_preflight(conn, target, ev, fp, api)
            elif a.phase == "ge-run":
                files_dir = Path(a.files_dir) if a.files_dir else root / LOGIN_DIR
                phase_run(conn, target, ev, fp, api, files_dir=files_dir,
                          private_root=files_dir if a.files_dir else root / "private", sleep=sleep)
            else:
                phase_status(conn, target, ev, fp)
    except (TargetRefused, psycopg.Error) as e:
        sv.check("connection and target verification", False, str(e).splitlines()[0][:160])
    finally:
        path = ev.finish()
        failed = [n for n, ok, _ in sv.RESULTS if not ok]
        sv.say(f"\n## {len(sv.RESULTS) - len(failed)} passed, {len(failed)} failed — evidence: {path.name}")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
