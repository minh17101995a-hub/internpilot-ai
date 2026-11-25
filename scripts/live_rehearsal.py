#!/usr/bin/env python3
"""P4.5 offline rehearsal (docs/v2/31, sections 7 to 9): every command of scripts/live_rollout.py, with the pinned
Supabase CLI, on a throwaway cluster built like a project of the OLDER kind that holds data. Local only; it never
touches a hosted project, and it writes nothing under private/.

    INTERNPILOT_SUPABASE_CLI=<pinned supabase 2.122.0 binary> \\
      python3 scripts/live_rehearsal.py --pg-bin <PostgreSQL 17 bin dir> [--profile legacy|legacy-functions|mixed]
                                        [--model <live-state_inventory_....json>] [--out <summary.json>]
                                        [--locale en_US.UTF-8] [--keep-evidence <empty or new folder>]

The cluster looks like the live project as far as the commands can see, and unlike staging in the three ways that
matter: TLS with verify-full and a password for TCP; `postgres` is NOT a superuser, owns the database and runs every
command; the default privileges are the older ones (the API roles get everything on new tables and sequences, and with
`legacy-functions` on new functions too); 001-006 are pushed through the pinned CLI, as they reached the live project;
there is NO staging marker; and the database holds synthetic rows, an Auth user and stored-object records.

`mixed` is the picture the live project most likely has since 30 Oct 2026: 001-006 were made under the older default
privileges (as with `legacy-functions`), and then Supabase gave every existing project its new default privileges
(changelog of 28 Apr 2026). Older grants on the existing objects, new defaults for anything made later.

--model <state file>: instead of a profile, the cluster is built from what a real read-only inventory recorded: its
default-privilege entries, and then, after 001-006 are pushed, exactly the recorded grants on every object. A
project's grants are its history, not a function of its defaults today. The script then checks that the model was
built as recorded, digest for digest: schema inventory, exact grants, default privileges. For the grants that is true
by construction, since they are copied in from the record: the check shows that the model is the recorded picture, not
that the defaults explain the grants. That is the check of gate L4, and it reads only the file it is given.

What it drives, each with its own before/after measurement:
A. connect and inventory, read-only; the refusals (no fingerprint, another server, a staging marker, an object of
   another owner, a rehearsal without its own evidence folder)
A2. the backup of that day (scripts/live_backup.py): the refusals (a folder that is not empty, a folder git could
   pick up, another server, a table of storage the role may not read, row-level security that would stop pg_dump),
   a table left out by name and recorded as not in the backup, the dump with its record, the restore test in a throwaway cluster without a network
   address and in another time zone, the check of the copy of the stored files (complete, one file missing, one
   file with other content), a dump that changed after it was recorded, and a run without the files
B. 009: refusals (no reference, a wrong reference, a change since the reference, a worker session, a wrong rollback
   digest, a wrong phrase, no backup record, a backup of another day, a transaction another session left open; no checkout of the web app in use, an app outside the 009 matrix, an app that is not what
   git holds, an app that changed after the dry run), the dry run, a lock taken just as the push starts (the tool's
   watchdog cancels the push; the rehearsal waits 3 s, not 30), a push stopped while it waits for a lock, by the
   timeout and by Ctrl-C, with the lock let go only afterwards (the tool ends the push's server session first, so it
   never commits later), the execution, the validation
C. 007 and 008 the same way; before 008 a second backup, because the first no longer holds the data after 007; 008
   also refused on a backup without a checked copy of the stored files and when a file was stored after the backup; then what every API role can really do, statement by statement. Runs cut off on
   purpose: 009 the moment its push starts, 008 right after its commit; validate-NNN then finds out what happened,
   also from an intent record alone
D. the reverts in reverse order (008, 007, 009), each as a new migration, back to the state before; the revert of 008
   cut off right after its commit, found out by the same revert run again as a dry run; the revert of 009 left waiting
   with no way to end it, so that its dry run says "not settled yet" until that session has ended
E. with --profile only: a second cluster built from the first one's own inventory, to prove the model check itself
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import io
import json
import os
import secrets
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "agents" / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import gc0_rehearsal as g0
import gc3_rehearsal as g3
import gd_rehearsal as gd
import live_backup as lb
import live_rollout as lr
import psycopg
import staging_validate as sv
from psycopg import sql

from internpilot import dbcheck, livecheck, privileges, privprobe, rehearsal, release
from internpilot import live_target as lt
from internpilot.targets import SUPABASE_CLI, TargetRefused

STEPS: list[dict[str, Any]] = []
EVIDENCE: dict[str, Any] = {}
ROLES = ("public", "anon", "authenticated", "service_role")
PROFILES = ("legacy", "legacy-functions", "mixed")
# Supabase's changelog of 28 Apr 2026, applied to every existing project on 30 Oct 2026 (the `mixed` profile)
NEW_DEFAULTS_2026 = (
    ("alter default privileges for role postgres in schema public revoke select, insert, update, delete on tables "
     "from anon, authenticated, service_role"),
    ("alter default privileges for role postgres in schema public revoke usage, select on sequences "
     "from anon, authenticated, service_role"))
OWNER_ID = uuid.UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa1")


# A synthetic web app: what the app in use does in kind (reads, one column-granted write, one function), nothing real.
APP_FILES = {
    "apps/web/src/lib/db/jobs.ts": (
        'export const jobs = async () => await supabase.from("jobs").select("id, title").order("last_seen_at").limit(5);\n'
        'export const fact = async (c: string) => await supabase.from("evidence_facts").update({ claim: c }).eq("id", 1);\n'
        'export const review = async (id: string) => await supabase.rpc("review_fact", { p_fact_id: id });\n'),
    "apps/web/src/lib/supabase/server.ts": (
        'import { createServerClient } from "@supabase/ssr";\n'
        "export const make = () => createServerClient(process.env.NEXT_PUBLIC_SUPABASE_URL!, "
        "process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY!, { cookies: {} });\n"),
}
# What the owner's downloads of the two stored files would be: synthetic bytes of the registered size, nothing real.
SYNTHETIC_FILES = {"uploaded": b"%PDF-1.4\n% synthetic uploaded document, no real content\n".ljust(2048, b"u"),
                   "pending": b"%PDF-1.4\n% synthetic pending document, no real content\n".ljust(2048, b"p")}
APP_OUTSIDE_009 = 'export const all = async () => await supabase.from("applications").select("*");\n'


def app_git(root: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(root), "-c", "user.name=rehearsal", "-c", "user.email=rehearsal@example.test",
                    "-c", "commit.gpgsign=false", *args], check=True, capture_output=True)


def app_commit(root: Path, name: str, text: str, message: str) -> None:
    (root / name).parent.mkdir(parents=True, exist_ok=True)
    (root / name).write_text(text, encoding="utf-8")
    app_git(root, "add", "-A")
    app_git(root, "commit", "-q", "-m", message)


def app_checkout(root: Path) -> Path:
    """A throwaway checkout that holds the synthetic web app, committed."""
    root.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(root)], check=True, capture_output=True)
    for name, text in APP_FILES.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")
    app_git(root, "add", "-A")
    app_git(root, "commit", "-q", "-m", "the web app in use (synthetic)")
    return root


def step(name: str, ok: bool, detail: str = "") -> bool:
    STEPS.append({"step": name, "ok": bool(ok), "detail": detail})
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""), flush=True)
    return bool(ok)


def run(args: list[str]) -> tuple[int, str, dict[str, Any] | None, str]:
    """One command of the live tool, in this process. Returns (exit code, output, its evidence record, its file name)."""
    phase = args[args.index("--phase") + 1]
    ev_dir = Path(args[args.index("--evidence-dir") + 1]) if "--evidence-dir" in args else None
    before = set(ev_dir.glob(f"live-{phase}_*.json")) if ev_dir and ev_dir.exists() else set()
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = lr.main(args)
    new = sorted(set(ev_dir.glob(f"live-{phase}_*.json")) - before, key=lambda p: p.stat().st_mtime) if ev_dir and ev_dir.exists() else []
    ev = json.loads(new[-1].read_text()) if new else None
    return rc, buf.getvalue(), ev, (new[-1].name if new else "")


def backup(args: list[str]) -> tuple[int, str, dict[str, Any] | None, str]:
    """One command of the backup tool, in this process: (exit code, output, its evidence record, its file name)."""
    phase = lb.PHASE_DUMP if args[0] == "dump" else lb.PHASE_RESTORE
    ev_dir = Path(args[args.index("--evidence-dir") + 1]) if "--evidence-dir" in args else None
    before = set(ev_dir.glob(f"{phase}_*.json")) if ev_dir and ev_dir.exists() else set()
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = lb.main(args)
    new = sorted(set(ev_dir.glob(f"{phase}_*.json")) - before, key=lambda p: p.stat().st_mtime) if ev_dir and ev_dir.exists() else []
    ev = json.loads(new[-1].read_text()) if new else None
    return rc, buf.getvalue(), ev, (new[-1].name if new else "")


def first(conn: Any, query: str, args: Any = None) -> tuple[Any, ...]:
    """The one row a query must return."""
    row = conn.execute(query, args).fetchone()
    if row is None:
        raise RuntimeError("a query that must return a row returned none")
    return tuple(row)


@contextlib.contextmanager
def lock_taken_as_push_starts(admin_dsn: str, statement: str) -> Any:
    """While active, another session takes a lock the moment a push that writes starts, after the checks right before
    the push have passed, as in a real race. It lets go once the push has returned."""
    real = lr.push

    def push_into_a_lock(dsn: str, workdir: Path, *, dry_run: bool, **kw: Any) -> tuple[int, str]:
        if dry_run:
            return real(dsn, workdir, dry_run=dry_run, **kw)
        with psycopg.connect(admin_dsn) as blocker:
            blocker.execute(statement)
            try:
                return real(dsn, workdir, dry_run=dry_run, **kw)
            finally:
                blocker.rollback()

    lr.push = push_into_a_lock
    try:
        yield
    finally:
        lr.push = real


@contextlib.contextmanager
def push_stopped_while_waiting(admin_dsn: str, statement: str, how: str) -> Any:
    """While active, another session takes a lock as the next push that writes starts, and the push is stopped while it
    waits for it: by the tool's own timeout (6 s here), by Ctrl-C (after 3 s), or because the tool's own connection drops
    once the push waits ("dropped": that connection is ended from another session). The lock is let go only after the
    run has returned, so that anything the push left on the server would commit then."""
    real_push, real_timeout, real_limit = lr.push, lr.CLI_TIMEOUT_S, lr.LOCK_WAIT_LIMIT_S
    blocker = psycopg.connect(admin_dsn)

    def push_into_a_lock(dsn: str, workdir: Path, *, dry_run: bool, **kw: Any) -> tuple[int, str]:
        if dry_run:
            return real_push(dsn, workdir, dry_run=dry_run, **kw)
        blocker.execute(statement)
        watch, started = kw.get("watch"), time.monotonic()
        if how == "ctrl-c":

            def ctrl_c_after_3_s() -> None:
                if watch is not None:
                    watch()
                if time.monotonic() - started > 3:
                    raise KeyboardInterrupt

            kw["watch"] = ctrl_c_after_3_s
        elif how == "dropped":

            def drop_the_tools_connection_once_the_push_waits() -> None:
                with psycopg.connect(admin_dsn, autocommit=True) as su:
                    waiting = su.execute("select count(*) from pg_stat_activity where usename = 'postgres' "
                                         "and wait_event_type = 'Lock'").fetchone()
                    if waiting and waiting[0]:
                        su.execute("select pg_terminate_backend(pid) from pg_stat_activity where application_name = %s",
                                   (lr.APP_NAME,))
                if watch is not None:
                    watch()

            kw["watch"] = drop_the_tools_connection_once_the_push_waits
        return real_push(dsn, workdir, dry_run=dry_run, **kw)

    lr.push, lr.LOCK_WAIT_LIMIT_S = push_into_a_lock, 600     # the watchdog must not cancel first
    if how == "timeout":
        lr.CLI_TIMEOUT_S = 6
    try:
        yield
    finally:
        lr.push, lr.CLI_TIMEOUT_S, lr.LOCK_WAIT_LIMIT_S = real_push, real_timeout, real_limit
        blocker.rollback()
        blocker.close()


@contextlib.contextmanager
def push_left_waiting(admin_dsn: str, statement: str) -> Any:
    """While active, the next push that writes is left waiting on the server with nobody able to end it: another session
    takes a lock as the push starts; once the push waits, the tool's own connection is ended from another session, and
    no new connection can be opened (as if the network had gone). Yields a function that counts the sessions of postgres
    that wait for a lock. On leaving, such a session is ended without committing, as if it had failed by itself, and
    only once it is gone is the lock let go."""
    real_push, real_fresh, real_limit = lr.push, lr.fresh_connection, lr.LOCK_WAIT_LIMIT_S
    blocker = psycopg.connect(admin_dsn)
    armed = [True]

    def waiting_pids() -> list[int]:
        with psycopg.connect(admin_dsn, autocommit=True) as su:
            return [int(r[0]) for r in su.execute("select pid from pg_stat_activity where usename = 'postgres' "
                                                  "and wait_event_type = 'Lock'").fetchall()]

    def push_into_a_lock(dsn: str, workdir: Path, *, dry_run: bool, **kw: Any) -> tuple[int, str]:
        if dry_run or not armed[0]:
            return real_push(dsn, workdir, dry_run=dry_run, **kw)
        armed[0] = False
        blocker.execute(statement)
        watch = kw.get("watch")

        def drop_the_tools_connection_once_the_push_waits() -> None:
            if waiting_pids():
                with psycopg.connect(admin_dsn, autocommit=True) as su:
                    su.execute("select pg_terminate_backend(pid) from pg_stat_activity where application_name = %s",
                               (lr.APP_NAME,))
            if watch is not None:
                watch()

        kw["watch"] = drop_the_tools_connection_once_the_push_waits
        return real_push(dsn, workdir, dry_run=dry_run, **kw)

    def no_way_back(target: Any, fp: str) -> Any:
        raise TargetRefused("no new connection can be opened (the rehearsal stands in for a network that is gone)")

    lr.push, lr.fresh_connection, lr.LOCK_WAIT_LIMIT_S = push_into_a_lock, no_way_back, 600   # no watchdog cancel first
    try:
        yield lambda: len(waiting_pids())
    finally:
        lr.push, lr.fresh_connection, lr.LOCK_WAIT_LIMIT_S = real_push, real_fresh, real_limit
        left = waiting_pids()
        with psycopg.connect(admin_dsn, autocommit=True) as su:
            for pid in left:
                su.execute("select pg_terminate_backend(%s)", (pid,))
            end = time.monotonic() + 10
            while time.monotonic() < end:
                row = su.execute("select count(*) from pg_stat_activity where pid = any(%s)", (left,)).fetchone()
                if not (row and row[0]):
                    break
                time.sleep(0.1)
        blocker.rollback()
        blocker.close()


@contextlib.contextmanager
def push_cut_off(when: str) -> Any:
    """While active, the next push that writes is cut off as if Ctrl-C had been pressed: "before" the CLI starts, or
    "after" it has committed and returned. Dry runs pass through unchanged."""
    real = lr.push

    def cut(dsn: str, workdir: Path, *, dry_run: bool, **kw: Any) -> tuple[int, str]:
        if dry_run:
            return real(dsn, workdir, dry_run=dry_run, **kw)
        if when == "before":
            raise KeyboardInterrupt
        real(dsn, workdir, dry_run=dry_run, **kw)
        raise KeyboardInterrupt

    lr.push = cut
    try:
        yield
    finally:
        lr.push = real


def failed(ev: dict[str, Any] | None) -> list[str]:
    return [r["check"] for r in (ev or {}).get("results", []) if not r["ok"]]


def counts(ev: dict[str, Any] | None) -> str:
    e = ev or {}
    return f"{e.get('passed')} passed, {e.get('failed')} failed" + (f": {'; '.join(failed(e))[:240]}" if failed(e) else "")


def variant(evd: Path, name: str, new_name: str, **changes: Any) -> str:
    """A copy of a record with some fields changed or (None) removed: what a run would have left in another outcome."""
    rec = json.loads((evd / name).read_text())
    for k, v in changes.items():
        if v is None:
            rec.pop(k, None)
        else:
            rec[k] = v
    (evd / new_name).write_text(json.dumps(rec))
    return new_name


def ensure(su: Any, kind: str, name: str) -> None:
    exists = su.execute("select 1 from pg_roles where rolname = %s" if kind == "role" else
                        "select 1 from pg_namespace where nspname = %s", (name,)).fetchone()
    if not exists:
        su.execute(sql.SQL("create role {} nologin" if kind == "role" else "create schema {}").format(sql.Identifier(name)))


def live_like(cl: gd.Cluster, password: str, profile: str, model: dict[str, Any] | None) -> list[str]:
    """Roles and memberships as on a Supabase project, pgcrypto outside public, a metadata column on storage.objects,
    and the default privileges: the older ones of `profile`, or exactly the entries of `model`. Returns notes."""
    notes: list[str] = []
    with psycopg.connect(cl.admin(), autocommit=True) as su:
        su.execute(sql.SQL("create role postgres login createrole createdb replication bypassrls password {}")
                   .format(sql.Literal(password)))
        su.execute("alter database postgres owner to postgres")
        su.execute('alter role postgres set search_path = "$user", public, extensions')
        su.execute("create role authenticator login noinherit")
        su.execute("create role supabase_auth_admin login noinherit createrole")
        su.execute("create role dashboard_user nologin createrole createdb replication")
        for s in ("graphql", "graphql_public", "realtime", "extensions"):
            su.execute(f"create schema {s}")
        su.execute("create extension pgcrypto with schema extensions")
        su.execute("grant usage on schema extensions to public")
    entries = [list(e) for e in (model or {}).get("default_acl", [])]
    with psycopg.connect(cl.owner(), autocommit=True) as pg:
        for role in ("anon nologin", "authenticated nologin", "service_role nologin bypassrls"):
            pg.execute(f"create role {role}")
        if model is not None:                                # postgres's own entries first, exactly as recorded
            for role, schema, objtype, text in entries:
                if role == lr.OWNER and schema == "public" and objtype in g3.PRIV_WORDS:
                    for stmt in g3.acl_statements(role, schema, objtype, text):
                        pg.execute(stmt)
        pg.execute(rehearsal.stub_sql("2026" if model is not None else "legacy",
                                      int(first(pg, "show server_version_num")[0])))
        if model is not None:       # the stub's own default line granted TRUNCATE, REFERENCES, TRIGGER and MAINTAIN: put the
            for objtype in ("r", "S", "f"):                  # recorded entries back, item for item
                words = g3.OBJ_WORDS[objtype]
                pg.execute(f"alter default privileges for role postgres in schema public revoke all on {words} from anon, authenticated, service_role")
            for role, schema, objtype, text in entries:
                if role == lr.OWNER and schema == "public" and objtype in g3.PRIV_WORDS:
                    for stmt in g3.acl_statements(role, schema, objtype, text):
                        if '"postgres"' not in stmt.split(" to ")[-1]:
                            pg.execute(stmt)
        elif profile in ("legacy-functions", "mixed"):
            pg.execute("alter default privileges in schema public grant all on functions to anon, authenticated, service_role")
    with psycopg.connect(cl.admin(), autocommit=True) as su:
        su.execute("alter table storage.objects add column metadata jsonb")
        for role, schema, objtype, text in entries:
            if role == lr.OWNER and schema == "public":
                continue
            if objtype not in g3.PRIV_WORDS:
                notes.append(f"default-privilege entry {role}/{schema}/{objtype} not reproduced (object type)")
                continue
            ensure(su, "role", role)
            if schema:
                ensure(su, "schema", schema)
            for grantee, _, _ in livecheck.acl_items(text):
                if grantee:
                    ensure(su, "role", grantee)
            try:
                for stmt in g3.acl_statements(role, schema, objtype, text):
                    su.execute(stmt if schema else stmt.replace(' in schema ""', ""))
            except (psycopg.Error, AssertionError) as e:
                notes.append(f"default-privilege entry {role}/{schema}/{objtype} not reproduced ({type(e).__name__})")
        su.execute("grant anon, authenticated, service_role to postgres with inherit true, set true")
        su.execute("grant anon, authenticated, service_role to authenticator")
    return notes


def after_baseline(owner_dsn: str, profile: str, model: dict[str, Any] | None) -> None:
    """What happened to the project after 001-006 were pushed. With a model: every object gets exactly the grants the
    inventory recorded (grants are history: the defaults of today did not make them). With `mixed`: the new default
    privileges Supabase gave existing projects on 30 Oct 2026; the objects keep the grants they were made with."""
    with psycopg.connect(owner_dsn, autocommit=True) as c:
        if model is not None:
            c.execute(privileges.acl_restore_sql(model["acl"], privileges.acl_snapshot(c, default_roles=(lr.OWNER,))))
        elif profile == "mixed":
            for statement in NEW_DEFAULTS_2026:
                c.execute(statement)


def seed(dsn: str) -> None:
    """Synthetic rows only: one Auth user who is the app owner, a profile version, a fact, a disabled job source, a job,
    an uploaded document and a pending one, each with a stored-object record. No real person, employer or posting."""
    with psycopg.connect(dsn, autocommit=False) as c:
        c.execute("insert into auth.users(id, email) values (%s, 'owner@example.test')", (OWNER_ID,))
        c.execute("insert into public.app_owner(owner_id) values (%s)", (OWNER_ID,))
        c.execute("set local role authenticated")
        c.execute("select set_config('request.jwt.claim.sub', %s, true)", (str(OWNER_ID),))
        c.execute("select set_config('request.jwt.claim.role', 'authenticated', true)")
        pid = first(c, "select public.create_profile_version('{\"tracks\":[\"Synthetic track\"]}'::jsonb)")[0]
        c.execute("insert into public.evidence_facts(owner_id, profile_id, category, claim, source_ref) values "
                  "(%s, %s, 'skill', 'Synthetic claim', 'cv:synthetic')", (OWNER_ID, pid))
        sid = first(c, "select public.upsert_job_source('greenhouse', 'examplecorp', false, '{}'::jsonb)")[0]
        for label, upload in (("uploaded", True), ("pending", False)):
            doc = first(c, "select * from public.register_candidate_document('original_cv', 'application/pdf', 2048, %s)",
                        (f"synthetic {label}",))
            c.execute("insert into storage.objects(bucket_id, name, owner, metadata) values ('candidate-originals', %s, %s, "
                      "'{\"size\": 2048, \"mimetype\": \"application/pdf\"}'::jsonb)", (doc[1], OWNER_ID))
            if upload:
                c.execute("select public.mark_candidate_document_uploaded(%s, %s)",
                          (doc[0], hashlib.sha256(SYNTHETIC_FILES["uploaded"]).hexdigest()))
        c.execute("reset role")
        c.execute("insert into public.jobs(owner_id, source_id, external_job_id, canonical_key, employer, title, original_url) "
                  "values (%s, %s, 'e1', 'fixture:acme:1', 'Acme Synthetic', 'Intern', 'https://job-boards.greenhouse.io/acme/jobs/1')",
                  (OWNER_ID, sid))
        c.commit()


def state(dsn: str) -> dict[str, Any]:
    """What 'nothing changed' means here, measured by the rehearsal itself and not by the live tool's own comparison."""
    with psycopg.connect(dsn) as c:
        return {"whole": dbcheck.snapshot_digest(livecheck.structure_of(sv.connect_snapshot(c))),
                "inventory": dbcheck.snapshot_digest(sv._as_lists(dbcheck.catalogue_snapshot(c))),
                "acl": sorted(map(tuple, privileges.acl_snapshot(c))),
                "default_acl": sorted(tuple(r[:3]) + (tuple(sorted(str(r[3]).strip("{}").split(","))),) for r in sv.live_default_acl(c)),
                "history": [tuple(r) for r in sv.history_with_digests(c)],
                "outside": dbcheck.snapshot_digest(sv._as_lists(privprobe.outside_snapshot(c))),
                "buckets": dbcheck.buckets(c),
                "rows": dbcheck.table_rows(c),
                "records": dbcheck.records_fingerprint(c),
                "users": first(c, "select count(*) from auth.users")[0],
                "objects": first(c, "select count(*) from storage.objects")[0]}


def same(a: dict[str, Any], b: dict[str, Any], *, but: tuple[str, ...] = ()) -> bool:
    return all(a[k] == b[k] for k in a if k not in but)


def differs(a: dict[str, Any], b: dict[str, Any]) -> str:
    return ", ".join(k for k in a if a[k] != b[k]) or "nothing"


def baseline(cl: gd.Cluster, url: str) -> tuple[int, str]:
    work = sv.staged_project()
    try:          # a throwaway cluster only this rehearsal uses: if setting it up is stopped, the cluster is stopped and removed
        return lr.push(url, work, dry_run=False, on_stop=lambda: None)
    finally:
        shutil.rmtree(work, ignore_errors=True)


def rehearse(pg_bin: Path, locale: str, profile: str, model_file: Path | None, out_file: Path | None, keep: Path | None) -> int:
    if not os.environ.get("INTERNPILOT_SUPABASE_CLI"):
        print("set INTERNPILOT_SUPABASE_CLI to the pinned supabase 2.122.0 binary")
        return 2
    model = json.loads(model_file.read_text(encoding="utf-8")) if model_file else None
    lr.LOCK_WAIT_LIMIT_S = 3                              # the rehearsal waits 3 s for a lock, the live project 30
    EVIDENCE["lock_wait_limit_s"] = lr.LOCK_WAIT_LIMIT_S
    base = Path(tempfile.mkdtemp(prefix="live-"))
    g0.make_pki(base)
    pw = secrets.token_urlsafe(18)
    cl = gd.Cluster(pg_bin, base, locale)
    evd = base / "evidence"
    second: gd.Cluster | None = None
    try:
        with psycopg.connect(cl.admin(), autocommit=True) as su:
            vtext = str(first(su, "select current_setting('server_version')")[0])
        EVIDENCE.update(server=vtext, locale=locale, cli=SUPABASE_CLI,
                        mode=f"model of a recorded inventory ({model_file.name})" if model_file else f"profile {profile}")
        print(f"## live rehearsal — PostgreSQL {vtext}, {locale}, {EVIDENCE['mode']}", flush=True)
        notes = live_like(cl, pw, profile, model)
        url, owner = cl.url(pw), cl.owner()
        code, out = baseline(cl, url)
        after_baseline(owner, profile, model)
        local = ["--local-dsn", url, "--evidence-dir", str(evd)]
        with psycopg.connect(owner) as c:
            who = first(c, "select current_user, (select rolsuper from pg_roles where rolname = current_user), "
                           "pg_get_userbyid((select datdba from pg_database where datname = current_database()))")
            pins = release.statement_digests()
            hist = sv.history_with_digests(c)
            step("setup: a non-superuser postgres owns the database; 001-006 pushed through the pinned CLI over verify-full, "
                 "with the pinned statement digests; no staging marker", code == 0 and tuple(who) == ("postgres", False, "postgres")
                 and [(v, d) for v, _, d in hist] == [(str(e.version), pins.get(str(e.version))) for e in release.prefix("006")]
                 and not lt.live_identity(c)["marker_schema"], f"push exit {code}; {len(hist)} migrations; {'; '.join(notes) or 'no notes'}")
        if model is not None:
            with psycopg.connect(owner) as c:
                got = lr.capture_state(c)
            parts = ("catalogue", "acl", "default_acl")
            diffs = livecheck.state_differences(model, got, parts)
            step("L4: this local model is the recorded picture, digest for digest: schema inventory, default privileges, and "
                 "the exact grants, which are copied in from the record", not diffs, "; ".join(diffs[:4]))
        seed(owner)
        s_base = state(owner)
        with psycopg.connect(owner) as c:
            step("the database holds synthetic data: rows, one Auth user, stored-object records; the grant picture is the "
                 "older one (the browser role can read and truncate)", s_base["users"] == 1 and s_base["objects"] == 2
                 and s_base["rows"]["jobs"] == 1 and (model is not None or privileges.grant_model(c) == "legacy"),
                 f"grant model {privileges.grant_model(c)}; {len(s_base['acl'])} grants; {len(privileges.exposures(privileges.matrix(c)))} exposures")

        # ---- A. connect, inventory and the refusals ----
        rc, out, ev, _ = run(["--phase", "connect", "--local-dsn", url])
        step("a rehearsal without its own --evidence-dir is refused before connecting (it can never mix with live records)",
             rc == 2 and "REFUSED" in out)
        rc, out, ev, _ = run(["--phase", "connect", *local])
        fp = str((ev or {}).get("server_fingerprint_sha256") or "")
        g = ["--expect-server-fingerprint", fp]
        step("connect: one READ ONLY transaction, nothing written, the server fingerprint recorded", rc == 0 and len(fp) == 64
             and (ev or {}).get("txid_assigned") is None and state(owner) == s_base, counts(ev))
        rc, out, ev, _ = run(["--phase", "inventory", *local])
        step("inventory without --expect-server-fingerprint is refused before connecting", rc == 2 and "REFUSED" in out)
        rc, out, ev, _ = run(["--phase", "inventory", *local, "--expect-server-fingerprint", "1" * 64])
        step("inventory with another server's fingerprint is refused: nothing else is read", rc == 2 and "REFUSED" in out
             and "fingerprint" in out)
        with psycopg.connect(cl.admin(), autocommit=True) as su:
            su.execute("create schema internpilot_env")
        rc, out, ev, _ = run(["--phase", "inventory", *local, *g])
        with psycopg.connect(cl.admin(), autocommit=True) as su:
            su.execute("drop schema internpilot_env")
        step("a database that carries the staging marker schema is refused: the live tool never runs on a staging project",
             rc == 2 and "staging marker" in out)
        with psycopg.connect(cl.admin(), autocommit=True) as su:
            su.execute("create table public.live_foreign (i int)")
        rc, out, ev, _ = run(["--phase", "inventory", *local, *g])
        with psycopg.connect(cl.admin(), autocommit=True) as su:
            su.execute("drop table public.live_foreign")
        step("inventory with an object of another owner in public fails and leaves no state that could be a reference",
             rc == 1 and not (ev or {}).get("reference_state") and any("belongs to postgres" in n for n in failed(ev)), counts(ev)[:200])
        rc, out, ev, inv = run(["--phase", "inventory", *local, *g])
        e = ev or {}
        step("inventory passes on the clean database: read-only session, the schema equals the recorded 001-006 one, every "
             "object belongs to postgres, the probes equal the catalogue, and its state is on file as a reference",
             rc == 0 and bool(e.get("reference_state")) and "this session is read-only" in out and state(owner) == s_base, counts(ev))
        step("the inventory records what the plan asks for: grant model, the plan of 009, the default privileges 009 leaves, "
             "storage facts and triggers, stored files against 008's limits, documents per status, sessions, data in digests, "
             "and for the backup which tables of auth and storage the role may read",
             all(k in e for k in ("grant_model", "plan_009", "default_acl_after_009", "storage", "stored_files", "documents",
                                  "sessions", "data", "capabilities_008", "sentinels", "backup_readiness"))
             and bool(e["backup_readiness"]["tables"]) and not e["backup_readiness"]["unreadable"]
             and not e["backup_readiness"]["row_security_stops_dump"]
             and e["documents"].get("stored_files_the_008_policy_would_cover") == 1
             and e["stored_files"]["buckets"]["candidate-originals"].get("over_limit") == 0,
             f"grant model {e.get('grant_model')}; plan {e.get('plan_009', {}).get('before')} -> {e.get('plan_009', {}).get('after')}")

        # ---- A2. the backup of that day and its restore test (plan 31, section 3) ----
        lb.THROWAWAY_SETTINGS.update(timezone="Pacific/Kiritimati")      # neither this machine's zone nor the server's
        bdir = base / "backup"
        dump = ["dump", "--local-dsn", url, "--evidence-dir", str(evd), "--pg-bin", str(pg_bin)]
        rc, out, ev, _ = backup([*dump, *g, "--out", str(evd)])
        step("a backup into a folder that is not empty is refused before connecting: it never overwrites anything",
             rc == 2 and "not empty" in out)
        tracked = app_checkout(base / "some-checkout")
        rc, out, ev, _ = backup([*dump, *g, "--out", str(tracked / "backup")])
        step("a backup into a git checkout, where git could pick it up, is refused before connecting",
             rc == 2 and "git" in out and not (tracked / "backup").exists())
        rc, out, ev, _ = backup([*dump, "--expect-server-fingerprint", "1" * 64, "--out", str(bdir)])
        step("a backup against another server's fingerprint is refused; no folder is made and nothing is dumped",
             rc == 2 and "fingerprint" in out and not bdir.exists())
        # a table of storage the role may not read, as a newer table of Supabase's own could be
        with psycopg.connect(cl.admin(), autocommit=True) as su:
            su.execute("create table storage.p45_vectors (i int)")
            su.execute("alter table storage.p45_vectors enable row level security")
        xdir = base / "backup-with-a-table-left-out"
        rc, out, ev, _ = backup([*dump, *g, "--out", str(xdir)])
        step("a table of storage the role may not read stops the dump before it starts, and is named; no folder is made",
             rc == 1 and "storage.p45_vectors" in out and any(n.startswith("the connecting role may read every table")
                                                             for n in failed(ev)) and not xdir.exists(), counts(ev)[:200])
        with psycopg.connect(cl.admin(), autocommit=True) as su:
            su.execute("grant select on storage.p45_vectors to postgres")
            su.execute("alter role postgres nobypassrls")
        rc, out, ev, _ = backup([*dump, *g, "--out", str(xdir)])
        step("a table where row-level security would stop pg_dump stops the dump before it starts, and is named",
             rc == 1 and failed(ev) == [("row-level security will not stop the dump: the connecting role bypasses it, or owns "
                                         "every table that has it on")] and "storage.p45_vectors" in out and not xdir.exists(),
             counts(ev)[:200])
        rc, out, ev, _ = backup([*dump, *g, "--exclude-table", "storage.p45_vectors", "--out", str(xdir)])
        x = ev or {}
        rc2, _, ev2, _ = backup(["restore-test", "--backup", str(xdir), "--pg-bin", str(pg_bin), "--evidence-dir", str(evd),
                                    "--no-files"])
        step("named with --exclude-table, that table is left out and both records say so; everything else is dumped, and the "
             "restore test passes", rc == 0 and x.get("left_out") == ["storage.p45_vectors"] and (xdir / lb.DUMP_FILE).is_file()
             and "NOT in this backup: storage.p45_vectors" in out and rc2 == 0
             and (ev2 or {}).get("left_out") == ["storage.p45_vectors"], f"{counts(ev)}; restore test {counts(ev2)}")
        refusals = [backup([*dump, *g, "--exclude-table", name, "--out", str(base / "never")])
                    for name in ("public.jobs", "supabase_migrations.schema_migrations", "auth.users", "storage.objects", "Storage.X")]
        step("the application's tables, the migration history, the Auth users and the stored-object records are never left out",
             all(r[0] == 2 for r in refusals) and not (base / "never").exists())
        with psycopg.connect(cl.admin(), autocommit=True) as su:
            su.execute("alter role postgres bypassrls")
            su.execute("drop table storage.p45_vectors")
        rc, out, ev, _ = backup([*dump, *g, "--out", str(bdir)])
        d = ev or {}
        rec_text = (bdir / lb.RECORD_FILE).read_text() if (bdir / lb.RECORD_FILE).is_file() else ""
        step("dump: one REPEATABLE READ, READ ONLY transaction that wrote nothing; pg_dump was given its snapshot; the dump "
             "lists table data for exactly the tables recorded, with every policy and default-privilege entry; folder 0700, "
             "files 0600; nothing changed in the database",
             rc == 0 and d.get("shared_snapshot") is True and (bdir / lb.DUMP_FILE).is_file()
             and stat.S_IMODE(bdir.stat().st_mode) == 0o700 and stat.S_IMODE((bdir / lb.DUMP_FILE).stat().st_mode) == 0o600
             and stat.S_IMODE((bdir / lb.RECORD_FILE).stat().st_mode) == 0o600 and state(owner) == s_base, counts(ev))
        private = (pw, "postgresql://", "owner@example.test", "Synthetic claim", str(OWNER_ID))
        step("neither the output nor the two records hold the password, a connection string, the owner's address, a claim "
             "or the owner's account id (the start of every storage key)",
             bool(rec_text) and not any(x in out + rec_text + json.dumps(d) for x in private))
        down = bdir / lb.FILES_DIR / "candidate-originals"
        down.mkdir(parents=True)
        (down / "CV download (1).pdf").write_bytes(SYNTHETIC_FILES["uploaded"])
        (down / "another name.pdf").write_bytes(SYNTHETIC_FILES["pending"])
        (bdir / lb.FILES_DIR / ".DS_Store").write_bytes(b"what Finder leaves behind")
        restore = ["restore-test", "--backup", str(bdir), "--pg-bin", str(pg_bin), "--evidence-dir", str(evd)]
        rc, out, ev, _ = backup(restore)
        r = ev or {}
        step("restore test: in a throwaway cluster without a network address and in another time zone, the restored dump "
             "equals the record of its snapshot: tables, every row count and record digest, the Auth user, the "
             "stored-object records, the history, the schema inventory, exact grants, default privileges, buckets, owners "
             "and policies; the cluster and its folder are removed",
             rc == 0 and (r.get("restore") or {}).get("errors") == 0 and (r.get("restore") or {}).get("expected_refusals") == 1
             and not list(Path(tempfile.gettempdir()).glob("ipb-*"))
             and state(owner) == s_base, counts(ev))
        f = r.get("files") or {}
        step("the copy of the stored files matches the restored dump: per bucket as many files as records, the uploaded "
             "document by SHA-256 and size, the sizes the records hold; the record keeps sizes and digests, never a name",
             f.get("checked") is True and f.get("failed") == 0 and f.get("documents_matched") == 1
             and (f.get("buckets") or {}).get("candidate-originals") == {"files": 2, "stored_object_records": 2}
             and not any(x in out + json.dumps(r) for x in (*private, "CV download", "another name")),
             f"{f.get('documents_matched')} of {f.get('documents_expected')} documents; {len(f.get('files') or [])} files hashed")
        held = base / "held.pdf"
        shutil.move(str(down / "another name.pdf"), held)
        rc, out, ev, _ = backup(restore)
        step("a copy with one file missing fails: fewer files than stored-object records", rc == 1
             and any("as many downloaded files" in n for n in failed(ev)), counts(ev)[:200])
        shutil.move(str(held), down / "another name.pdf")
        (down / "CV download (1).pdf").write_bytes(SYNTHETIC_FILES["uploaded"][:-1] + b"X")
        rc, out, ev, _ = backup(restore)
        step("a downloaded file with other content fails, at the same size and count: the document's SHA-256 has no file",
             rc == 1 and any("exactly those" in n for n in failed(ev)) and not any("as many downloaded files" in n for n in failed(ev)),
             counts(ev)[:200])
        (down / "CV download (1).pdf").write_bytes(SYNTHETIC_FILES["uploaded"])
        dump_bytes = (bdir / lb.DUMP_FILE).read_bytes()
        (bdir / lb.DUMP_FILE).write_bytes(dump_bytes + b"\0")
        rc, out, ev, _ = backup(restore)
        step("a dump that changed after it was recorded is not restored at all", rc == 1 and "throwaway" not in out
             and any("same size, same SHA-256" in n for n in failed(ev)), counts(ev)[:160])
        (bdir / lb.DUMP_FILE).write_bytes(dump_bytes)
        rc, out, ev, nofiles = backup([*restore, "--no-files"])
        step("--no-files: the restore test passes, and its record says the stored files were not checked", rc == 0
             and ((ev or {}).get("files") or {}).get("checked") is False, counts(ev))
        rc, out, ev, back1 = backup(restore)
        bk = ["--backup-record", back1]
        step("the restore test passes again on the restored folder: this record is that day's backup for the gates below",
             rc == 0 and bool(back1), counts(ev))

        # ---- B. migration 009 ----
        name9 = release.entry("009").filename
        app = app_checkout(base / "app")
        app9 = ["--app-checkout", str(app)]
        rc, out, ev, _ = run(["--phase", "migrate-009", *local, *g])
        step("migrate-009 without --reference is refused before connecting", rc == 2 and "--reference" in out)
        rc, out, ev, _ = run(["--phase", "migrate-009", *local, *g, "--reference", inv])
        step("migrate-009 without the checkout of the web app in use is refused before connecting", rc == 2
             and "--app-checkout" in out and state(owner) == s_base)
        outside = app_checkout(base / "app-outside")
        app_commit(outside, "apps/web/src/lib/db/all.ts", APP_OUTSIDE_009, "reads a relation 009 closes")
        rc, out, ev, _ = run(["--phase", "migrate-009", *local, *g, "--app-checkout", str(outside), "--reference", inv])
        step("migrate-009 is refused when the app in use reads a relation the 009 matrix closes; nothing was pushed or changed",
             rc == 1 and "REFUSED" in out and any(n.startswith("app in use: every relation the app reads is readable") for n in failed(ev))
             and state(owner) == s_base, counts(ev)[:200])
        dirty = app_checkout(base / "app-dirty")
        (dirty / "apps/web/src/lib/db/jobs.ts").write_text(APP_FILES["apps/web/src/lib/db/jobs.ts"] + "// edited, not committed\n")
        rc, out, ev, _ = run(["--phase", "migrate-009", *local, *g, "--app-checkout", str(dirty), "--reference", inv])
        step("migrate-009 is refused when the app in use is not exactly what git holds (a changed file under apps/web)",
             rc == 1 and "REFUSED" in out and any("no changed or untracked file under apps/web" in n for n in failed(ev))
             and state(owner) == s_base, counts(ev)[:200])
        rc, out, ev, _ = run(["--phase", "migrate-009", *local, *g, *app9, "--reference", "live-connect_none.json"])
        step("migrate-009 with a reference that is not a passing record is refused; nothing changed", rc == 1 and "REFUSED" in out
             and state(owner) == s_base, counts(ev)[:160])
        with psycopg.connect(cl.admin(), autocommit=True) as su:
            su.execute("create table public.live_drift (i int)")
            su.execute("alter table public.live_drift owner to postgres")
        rc, out, ev, _ = run(["--phase", "migrate-009", *local, *g, *app9, "--reference", inv])
        with psycopg.connect(cl.admin(), autocommit=True) as su:
            su.execute("drop table public.live_drift")
        step("migrate-009 after a change since the reference (one extra table) is refused",
             rc == 1 and "REFUSED" in out and any("nothing changed in structure since the reference" in n for n in failed(ev)), counts(ev)[:200])
        with psycopg.connect(owner, application_name=livecheck.WORKER_APP):
            rc, out, ev, _ = run(["--phase", "migrate-009", *local, *g, *app9, "--reference", inv])
        step("migrate-009 while a worker session is open is refused (a quiet moment is a condition)",
             rc == 1 and any("no worker database session" in n for n in failed(ev)), counts(ev)[:160])
        rc, out, ev, dry9 = run(["--phase", "migrate-009", *local, *g, *app9, "--reference", inv])
        e = ev or {}
        sha = str(e.get("rollback_009_sha256") or "")
        step(f"migrate-009 dry run: every check passes, the CLI lists exactly {name9}, and the rollback generated from this "
             "database's own grants is on file with its SHA-256", rc == 0 and "read-only dry run only" in out and len(sha) == 64
             and (evd / str(e.get("rollback_009_file"))).is_file(), counts(ev))
        step("the dry run's session was read-only and nothing changed: history, inventory, grants, defaults, everything "
             "outside public, rows, users and stored objects", state(owner) == s_base, differs(state(owner), s_base))
        used = e.get("app_in_use") or {}
        step("the dry run read the web app in use from git and found every statement inside the 009 matrix; its report is on file",
             used.get("failed") == 0 and used.get("relations_read") == 2 and used.get("functions_called") == 1
             and used.get("writes") == ["update evidence_facts (claim)"] and (evd / str(used.get("file"))).is_file(),
             f"{used.get('passed')} passed; commit {str(used.get('commit'))[:12]}")
        x9 = ["--phase", "migrate-009", *local, *g, *app9, "--reference", inv, *bk, "--execute-009"]
        rc, out, ev, _ = run(x9)
        step("migrate-009 --execute-009 without --rollback-sha256 is refused before connecting", rc == 2 and "--rollback-sha256" in out)
        rc, out, ev, _ = run([*[x for x in x9 if x not in bk], "--rollback-sha256", sha, "--rehearsal-phrase", lt.INSTRUCTIONS["009"]])
        step("no execution without the record of that day's backup: refused before connecting, even with the phrase",
             rc == 2 and "--backup-record" in out and state(owner) == s_base)
        old = variant(evd, back1, "live-backup-restore_another-day.json",
                      dump={**json.loads((evd / back1).read_text())["dump"], "finished_at": "2026-01-01T09:00:00+08:00"})
        rc, out, ev, _ = run([*[x for x in x9 if x not in bk], "--backup-record", old, "--rollback-sha256", sha,
                              "--rehearsal-phrase", lt.INSTRUCTIONS["009"]])
        step("a backup of another day does not count: 009 is not pushed", rc == 1 and "REFUSED" in out
             and any(n == "that backup was taken today" for n in failed(ev)) and state(owner) == s_base, counts(ev)[:160])
        rc, out, ev, _ = run([*x9, "--rollback-sha256", sha])
        step("without the owner's phrase nothing is written: this run's checks pass, then it stops where the phrase is asked; "
             "nothing was pushed", rc == 1 and "REFUSED: without the owner's instruction nothing is written" in out
             and failed(ev) == [f"the owner's instruction was typed exactly: {lt.INSTRUCTIONS['009']}"]
             and not (ev or {}).get("push_started") and state(owner) == s_base, counts(ev)[:200])
        rc, out, ev, _ = run([*x9, "--rollback-sha256", sha, "--rehearsal-phrase", "EXECUTE 009"])
        step("a phrase that is not exactly the instruction is refused where it is asked, after this run's own checks have all "
             "passed; nothing was pushed", rc == 1 and ((ev or {}).get("instruction") or {}).get("matched") is False
             and failed(ev) == [f"the owner's instruction was typed exactly: {lt.INSTRUCTIONS['009']}"]
             and not (ev or {}).get("push_started") and state(owner) == s_base, counts(ev)[:200])
        ok9 = ["--rehearsal-phrase", lt.INSTRUCTIONS["009"]]
        rc, out, ev, _ = run([*x9, "--rollback-sha256", "0" * 64, *ok9])
        step("a rollback digest that is not the one generated from the grants as they are is refused; nothing changed",
             rc == 1 and any("--rollback-sha256" in n for n in failed(ev)) and state(owner) == s_base, counts(ev)[:160])
        grant_in_progress = "grant select on public.jobs to dashboard_user"     # an open change of jobs' grants: 009 would wait
        with psycopg.connect(cl.admin()) as blocker:
            blocker.execute(grant_in_progress)
            rc, out, ev, _ = run([*x9, "--rollback-sha256", sha, *ok9])
            blocker.rollback()
        step("a writing transaction another role left open refuses the push right before it, although it holds no lock on a "
             "table and pg_stat_activity hides its details: nothing was pushed", rc == 1 and "REFUSED: a check repeated immediately before the push failed" in out
             and any(n.startswith("no other session has had a writing transaction open") for n in failed(ev))
             and not (ev or {}).get("push_started") and state(owner) == s_base, counts(ev)[:200])
        with lock_taken_as_push_starts(cl.admin(), grant_in_progress):
            rc, out, ev, _ = run([*x9, "--rollback-sha256", sha, *ok9])
        e = ev or {}
        step(f"a lock taken just as the push starts: the tool's watchdog cancels 009 after {lr.LOCK_WAIT_LIMIT_S} s of waiting, "
             "confirms that history, structure and data are as before, and stops", rc == 1 and "STOP: preserve this evidence" in out
             and (e.get("lock_wait_cancelled") or {}).get("cancelled") is True and e.get("outcome") == "not committed"
             and state(owner) == s_base, counts(ev)[:200])
        with push_stopped_while_waiting(cl.admin(), grant_in_progress, "timeout"):
            rc, out, ev, _ = run([*x9, "--rollback-sha256", sha, *ok9])
        time.sleep(3)                                     # the lock has been let go: whatever was left would commit now
        e = ev or {}
        step("a push stopped by the tool's timeout while it waits for a lock: its server session is ended before anything is "
             "judged, the outcome is recorded as not committed, and once the lock is let go 009 still does not land",
             rc == 1 and e.get("outcome") == "not committed" and bool(e.get("push_sessions_ended")) and state(owner) == s_base,
             counts(ev)[:200])
        with push_stopped_while_waiting(cl.admin(), grant_in_progress, "ctrl-c"):
            rc, out, ev, stopped9 = run([*x9, "--rollback-sha256", sha, *ok9])
        time.sleep(3)
        e = ev or {}
        step("a push stopped by Ctrl-C while it waits for a lock: its server session is ended, the tool says STOP and exits "
             "with 3, and once the lock is let go 009 still does not land", rc == 3 and bool(e.get("push_sessions_ended"))
             and e.get("outcome") == "unknown" and state(owner) == s_base, counts(ev)[:200])
        with push_stopped_while_waiting(cl.admin(), grant_in_progress, "dropped"):
            rc, out, ev, dropped9 = run([*x9, "--rollback-sha256", sha, *ok9])
        time.sleep(3)
        e = ev or {}
        step("the tool's own connection drops while the push waits for a lock: a new connection, proven to reach the same "
             "server, ends the push's server session; the tool says STOP and exits with 3, and once the lock is let go 009 "
             "still does not land", rc == 3 and bool(e.get("push_sessions_ended"))
             and e.get("push_sessions_ended_over_a_new_connection") is True and e.get("outcome") == "unknown"
             and state(owner) == s_base, counts(ev)[:200])
        with psycopg.connect(owner) as other:             # another session of the same role, in an open transaction
            other.execute("select 1 from public.jobs limit 1")
            rc, out, ev, _ = run(["--phase", "validate-009", *local, *g, "--reference", stopped9])
            other.rollback()
        step("validate-009 does not settle the outcome while another session of the role is busy: such a session could still "
             "commit", rc == 1 and (ev or {}).get("outcome") == "unknown" and "Run validate-009 again" in out, counts(ev)[:200])
        rc, out, ev, _ = run(["--phase", "validate-009", *local, *g, "--reference", stopped9])
        step("once that session has ended, validate-009 settles it: NOT committed", rc == 0
             and str((ev or {}).get("outcome")).startswith("not committed") and state(owner) == s_base, counts(ev))
        rc, out, ev, _ = run(["--phase", "validate-009", *local, *g, "--reference", dropped9])
        step("validate-009 named with the record of the run whose own connection dropped settles that one too: NOT "
             "committed", rc == 0 and str((ev or {}).get("outcome")).startswith("not committed") and state(owner) == s_base,
             counts(ev))
        good_app = (app / "apps/web/src/lib/db/jobs.ts").read_text()
        app_commit(app, "apps/web/src/lib/db/jobs.ts", good_app + APP_OUTSIDE_009, "after the dry run: a statement 009 closes")
        rc, out, ev, _ = run([*x9, "--rollback-sha256", sha, *ok9])
        step("an app that changed after the dry run stops the execution itself: with the phrase and the right rollback digest, "
             "009 is still not pushed", rc == 1 and "REFUSED" in out and not (ev or {}).get("executed")
             and any(n.startswith("app in use: every relation the app reads is readable") for n in failed(ev))
             and state(owner) == s_base, counts(ev)[:200])
        app_commit(app, "apps/web/src/lib/db/jobs.ts", good_app, "back to the app that was checked")
        with push_cut_off("before"):
            rc, out, ev, cut9 = run([*x9, "--rollback-sha256", sha, *ok9])
        e = ev or {}
        step("an execution cut off the moment its push starts (Ctrl-C) still writes its record and an intent record, says STOP "
             "and exits with 3: the outcome is unknown, and nothing is retried", rc == 3
             and "STOP: the push may or may not have been committed" in out and e.get("outcome") == "unknown"
             and (evd / str(e.get("intent_record"))).is_file() and state(owner) == s_base, counts(ev)[:200])
        rc, out, ev, _ = run(["--phase", "validate-009", *local, *g, "--reference", cut9])
        step("validate-009 named with that record finds out: NOT committed; the history lacks 009 and the structure is exactly "
             "the state before the push", rc == 0 and str((ev or {}).get("outcome")).startswith("not committed")
             and state(owner) == s_base, counts(ev))
        rc, out, ev, exe9 = run([*x9, "--rollback-sha256", sha, *ok9])
        s_009 = state(owner)
        step("migrate-009 --execute-009: pushed in one transaction; every post-check passes (history and digest, the 009 "
             "matrix, default privileges, whole database, outside public, owners, data, authorization as each role); the "
             "tool's own session stayed read-only, the CLI wrote in its own", rc == 0 and "post-checks (after commit)" in out
             and bool((ev or {}).get("reference_state")) and any(r["ok"] and r["check"].startswith("this session is read-only")
                                                                 and "the push runs in the CLI's own session" in r["check"]
                                                                 for r in (ev or {}).get("results", [])), counts(ev))
        with psycopg.connect(owner) as c:
            after9 = json.loads(sv.ACL_AFTER_009.read_text())
            step("independently: the grants are exactly the rehearsed result of 009, only the reviewed exposure remains, the "
                 "defaults of postgres in public name no API role, and no row, user or stored object changed",
                 sorted(map(tuple, privileges.acl_snapshot(c))) == sorted(map(tuple, after9))
                 and privileges.exposures(privileges.matrix(c)) == list(privileges.ACCEPTED_EXPOSURES_009)
                 and privileges.grant_model(c) == "009" and not boot_defaults(c)
                 and same(s_009, s_base, but=("whole", "inventory", "acl", "default_acl", "history")),
                 f"{len(s_009['acl'])} grants; changed: {differs(s_009, s_base)}")
        rc, out, ev, _ = run([*x9, "--rollback-sha256", sha, *ok9])
        step("running migrate-009 again is refused; nothing changed", rc == 1 and "REFUSED" in out and state(owner) == s_009)
        rc, out, ev, val9 = run(["--phase", "validate-009", *local, *g, "--reference", exe9])
        step("validate-009 (read-only) repeats the post-checks from the records of the execution", rc == 0 and state(owner) == s_009, counts(ev))
        rc, out, ev, _ = run(["--phase", "preflight-007", *local, *g, "--reference", val9])
        step("a passing validation of 009 is a reference too: the next gate can start from it", rc == 0, counts(ev))
        bad9 = variant(evd, exe9, "live-migrate-009_failedcopy.json", failed=1, reference_state=None)
        rc, out, ev, _ = run(["--phase", "preflight-007", *local, *g, "--reference", bad9])
        step("an execution whose post-checks did not all pass is never the start of the next gate", rc == 1 and "REFUSED" in out
             and any("reference record is on file" in n for n in failed(ev)), counts(ev)[:160])
        rc, out, ev, _ = run(["--phase", "validate-009", *local, *g, "--reference", dry9])
        step("validate-009 against a dry run's record is refused: only an execution can be validated",
             rc == 1 and any("record of the execution" in n for n in failed(ev)), counts(ev)[:160])

        # ---- C. migrations 007 and 008 ----
        records: dict[str, str] = {"009": exe9}
        states: dict[str, dict[str, Any]] = {"009": s_009}
        blockers = {"007": "lock table public.jobs in row exclusive mode", "008": "lock table storage.objects in access share mode"}
        backups = {"009": back1, "007": back1}
        for gate, prior in (("007", "009"), ("008", "007")):
            name = release.entry(gate).filename
            ref = ["--reference", records[prior]]
            phrase = ["--rehearsal-phrase", lt.INSTRUCTIONS[gate]]
            if gate == "008":
                rc, out, ev, _ = run(["--phase", "preflight-008", *local, *g, *ref, *bk])
                step("the backup taken before 007 no longer counts for 008: 007 added its reference rows, so it does not hold "
                     "exactly the data there is now", rc == 1 and any(n.startswith("that backup holds exactly the data there is now")
                                                                      for n in failed(ev)), counts(ev)[:200])
                bdir2 = base / "backup-before-008"
                rc, out, ev, _ = backup([*dump, *g, "--out", str(bdir2)])
                shutil.copytree(bdir / lb.FILES_DIR, bdir2 / lb.FILES_DIR)
                restore2 = ["restore-test", "--backup", str(bdir2), "--pg-bin", str(pg_bin), "--evidence-dir", str(evd)]
                rc2, _, _, nofiles = backup([*restore2, "--no-files"])
                rc3, _, ev3, back2 = backup(restore2)
                bk = ["--backup-record", back2]
                backups["008"] = back2
                step("a second backup after 007: the dump, its restore test with the copy of the stored files, and one without",
                     rc == 0 and rc2 == 0 and rc3 == 0 and ((ev3 or {}).get("files") or {}).get("failed") == 0, counts(ev3))
            rc, out, ev, _ = run(["--phase", f"migrate-{gate}", *local, *g, "--reference", inv])
            step(f"migrate-{gate} against the inventory (a state before {prior}) is refused", rc == 1 and "REFUSED" in out
                 and state(owner) == states[prior], counts(ev)[:160])
            rc, out, ev, _ = run(["--phase", f"preflight-{gate}", *local, *g, *ref, *bk])
            step(f"preflight-{gate}: the entry state without starting the CLI, and that day's backup; read-only, nothing changed",
                 rc == 0 and bool((ev or {}).get("backup")) and state(owner) == states[prior], counts(ev))
            rc, out, ev, _ = run(["--phase", f"migrate-{gate}", *local, *g, *ref])
            step(f"migrate-{gate} dry run: every check passes and the CLI lists exactly {name}; nothing changed", rc == 0
                 and "read-only dry run only" in out and state(owner) == states[prior], counts(ev))
            with psycopg.connect(cl.admin()) as blocker:
                blocker.execute(blockers[gate])
                rc, out, ev, _ = run(["--phase", f"migrate-{gate}", *local, *g, *ref, *bk, f"--execute-{gate}", *phrase])
                blocker.rollback()
            step(f"a lock another session holds on a table {gate} needs refuses the push right before it: nothing was pushed",
                 rc == 1 and any(n.startswith("no other session holds or awaits a lock") for n in failed(ev))
                 and not (ev or {}).get("push_started") and state(owner) == states[prior], counts(ev)[:200])
            with lock_taken_as_push_starts(cl.admin(), blockers[gate]):
                rc, out, ev, _ = run(["--phase", f"migrate-{gate}", *local, *g, *ref, *bk, f"--execute-{gate}", *phrase])
            e = ev or {}
            step(f"a lock taken just as the push of {gate} starts: the watchdog cancels it after {lr.LOCK_WAIT_LIMIT_S} s, nothing "
                 "was committed, and the tool stops", rc == 1 and "STOP: preserve this evidence" in out
                 and (e.get("lock_wait_cancelled") or {}).get("cancelled") is True and e.get("outcome") == "not committed"
                 and state(owner) == states[prior], counts(ev)[:200])
            if gate == "008":
                rc, out, ev, _ = run(["--phase", "migrate-008", *local, *g, *ref, "--backup-record", nofiles, "--execute-008", *phrase])
                step("008 is not pushed on a backup whose restore test did not check the stored files: 008 is the first "
                     "change that lets a stored file be removed", rc == 1 and "REFUSED" in out
                     and any("checked the owner's copy of the stored files" in n for n in failed(ev))
                     and state(owner) == states[prior], counts(ev)[:200])
                with psycopg.connect(cl.admin(), autocommit=True) as su:
                    su.execute("insert into storage.objects(bucket_id, name, owner) values ('candidate-originals', %s, %s)",
                               (f"{OWNER_ID}/stored-after-the-copy.pdf", OWNER_ID))
                rc, out, ev, _ = run(["--phase", "migrate-008", *local, *g, *ref, *bk, "--execute-008", *phrase])
                with psycopg.connect(cl.admin(), autocommit=True) as su:
                    su.execute("delete from storage.objects where name = %s", (f"{OWNER_ID}/stored-after-the-copy.pdf",))
                step("008 is not pushed when a file was stored after the backup: it no longer holds exactly the data there is "
                     "now, and the copy of the stored files is not current", rc == 1 and "REFUSED" in out
                     and any(n.startswith("that backup holds exactly the data there is now") for n in failed(ev))
                     and state(owner) == states[prior], counts(ev)[:200])
            execute = ["--phase", f"migrate-{gate}", *local, *g, *ref, *bk, f"--execute-{gate}", *phrase]
            if gate == "008":
                with push_cut_off("after"):
                    rc, out, ev, cut8x = run(execute)
                states[gate] = state(owner)
                step("an execution cut off right after its commit (Ctrl-C) writes its record with the outcome unknown and no state "
                     "after it, says STOP and exits with 3", rc == 3 and "STOP" in out and (ev or {}).get("outcome") == "unknown"
                     and not (ev or {}).get("after_state") and states[gate] != states[prior], counts(ev)[:200])
                rc, out, ev, _ = run(["--phase", "revert-008", *local, *g, "--reference", cut8x, "--revert-version",
                                      str(int(str(release.entry("008").version)) + 5000)])
                step("an undo cannot start from that record: validate-008 has to find out first", rc == 1
                     and any("state before and after it" in n for n in failed(ev)), counts(ev)[:200])
                rc, out, ev, records[gate] = run(["--phase", "validate-008", *local, *g, "--reference", cut8x])
                step("validate-008 finds out: committed; it repeats the post-checks and records the state, the reference for "
                     "what follows", rc == 0 and str((ev or {}).get("outcome")).startswith("committed")
                     and bool((ev or {}).get("reference_state")) and state(owner) == states[gate], counts(ev))
            else:
                rc, out, ev, records[gate] = run(execute)
                states[gate] = state(owner)
                intent = str((ev or {}).get("intent_record"))
                step(f"migrate-{gate} --execute-{gate}: pushed in one transaction; every post-check passes", rc == 0
                     and "post-checks (after commit)" in out and bool((ev or {}).get("reference_state")), counts(ev))
                rc, out, ev, _ = run(["--phase", f"validate-{gate}", *local, *g, "--reference", intent])
                step(f"validate-{gate} named with the intent record alone, as if the process had been killed before writing its "
                     "own record, finds out: committed; it repeats the post-checks and records the state", rc == 0
                     and str((ev or {}).get("outcome")).startswith("committed") and bool((ev or {}).get("after_state"))
                     and state(owner) == states[gate], counts(ev))
            rc, out, ev, _ = run(["--phase", f"validate-{gate}", *local, *g, "--reference", records[gate]])
            step(f"validate-{gate} (read-only) repeats the post-checks; nothing changed", rc == 0 and state(owner) == states[gate], counts(ev))
        s_007, s_008 = states["007"], states["008"]
        rest, seven = dbcheck.split_007_acl(s_007["acl"])
        step("independently, after 007: grants on what existed are exactly as after 009; 007 added exactly its 29 grants; the "
             "pipeline tables hold only the 51 reference rows; every older row, user and stored object is unchanged",
             sorted(map(tuple, rest)) == s_009["acl"] and seven == dbcheck.expected_007_grants()
             and s_007["rows"]["pipeline_transitions"] == dbcheck.transition_count() and s_007["records"] == s_009["records"]
             and s_007["default_acl"] == s_009["default_acl"] and s_007["outside"] == s_009["outside"]
             and (s_007["users"], s_007["objects"]) == (s_009["users"], s_009["objects"]))
        step("independently, after 008: the three buckets carry the reviewed limits; one grant more; rows, users and stored "
             "objects unchanged", s_008["buckets"] == dbcheck.BUCKETS_AFTER_008 and len(s_008["acl"]) == len(s_007["acl"]) + 1
             and same(s_008, s_007, but=("whole", "inventory", "acl", "history", "outside", "buckets")))
        rc, out, ev, _ = run(["--phase", "validate-009", *local, *g, "--reference", exe9])
        step("once 007 is applied, validate-009 says so: the state is no longer the one 009 left", rc == 1)
        with psycopg.connect(owner) as c:
            by_role: dict[str, list[str]] = {}
            for role in ROLES:
                observed = privprobe.probe(c, role)
                c.rollback()
                found = (privprobe.compare(observed, privprobe.target_008(role, c))
                         + privprobe.compare(observed, privprobe.declared(c, role)))
                c.rollback()
                if found or observed["lock_access_exclusive"] or any(observed["sequences"].values()):
                    by_role[role] = found[:3] or ["lock or sequence right"]
        step("after 008 every role can do exactly the 009 + 007 + 008 matrix, statement by statement, on a database with "
             "data; no lock, no sequence, no direct write", not by_role, str(by_role)[:240])

        # ---- D. the reverts, in reverse order ----
        v = int(str(release.entry("008").version))
        bad8 = variant(evd, records["008"], "live-migrate-008_failedcopy.json", failed=1, reference_state=None)
        rc, out, ev, _ = run(["--phase", "revert-008", *local, *g, "--reference", bad8, "--revert-version", str(v + 5000)])
        step("an undo stays possible when a post-check failed after the push: the record still says which state was there "
             "before and which one the push left", rc == 0 and "read-only dry run only" in out and state(owner) == s_008, counts(ev))
        cut8 = variant(evd, records["008"], "live-migrate-008_cutcopy.json", failed=1, reference_state=None, after_state=None)
        rc, out, ev, _ = run(["--phase", "revert-008", *local, *g, "--reference", cut8, "--revert-version", str(v + 5000)])
        step("an execution that ended before recording the state after it cannot be undone blindly: validate-008 comes first",
             rc == 1 and any("state before and after it" in n for n in failed(ev)), counts(ev)[:200])
        rc, out, ev, val8 = run(["--phase", "validate-008", *local, *g, "--reference", cut8])
        step("validate-008 on that record repeats the post-checks and records the state itself", rc == 0
             and bool((ev or {}).get("after_state")) and state(owner) == s_008, counts(ev))
        rc, out, ev, _ = run(["--phase", "revert-008", *local, *g, "--reference", val8, "--revert-version", str(v + 5000)])
        step("the undo can then start from the validation's record", rc == 0 and "read-only dry run only" in out
             and state(owner) == s_008, counts(ev))
        rc, out, ev, _ = run(["--phase", "revert-007", *local, *g, "--reference", records["007"], "--revert-version", str(v + 10000)])
        step("revert-007 while 008 is applied is refused: 008 is reverted first", rc == 1 and "REFUSED" in out
             and state(owner) == s_008, counts(ev)[:200])
        back = {"008": s_007, "007": s_009, "009": s_base}
        for i, gate in enumerate(("008", "007", "009")):
            ref = ["--reference", records[gate]]
            version = str(v + 10000 * (i + 1))
            extra = ["--rollback-sha256", sha] if gate == "009" else []
            before = state(owner)
            rc, out, ev, _ = run(["--phase", f"revert-{gate}", *local, *g, *ref, *extra])
            step(f"revert-{gate} without --revert-version is refused before connecting", rc == 2 and "REFUSED" in out)
            rc, out, ev, _ = run(["--phase", f"revert-{gate}", *local, *g, *ref, *extra, "--revert-version", "20261122000000"])
            step(f"revert-{gate} with a version earlier than an applied migration is refused", rc == 1 and state(owner) == before)
            rc, out, ev, _ = run(["--phase", f"revert-{gate}", *local, *g, *ref, *extra, "--revert-version", version])
            step(f"revert-{gate} dry run: read-only, exactly the revert file pending, nothing changed", rc == 0
                 and "read-only dry run only" in out and state(owner) == before, counts(ev))
            if gate == "008":
                rc, out, ev, _ = run(["--phase", "revert-008", *local, *g, *ref, "--revert-version", version,
                                      "--execute-revert-008", "--rehearsal-phrase", lt.REVERT_INSTRUCTIONS[gate]])
                step("a revert is a migration too: without the record of that day's backup it is refused before connecting",
                     rc == 2 and "--backup-record" in out and state(owner) == before)
            holds_now = ["--backup-record", backups["008" if gate in ("008", "007") else "009"]]   # after 007, then before it
            execute = ["--phase", f"revert-{gate}", *local, *g, *ref, *extra, *holds_now, "--revert-version", version,
                       f"--execute-revert-{gate}", "--rehearsal-phrase", lt.REVERT_INSTRUCTIONS[gate]]
            if gate == "008":
                with push_cut_off("after"):
                    rc, out, ev, _ = run(execute)
                step("a revert cut off right after its commit writes its record with the outcome unknown, says STOP and exits "
                     "with 3", rc == 3 and "STOP: the revert may or may not have been committed" in out, counts(ev)[:200])
                rc, out, ev, _ = run(["--phase", "revert-008", *local, *g, *ref, "--revert-version", version])
                now = state(owner)
                step("the same revert run again as a dry run finds out: committed; the structure is exactly the state before "
                     "008, and that state is recorded", rc == 0 and str((ev or {}).get("outcome")).startswith("committed")
                     and bool((ev or {}).get("reference_state")), counts(ev))
                rc, out, ev, _ = run(execute)
                step("pushing that revert again is refused: nothing is pushed twice", rc == 1 and "REFUSED" in out
                     and state(owner) == now, counts(ev)[:200])
            else:
                if gate == "009":
                    dry = ["--phase", "revert-009", *local, *g, *ref, *extra, "--revert-version", version]
                    with push_left_waiting(cl.admin(), grant_in_progress) as waiting:
                        rc, out, ev, _ = run(execute)
                        e = ev or {}
                        step("a revert whose own connection drops while it waits for a lock, with no way to open a new one: "
                             "its session cannot be ended and keeps waiting; the tool says STOP and exits with 3", rc == 3
                             and e.get("push_sessions_end_failed") == "TargetRefused" and e.get("outcome") == "unknown"
                             and waiting() == 1 and state(owner) == before, counts(ev)[:200])
                        rc, out, ev, _ = run(dry)
                        step("the same revert's dry run while that session still waits does not read 'pending' as not "
                             "committed: it says not settled yet", rc == 1 and "not settled yet" in out
                             and len(failed(ev)) == 1 and "what the history says about revert-009 is final" in failed(ev)[0]
                             and str((ev or {}).get("outcome")).startswith("not settled yet") and state(owner) == before,
                             counts(ev)[:200])
                    rc, out, ev, _ = run(dry)                 # that session ended without committing; the lock was let go
                    step("once that session has ended, the same dry run settles it: the revert is still pending, so it was "
                         "not committed", rc == 0 and "read-only dry run only" in out and state(owner) == before, counts(ev))
                rc, out, ev, _ = run(execute)
                now = state(owner)
                step(f"revert-{gate} --execute-revert-{gate}: the compensating script pushed as a new migration; every post-check "
                     "passes", rc == 0 and "post-checks (after commit)" in out, counts(ev))
            keep_out = ("history",)
            step(f"after the revert of {gate}: inventory, exact grants, default privileges, everything outside public, buckets, "
                 "rows, users and stored objects equal the state before it; the history keeps it and records its revert",
                 same(now, back[gate], but=keep_out) and len(now["history"]) == len(before["history"]) + 1,
                 f"differs in: {differs({k: x for k, x in now.items() if k not in keep_out}, {k: x for k, x in back[gate].items() if k not in keep_out})}")
        rc, out, ev, _ = run(["--phase", "migrate-009", *local, *g, *app9, "--reference", inv])
        step("after the reverts a gate does not simply start again: migrate-009 is refused (the history shows 009 and its "
             "revert), so the next step is the owner's decision", rc == 1 and "REFUSED" in out)

        # ---- E. the model check itself ----
        if model is None:
            inv_state = json.loads((evd / str(json.loads((evd / inv).read_text())["reference_state"]["file"])).read_text())
            base2 = Path(tempfile.mkdtemp(prefix="live-model-"))
            g0.make_pki(base2)
            second = gd.Cluster(pg_bin, base2, locale)
            pw2 = secrets.token_urlsafe(18)
            notes2 = live_like(second, pw2, profile, inv_state)
            code, out = baseline(second, second.url(pw2))
            after_baseline(second.owner(), profile, inv_state)
            with psycopg.connect(second.owner()) as c:
                got = lr.capture_state(c)
            diffs = livecheck.state_differences(inv_state, got, ("catalogue", "acl", "default_acl"))
            step("the L4 check works: a second cluster built only from the first one's recorded inventory is that picture, "
                 "digest for digest (its grants copied in from the record)", code == 0 and not diffs,
                 "; ".join(diffs[:3]) or f"{len(got['acl'])} grants; {'; '.join(notes2) or 'no notes'}")
    finally:
        if keep is not None and evd.exists():
            shutil.copytree(evd, keep, dirs_exist_ok=True)
        cl.stop()
        shutil.rmtree(base, ignore_errors=True)
        if second is not None:
            second.stop()
            shutil.rmtree(second.base, ignore_errors=True)
    failed_steps = [s["step"] for s in STEPS if not s["ok"]]
    summary = {"passed": len(STEPS) - len(failed_steps), "failed": len(failed_steps), "steps": STEPS, "evidence": EVIDENCE,
               "when": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    if out_file:
        out_file.write_text(json.dumps(summary, indent=1, default=str) + "\n", encoding="utf-8")
    print(f"## live rehearsal ({EVIDENCE.get('mode')}): {summary['passed']} passed, {summary['failed']} failed"
          + (f": {failed_steps}" if failed_steps else ""))
    return 0 if not failed_steps else 1


def boot_defaults(conn: Any) -> list[list[str]]:
    """The API roles' default privileges of postgres in public, as the database holds them now (empty after 009)."""
    from internpilot import bootstrap

    rows: list[list[str]] = bootstrap.default_grants(conn)
    return rows


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--pg-bin", required=True, help="PostgreSQL 17 bin directory (initdb, pg_ctl)")
    ap.add_argument("--locale", default="en_US.UTF-8")
    ap.add_argument("--profile", default="legacy", choices=PROFILES,
                    help="the grant picture to build: the older defaults (legacy, legacy-functions), or older grants with the "
                         "new defaults of 30 Oct 2026 (mixed)")
    ap.add_argument("--model", help="a recorded inventory state file: build its default privileges instead of a profile")
    ap.add_argument("--out", help="write the summary as JSON")
    ap.add_argument("--keep-evidence", help="copy the live tool's evidence folder of this throwaway database here")
    a = ap.parse_args(argv)
    keep = Path(a.keep_evidence) if a.keep_evidence else None
    if keep is not None and keep.exists() and any(keep.iterdir()):
        print("--keep-evidence needs an empty or new folder")
        return 2
    return rehearse(Path(a.pg_bin), a.locale, a.profile, Path(a.model) if a.model else None, Path(a.out) if a.out else None, keep)


if __name__ == "__main__":
    sys.exit(main())
