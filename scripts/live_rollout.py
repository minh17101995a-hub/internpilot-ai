#!/usr/bin/env python3
"""P4.5 live rollout (docs/v2/31): migrations 009, 007 and 008 on the LIVE project, one gate each, read-only first.

    python3 scripts/live_rollout.py --repo-root <checkout> --live-env <checkout>/private/internpilot2/live/live.env \\
        --expect-ref <live ref> --phase connect                       # the first contact: one READ ONLY transaction
    ... --phase inventory --expect-server-fingerprint <sha256>        # read-only: what the project really looks like
    ... --phase migrate-009 --expect-server-fingerprint <sha256> --reference <live-inventory_....json> \\
        --app-checkout <the checkout the web app in use runs from>    # read-only dry run: exactly 009 pending
    ... --phase migrate-009 ... --reference <...> --app-checkout <...> --rollback-sha256 <sha256> \\
        --backup-record <live-backup-restore_....json> --execute-009  # only on "EXECUTE 009 ON LIVE", typed at the prompt
    ... --phase validate-009 ... --reference <live-migrate-009_....json>          # the post-checks again, read-only
    ... --phase revert-009 ... --reference <live-migrate-009_....json> --revert-version <UTC> --rollback-sha256 <sha256>
                 [--backup-record <...> --execute-revert-009]                     # "EXECUTE REVERT 009 ON LIVE"
    ... the same four phases for 007 and for 008 (preflight-NNN is the dry run without starting the CLI)

Every phase except `connect` needs --expect-server-fingerprint; on the live project it must be the one the owner bound
into the approval (scripts/live_target.py bind-fingerprint). Every gate phase names its --reference: the evidence
file that holds the state it must find. Structure must equal that record exactly; data is recorded and must not move
during a push. Nothing is ever taken as the reference automatically.

No migration is executed without that day's backup: an execution names --backup-record, the record of the restore
test of a dump taken that day from this server (scripts/live_backup.py; plan 31, section 3). The backup must hold
exactly the data there is now: rows and a digest per table, Auth users, stored-object records. So after 007, which
adds its reference rows, 008 needs a new backup, even on the same day. For 008, the first change that lets a stored
file be removed, that record must also hold a passing check of the owner's copy of the stored files.

009 is the one migration that removes rights the web app in use has today. Its dry run and its push therefore read
that app's statements from git, at the commit the named checkout is at, and refuse unless every one of them is
inside the 009 matrix and the checkout has no change under apps/web (scripts/live_app_check.py; plan 31, section 8.1).

Every command on the live project asks for a terminal, the read-only ones included: started from a pipe or a script
that sets up none, it refuses before it reads the live configuration. This guards against mistakes; it is not a
barrier, since any process can open a pseudo-terminal. That every hosted step is the owner's own remains a rule for
whoever runs the tools, not something the code can enforce.

The tool's own session is always one the server keeps read-only; the CLI writes in its own session. A write needs
three things together: the execute flag, --expect-ref typed for this command, and the owner's phrase typed at this
tool's own prompt (it refuses a pipe). The phrase is asked once this run's own checks have passed, and those checks
are repeated immediately before the push.

An execution also needs that day's backup, holding exactly the data there is now (--backup-record). One migration file is pushed as one transaction by the pinned Supabase CLI, with the file's own
checks and the history row inside it. Never `db reset`, `migration repair`, `--include-all` or a force option. There
is no automatic retry, reset or rollback: an undo is a new migration, in reverse order (008, then 007, then 009).

A push never waits long for a lock, and nobody queues long behind it. Right before it, the push is refused while
another session has had a writing transaction open for more than a second, or holds a lock on a table in public or on
the two storage tables. Both are read from pg_locks, which shows every role's sessions; pg_stat_activity hides the
details of other roles' sessions from a role without pg_read_all_stats. During it, the tool's own session watches: a statement of the file being pushed that waits longer
than 30 seconds for a lock is cancelled (pg_cancel_backend), and the file's one transaction rolls back. A timeout or
Ctrl-C stops the CLI together with every process it started. The CLI sends a migration to the server in one go, so
its server session could finish it alone, after the CLI is gone, at a moment nobody chose (shown on 24 Nov with the
pinned CLI). So whenever the CLI is stopped, or ends badly, the push's server session is ended first
(pg_terminate_backend), over a new connection proven to reach the same server if the tool's own one is gone; and
"not committed" is concluded only when no other session of the connecting role is still running a statement or sits
in an open transaction. Otherwise the outcome stays unknown.

A record is written whatever happens. Immediately before a push the tool files an intent record (what is about to be
pushed, onto which state); the run's own record is written at its end even after Ctrl-C, a closed terminal, a timeout
or an error. When a push may or may not have committed, the outcome is "unknown": the tool says STOP and exits with
code 3, and nothing is ever pushed again blindly. validate-NNN, named with either record, reads the history and says
whether it was committed; for a revert, the same revert run again without its execute flag does that. Neither reads
"not in the history" as "not committed" while another session of the connecting role is busy: such a session could
still commit it. Both then say "not settled yet", and are run again once it has ended.

Safety (internpilot.live_target): the target comes only from --live-env (LIVE_* names, owner-approved, and ON the
production denylist: the inverse of the staging rule) or from --local-dsn (a rehearsal on this machine, confirmed on
the connection, with its own --evidence-dir). The staging tools keep refusing the live project. A database that
carries the staging marker is refused here. Output and evidence never contain passwords, keys or connection strings.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "agents" / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import live_app_check as appcheck  # the web app in use against the 009 matrix: git objects only, offline
import psycopg
import staging_validate as sv  # its read-only helpers and evidence writer; no staging target is resolved here

from internpilot import bootstrap as boot
from internpilot import dbcheck, livecheck, privileges, privprobe, release
from internpilot import live_target as lt
from internpilot.targets import (
    SUPABASE_CLI_VERSION,
    LocalTarget,
    TargetRefused,
    assert_local_connection,
    checked_repo_root,
    dsn_secrets,
    resolve_local,
    scrub,
    server_fingerprint,
    supabase_cli_env,
)

UTC = timezone.utc  # noqa: UP017 - owner tools also run on Python 3.10
GATES = ("009", "007", "008")
PRIOR = {"009": "006", "007": "009", "008": "007"}
LABEL = {"009": "proposal 009, least privilege", "007": "proposal 007, the 2.0 pipeline tables",
         "008": "proposal 008, upload verification"}
PROBE_BEFORE: dict[str, str | None] = {"009": None, "007": "009", "008": "007"}
GATE_PHASES = tuple(f"{p}-{g}" for g in GATES for p in ("preflight", "migrate", "validate", "revert"))
PHASES = ("connect", "inventory", *GATE_PHASES)
OWNER = "postgres"                      # the role that owns the application objects and runs the migrations
APP_NAME = "internpilot-live-rollout"
ROLLBACK_009_NAME = "009_rollback_live"
BACKUP_PHASE = "live-backup-restore"    # the record scripts/live_backup.py restore-test files
GRANT_PARTS = ("table_grants", "column_grants", "function_grants")
CLI_TIMEOUT_S = 900                     # the CLI and every process it started are stopped after this
SETTLE_S = 30                           # after a push that ended badly: how long to wait for the role's sessions to finish
LOCK_WAIT_LIMIT_S = 30                  # the owner's decision of 24 Nov 2026: a push waiting longer on a lock is cancelled
OPEN_TRANSACTION_S = 1                  # another session's writing transaction open longer than this refuses a push
Target = LocalTarget | lt.LiveTarget
say, check, report_all = sv.say, sv.check, sv.report_all


# ---- the pinned CLI, with telemetry off for these runs (docs/v2/31, section 11, item 10) ------------------------------
def stop_group(proc: subprocess.Popen[str]) -> None:
    """Stop the CLI and every process it started: npx runs the binary as a child, so a kill of npx alone could leave
    the binary running, and committing, unseen. TERM to the whole process group, then KILL."""
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(proc.pid, sig)
        except (ProcessLookupError, PermissionError):     # macOS says "not permitted" when only a zombie is left
            return
        end = time.monotonic() + 5
        while time.monotonic() < end:
            proc.poll()                                   # reap the leader, so that a dead process does not count as alive
            try:
                os.killpg(proc.pid, 0)
            except (ProcessLookupError, PermissionError):
                return
            time.sleep(0.1)


def run_cli(args: list[str], password: str | None = None, *, timeout: float | None = None,
            watch: Callable[[], None] | None = None, on_stop: Callable[[], object] | None = None) -> tuple[int, str]:
    """The pinned CLI in its own process group. `watch` runs about twice a second while it works. Exit 124: the CLI did
    not finish in time (CLI_TIMEOUT_S unless given). Whenever the CLI is stopped before it ends by itself (the timeout,
    Ctrl-C, an error), `on_stop` runs first: it ends what the CLI started on the server. Then the CLI is stopped
    together with every process it started. Nothing goes on running unseen."""
    timeout = CLI_TIMEOUT_S if timeout is None else timeout
    env = supabase_cli_env()                 # drops every SUPABASE_*, PG*, INTERNPILOT_* and DATABASE_URL variable
    env["DO_NOT_TRACK"] = "1"
    if password:
        env["PGPASSWORD"] = password         # the one variable added back: the password, never on the command line
    try:
        proc = subprocess.Popen(sv.cli_base() + args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                stdin=subprocess.DEVNULL, env=env, start_new_session=True)
    except FileNotFoundError as e:
        return 127, str(e)
    deadline = time.monotonic() + timeout
    try:
        while True:
            try:
                out, _ = proc.communicate(timeout=0.5)
                return proc.returncode, scrub(out or "", sv.SECRETS)
            except subprocess.TimeoutExpired:
                if time.monotonic() > deadline:
                    stop_everything(proc, on_stop)
                    out, _ = proc.communicate()
                    server = ("the step that ends its server session ran first, and its own lines say what it found; then "
                              if on_stop is not None else "")
                    left = ("" if on_stop is not None else "; no step to end its server session was given, so whatever it "
                            "sent there was left as it is")
                    return 124, scrub((out or "") + f"\n(the CLI did not finish within {timeout:.0f} s: {server}it and every "
                                      f"process it started were stopped{left})", sv.SECRETS)
                if watch is not None:
                    watch()
    except BaseException:
        stop_everything(proc, on_stop)
        proc.communicate()
        raise


def stop_everything(proc: subprocess.Popen[str], on_stop: Callable[[], object] | None) -> None:
    """First what the CLI started on the server, then the CLI and its processes. The processes are stopped whatever
    happens to the first step; a failure of that step is said, and the outcome then stays unknown."""
    try:
        if on_stop is not None:
            on_stop()
    except Exception as e:  # noqa: BLE001 - the processes must be stopped in any case
        say(f"  ending what the CLI started on the server failed ({type(e).__name__}): the outcome stays unknown")
    finally:
        stop_group(proc)


def push(dsn: str, workdir: Path, *, dry_run: bool, watch: Callable[[], None] | None = None,
         on_stop: Callable[[], object] | None = None) -> tuple[int, str]:
    """A push that writes never runs without `on_stop`, the step that ends its server session should the CLI be stopped:
    the CLI sends a migration in one go, so that session could otherwise finish it alone, later."""
    if not dry_run and on_stop is None:
        raise ValueError("a push that writes needs the step that ends its server session (on_stop)")
    url, password = sv.cli_db_url(dsn)
    args = ["db", "push", "--db-url", url, "--workdir", str(workdir), "--dry-run" if dry_run else "--yes"]
    forbidden = {"reset", "repair", "--include-all", "--include-roles", "--include-seed", "--force", "-f"}
    assert not forbidden & set(args)
    assert not password or all(password not in a for a in args), "the password must never be a process argument"
    return run_cli(args, password, timeout=CLI_TIMEOUT_S, watch=watch, on_stop=on_stop)


WAITING_SQL = """
    select a.pid, extract(epoch from now() - min(l.waitstart))::float8, a.query
      from pg_stat_activity a join pg_locks l on l.pid = a.pid and not l.granted
     where a.pid <> pg_backend_pid() and a.datname = current_database() and a.usename = current_user
       and a.backend_type = 'client backend' and a.state = 'active'
     group by a.pid, a.query"""


BUSY_SQL = """
    select pid, coalesce(state, '(unknown)'), query from pg_stat_activity
     where pid <> pg_backend_pid() and datname = current_database() and usename = current_user
       and backend_type = 'client backend' and (state is distinct from 'idle' or xact_start is not null)"""


def busy_sessions(conn: Any) -> list[list[Any]]:
    """[pid, state, the start of its statement] of every other session of the connecting role in this database that is
    running a statement or sits in an open transaction. A role always sees its own sessions in full. Inside a
    transaction PostgreSQL keeps showing the view as it was at its first read, so the cached view is dropped first."""
    conn.execute("select pg_stat_clear_snapshot()")
    return [[int(r[0]), str(r[1]), " ".join(str(r[2] or "").split())[:120]] for r in conn.execute(BUSY_SQL).fetchall()]


def settle(conn: Any, seconds: float = SETTLE_S) -> list[list[Any]]:
    """Wait until no other session of the connecting role is busy, at most `seconds`; returns those still busy."""
    end = time.monotonic() + seconds
    while True:
        busy = busy_sessions(conn)
        if not busy or time.monotonic() >= end:
            return busy
        time.sleep(0.5)


class PushSessions:
    """The push's own server sessions, followed by the tool's own session while the CLI works. A session counts as the
    push's when the statement it runs is a piece of the file being pushed: whatever name its client gives, and whatever
    pooler is in between.

    watch() runs about twice a second. It remembers every such session, and cancels a statement of the file that has
    waited longer than `limit` seconds for a lock: the file's one transaction rolls back, and nobody queues behind it.
    end() runs whenever the CLI is stopped or ends badly, before anything is judged. It ends every session of the push
    that is still there (pg_terminate_backend): the CLI sends a migration in one go, so such a session could otherwise
    finish it alone, later, at a moment nobody chose."""

    def __init__(self, conn: Any, pushed_file: Path, ev: sv.Evidence, limit: float,
                 reconnect: Callable[[], Any] | None = None) -> None:
        self.conn, self.ev, self.limit, self.reconnect = conn, ev, limit, reconnect
        self.text = " ".join(pushed_file.read_text(encoding="utf-8").split())
        self.seen: set[int] = set()

    def of_push(self, statement: str) -> bool:
        piece = " ".join(statement.split())[:120]
        return len(piece) >= 20 and piece in self.text

    def watch(self) -> None:
        for pid, _, query in busy_sessions(self.conn):
            if self.of_push(query):
                self.seen.add(pid)
        if self.ev.data.get("lock_wait_cancelled"):
            return
        for pid, waited, query in self.conn.execute(WAITING_SQL).fetchall():
            if self.of_push(str(query or "")) and waited is not None and float(waited) >= self.limit:
                cancelled = bool(self.conn.execute("select pg_cancel_backend(%s)", (pid,)).fetchone()[0])
                self.ev.data["lock_wait_cancelled"] = {"after_seconds": round(float(waited), 1), "limit_seconds": self.limit,
                                                       "cancelled": cancelled}
                say(f"  the push waited {float(waited):.0f} s for a lock (limit {self.limit:.0f} s): its statement was "
                    "cancelled, and the file's one transaction rolls back")
                return

    def _end_on(self, conn: Any) -> tuple[list[int], list[int]]:
        live = sorted({pid for pid, _, query in busy_sessions(conn) if pid in self.seen or self.of_push(query)})
        return live, [pid for pid in live if conn.execute("select pg_terminate_backend(%s)", (pid,)).fetchone()[0]]

    def end(self) -> list[int]:
        """End every session of the push that is still running a statement or sits in an open transaction. If the
        tool's own connection is gone (a dropped connection is one way a push ends badly), a new one, proven to reach
        the same server, does it. Without either, the outcome stays unknown."""
        try:
            live, ended = self._end_on(self.conn)
        except psycopg.Error:
            try:
                if self.reconnect is None:
                    raise TargetRefused("no way to open a new connection")
                fresh = self.reconnect()
                try:
                    live, ended = self._end_on(fresh)
                finally:
                    fresh.close()
                self.ev.data["push_sessions_ended_over_a_new_connection"] = True
                say("  the tool's own connection was gone: a new one, proven to reach the same server, was opened to end "
                    "the push's server session")
            except (psycopg.Error, TargetRefused) as e:
                self.ev.data["push_sessions_end_failed"] = type(e).__name__
                say("  the push's server session could not be ended: the outcome stays unknown until validate settles it")
                return []
        if live:
            self.ev.data.setdefault("push_sessions_ended", []).extend(ended)
            say(f"  the push's server session was ended before anything is judged ({len(ended)} of {len(live)}): nothing "
                "it was sent can commit later")
        return ended


def fresh_connection(target: Target, fp: str) -> Any:
    """A new connection to the same server, proven before it is used: the approved endpoint (or this machine), the
    application's own database, the expected fingerprint. Read-only. For ending a push's server session when the tool's
    own connection is gone."""
    conn = psycopg.connect(target.dsn, autocommit=True, application_name=APP_NAME, connect_timeout=15)
    try:
        lt.verify_live_connection(conn, expected_fingerprint=fp)
        if isinstance(target, lt.LiveTarget):
            lt.assert_live_connected_as(conn, target)
        else:
            assert_local_connection(conn)
        conn.execute("set session characteristics as transaction read only")
        return conn
    except BaseException:
        conn.close()
        raise


def judge_failed_push(conn: Any, sessions: PushSessions, kind: str, gate: str) -> bool:
    """After a push that ended badly: end what the push left on the server, then wait until no other session of the
    connecting role is busy. True only then; otherwise the outcome stays unknown."""
    sessions.end()
    busy = settle(conn)
    return check("no other session of this role is still running a statement or sits in an open transaction: the outcome "
                 "can be settled now", not busy, "; ".join(f"pid {p} {st}" for p, st, _ in busy[:3])
                 or f"(the run of {kind}-{gate} waited at most {SETTLE_S} s)")


def writing_transactions(conn: Any) -> set[tuple[int, str]]:
    """(pid, transaction id) of every other session's writing transaction: each holds the lock on its own transaction
    id. Read from pg_locks, which every role sees in full. A prepared transaction counts with pid 0."""
    return {(int(pid or 0), str(xid)) for pid, xid in conn.execute("""
        select pid, transactionid::text from pg_locks
         where locktype = 'transactionid' and mode = 'ExclusiveLock' and granted
           and pid is distinct from pg_backend_pid()""").fetchall()}


def push_preconditions(conn: Any) -> list[tuple[str, bool, str]]:
    """Right before a push: nothing it would have to wait for. A writing transaction that is still the same one a
    second later has lasted longer than that, whatever role runs it. Names of roles and tables only, never a query."""
    first = writing_transactions(conn)
    time.sleep(OPEN_TRANSACTION_S)
    lasting = sorted(first & writing_transactions(conn))
    who = {int(r[0]): f"{r[1] or '(role hidden)'} {r[2] or ''}".strip() for r in conn.execute(
        "select pid, usename, application_name from pg_stat_activity where pid = any(%s)", ([pid for pid, _ in lasting],)).fetchall()}
    locks = conn.execute("""
        select distinct n.nspname || '.' || c.relname, l.mode, l.granted
          from pg_locks l join pg_class c on c.oid = l.relation join pg_namespace n on n.oid = c.relnamespace
         where l.pid is distinct from pg_backend_pid() and l.locktype = 'relation'
           and l.database = (select oid from pg_database where datname = current_database())
           and (n.nspname = 'public' or (n.nspname = 'storage' and c.relname in ('objects', 'buckets'))) order by 1, 2""").fetchall()
    writers = "; ".join(who.get(pid, "a prepared transaction" if not pid else "(session hidden)") for pid, _ in lasting[:3])
    busy = busy_sessions(conn)
    return [((f"no other session has had a writing transaction open for more than {OPEN_TRANSACTION_S} s: nothing the push "
              "would wait for"), not lasting, writers),
            ("no other session holds or awaits a lock on a table in public or on storage.objects or storage.buckets", not locks,
             "; ".join(f"{r[0]} {r[1]}" + ("" if r[2] else " (waiting)") for r in locks[:3])),
            (("no other session of this role is running a statement or sits in an open transaction (nothing left by an "
              "earlier push)"), not busy, "; ".join(f"pid {p} {st}" for p, st, _ in busy[:3]))]


def cli_version_ok() -> bool:
    code, out = run_cli(["--version"])
    found = re.findall(r"\b\d+\.\d+\.\d+\b", out)
    return check(f"Supabase CLI is the pinned {SUPABASE_CLI_VERSION}", code == 0 and SUPABASE_CLI_VERSION in found,
                 f"exit {code} reported {found[:1]}")


def cli_url_checks(target: Target) -> list[tuple[str, bool, str]]:
    url, password = sv.cli_db_url(target.dsn)
    parts = urllib.parse.urlsplit(url)
    q = dict(urllib.parse.parse_qsl(parts.query))
    out = [("the CLI's connection string carries no password (it goes through PGPASSWORD only)",
            parts.password is None and (not password or password not in url), "")]
    if isinstance(target, lt.LiveTarget):
        out.append((("the CLI's connection string keeps sslmode=verify-full with the approved CA file and the approved "
                     "host, port, user and database"),
                    q.get("sslmode") == "verify-full"
                    and Path(q.get("sslrootcert", "")).resolve() == Path(str(target.ca_file)).resolve()
                    and parts.hostname == target.identity.host and str(parts.port) == str(target.identity.port)
                    and urllib.parse.unquote(parts.username or "") == target.identity.user
                    and urllib.parse.unquote(parts.path.lstrip("/")) == target.identity.dbname, f"sslmode={q.get('sslmode')}"))
    return out


# ---- target and identity ----------------------------------------------------------------------------------------------
def resolve_target(a: argparse.Namespace, root: Path) -> Target:
    if a.live_env and a.local_dsn:
        raise TargetRefused("give either --live-env or --local-dsn, not both (ambiguous target)")
    if a.live_env:
        t = lt.resolve_live(a.live_env, root, expect_ref=a.expect_ref)
        sv.SECRETS.extend(t.secrets())
        return t
    if a.expect_ref:
        raise TargetRefused("--expect-ref belongs to --live-env (the live project), not to a local rehearsal")
    if a.local_dsn:
        sv.SECRETS.extend(dsn_secrets(a.local_dsn))
        return resolve_local(a.local_dsn)
    raise TargetRefused("no target: pass --live-env <file> (the live project) or --local-dsn <dsn> (rehearsal)")


def identity_checks(conn: Any, target: Target, expected_fp: str | None) -> bool:
    """The open connection is the approved endpoint (or this machine), and the database proves it is the live one:
    no staging marker, exactly one app_owner row, the expected server fingerprint. A marker, a missing application or
    another cluster raises: nothing else is read from such a database."""
    info = lt.verify_live_connection(conn, expected_fingerprint=expected_fp)
    if isinstance(target, lt.LiveTarget):
        lt.assert_live_connected_as(conn, target)
        ok = check("connected to exactly the approved live endpoint (host, port, user, database) over TLS: no fallback",
                   True, target.label())
    else:
        assert_local_connection(conn)
        ok = check("the server confirms it is on this machine (local rehearsal)", True, target.label())
    ok &= check("no staging marker and exactly one app_owner row: the application's own database, not a disposable one",
                True, f"{info['history_rows']} migration(s) recorded")
    if expected_fp is not None:
        ok &= check("server fingerprint equals --expect-server-fingerprint", info["server_fingerprint"] == expected_fp,
                    f"{str(info['server_fingerprint'] or '?')[:16]}…")
    return ok


# ---- state: structure (must equal the reference) and data (recorded; must not move during a push) -------------------
def capture_state(conn: Any) -> dict[str, Any]:
    state = {
        "history": [list(r) for r in sv.history_with_digests(conn)],
        "whole": livecheck.structure_of(sv.connect_snapshot(conn)),
        "catalogue": dbcheck.catalogue_snapshot(conn),
        "acl": privileges.acl_snapshot(conn, default_roles=(OWNER,)),
        "default_acl": [list(r) for r in sv.live_default_acl(conn)],
        "outside": privprobe.outside_snapshot(conn, owner=OWNER),
        "buckets": dbcheck.buckets(conn),
        "owners": livecheck.object_owners(conn),
        "storage_triggers": livecheck.storage_triggers(conn),
        "roles": livecheck.role_facts(conn),
    }
    out: dict[str, Any] = json.loads(scrub(json.dumps(state, default=str), sv.SECRETS))   # exactly what a file will hold
    return out


def expected_history(through: str) -> list[list[str]]:
    return [[str(e.version), e.name] for e in release.prefix(through)]


def names(history: list[list[Any]]) -> list[list[str]]:
    return [[str(r[0]), str(r[1])] for r in history]


def history_text(history: list[list[Any]]) -> str:
    return ", ".join(sv._history_label(str(r[1])) for r in history)


def reference_record(ev: sv.Evidence, state: dict[str, Any], file_name: str, kind: str) -> dict[str, Any]:
    ev.save_json(file_name, state)
    return {"file": file_name, "kind": kind, "digests": livecheck.state_digests(state), "history": names(state["history"])}


def load_reference(ev_dir: Path, name: str | None, fp: str, *, phases: tuple[str, ...], key: str = "reference_state",
                   require_pass: bool = True) -> tuple[dict[str, Any] | None, dict[str, Any] | None, str]:
    """(evidence, state, why not). A reference is a record this tool wrote: it passed every check, belongs to this
    server, and its state file still has the digests the record holds. It is named on the command line, never guessed.
    `require_pass=False` is for an undo only: the record of an execution whose post-checks did not all pass still says
    exactly which state was there before the push and which one the push left."""
    if not name or Path(name).name != name:
        return None, None, "--reference must be the bare name of a record in the evidence folder"
    path = ev_dir / name
    try:
        rec = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None, None, f"{name} is not a readable record"
    if not isinstance(rec, dict) or rec.get("phase") not in phases:
        return None, None, f"{name} is not a record of {' or '.join(phases)}"
    if require_pass and (rec.get("failed") != 0 or not rec.get("passed") or rec.get("refused")):
        return None, None, f"{name} did not pass every check"
    if rec.get("server_fingerprint") != fp:
        return None, None, f"{name} belongs to another server"
    ref = rec.get(key)
    if not isinstance(ref, dict) or not ref.get("file"):
        return None, None, f"{name} holds no recorded state to compare with"
    try:
        state = json.loads((ev_dir / str(ref["file"])).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None, None, f"the state file {ref.get('file')} named by {name} is missing or unreadable"
    if livecheck.state_digests(state) != ref.get("digests"):
        return None, None, f"the state file {ref.get('file')} no longer has the digests {name} recorded"
    return rec, state, ""


def auth_settings(target: lt.LiveTarget) -> dict[str, Any]:
    """One GET of Auth's public settings with the publishable key, to this project's own API host. No redirect is
    followed, so the key can reach no other host. Nothing is written anywhere."""
    class _NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args: Any, **kwargs: Any) -> None:
            return None

    req = urllib.request.Request(f"https://{target.project_ref}.supabase.co/auth/v1/settings", method="GET",
                                 headers={"apikey": target.publishable_key or ""})
    try:
        with urllib.request.build_opener(_NoRedirect).open(req, timeout=20) as r:
            body = json.loads(r.read() or b"null")
            return {"status": r.status, "disable_signup": body.get("disable_signup") if isinstance(body, dict) else None}
    except urllib.error.HTTPError as e:
        return {"status": e.code, "disable_signup": None}
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as e:
        return {"status": 0, "disable_signup": None, "error": type(e).__name__}


# ---- connect: the first contact, one READ ONLY transaction ------------------------------------------------------------
def phase_connect(conn: Any, target: Target, ev: sv.Evidence, root: Path) -> None:
    live = isinstance(target, lt.LiveTarget)
    say(f"## connect (read-only) — {target.label()}")
    ro = conn.execute("select current_setting('transaction_read_only')").fetchone()[0]
    check("the whole check runs inside one READ ONLY transaction (rolled back at the end)", ro == "on",
          f"transaction_read_only={ro}")
    bound = lt.approved_fingerprint(root) if live else None
    identity_checks(conn, target, bound)
    before = sv.connect_snapshot(conn)
    row = conn.execute("select current_user, session_user, current_database(), current_setting('server_version_num')::int, "
                       "current_setting('server_version'), pg_is_in_recovery()").fetchone()
    cur_user, sess_user, dbname, vnum, vtext, in_recovery = row
    check("PostgreSQL 17 or later (the live project ran 17.11 on 31 Oct 2026)" if live else "PostgreSQL 16 or later",
          vnum >= (170000 if live else 160000), str(vtext))
    if live:
        want_user = (target.identity.user or "").split(".", 1)[0]
        check("the server's login role is the configured user (pooler suffix removed)",
              cur_user == want_user and sess_user == want_user, f"current_user={cur_user}")
        schemas = {r[0] for r in conn.execute("select nspname from pg_namespace").fetchall()}
        check("Supabase-managed schemas present (auth, storage, extensions): a Supabase project database",
              {"auth", "storage", "extensions"} <= schemas, "")
    check(f"the connecting role is {OWNER}, the role the migrations run as", cur_user == OWNER, f"current_user={cur_user}")
    if target.identity.dbname:
        check("the server's database is the configured database", dbname == target.identity.dbname, str(dbname))
    check("a primary server, not a read replica", in_recovery is False, f"in_recovery={in_recovery}")
    history = [list(r) for r in sv.history_with_digests(conn)]
    say(f"  note: migration history: {history_text(history) or 'none'}")
    fp = server_fingerprint(conn)
    check("the server fingerprint is readable (SHA-256 of the cluster's system identifier)", bool(fp), f"{(fp or '?')[:16]}…")
    say("  note: " + ("this is the fingerprint the owner's approval already binds" if bound
                      else "not bound yet: the owner runs scripts/live_target.py bind-fingerprint after this check"))
    after = sv.connect_snapshot(conn)
    d_before, d_after = dbcheck.snapshot_digest(before), dbcheck.snapshot_digest(after)
    check("catalogue, roles, storage and auth counts identical before and after the check", d_before == d_after, d_before[:16])
    xid = conn.execute("select txid_current_if_assigned()").fetchone()[0]
    check("no transaction id was assigned: nothing was written", xid is None, f"txid_current_if_assigned={xid}")
    ev.data.update(read_only=ro == "on", server_version=vtext, current_user=cur_user, database=dbname, in_recovery=in_recovery,
                   history=names(history), server_fingerprint_sha256=fp, server_fingerprint=fp,
                   snapshot_digest_before=d_before, snapshot_digest_after=d_after, txid_assigned=xid,
                   tls=bool(getattr(conn.pgconn, "ssl_in_use", False)),
                   approved_identity=target.identity.fingerprint() if live else None)


# ---- inventory: what the project really looks like (read-only) --------------------------------------------------------
def baseline_differences(catalogue: dict[str, Any]) -> list[str]:
    """The schema inventory against the recorded 001-006 one, grants aside (007's and 008's own objects left out)."""
    exp = sv.expected_baseline()["catalogue"]
    rest = dbcheck.without_008(dbcheck.without_007(catalogue))
    return dbcheck.snapshot_diff({k: v for k, v in exp.items() if k not in GRANT_PARTS},
                                 {k: v for k, v in rest.items() if k not in GRANT_PARTS})


def phase_inventory(conn: Any, target: Target, ev: sv.Evidence, fp: str, stamp: str,
                    auth_reader: Callable[[lt.LiveTarget], dict[str, Any]]) -> None:
    say("## inventory (read-only): structure, privileges, storage and data as they are")
    if not sv.session_read_only(conn, "this session is read-only (the server refuses any write, DDL included)"):
        return
    if not identity_checks(conn, target, fp):
        return
    state = capture_state(conn)
    data = livecheck.data_record(conn)
    me = state["roles"]["current_user"]
    ok = check(f"the connecting role is {OWNER}, the role the migrations run as", me == OWNER, f"current_user={me}")
    history = state["history"]
    base = expected_history("006")
    ok &= check("migration history begins with exactly 001-006 (versions and names)", names(history)[:len(base)] == base,
                history_text(history))
    known = [g for g in ("006", *GATES) if names(history) == expected_history(g)]
    say("  note: the history " + (f"is exactly the approved sequence through {known[0]}" if known
                                  else "is not a plain prefix of the approved sequence (a revert, or something else)"))
    pinned = release.statement_digests()
    mismatch = [str(v) for v, _, d in history if str(v) in pinned and pinned[str(v)] != d]
    say("  note: recorded statements against the pinned digests: "
        + (f"differ for {', '.join(mismatch)} (a point for review: the pins were measured with CLI {SUPABASE_CLI_VERSION})"
           if mismatch else f"equal for all {len([v for v, _, _ in history if str(v) in pinned])} pinned migrations"))
    diff = baseline_differences(state["catalogue"])
    ok &= check("the schema inventory equals the recorded 001-006 one, grants aside (tables, columns, constraints, indexes, "
                "triggers, functions, policies)", not diff, "; ".join(diff[:3]))
    foreign = livecheck.not_owned_by(state["owners"], OWNER)
    ok &= check(f"every table, view, sequence and function in public belongs to {OWNER}", not foreign, "; ".join(foreign[:3]))
    for c in boot.api_role_isolation_checks(conn):
        ok &= check(*c)
    ok &= sv.readonly_probe_checks(conn, ev, "authorization", target=None)
    m = privileges.matrix(conn)
    exposures = privileges.exposures(m)
    model = privileges.grant_model(conn)
    say(f"  note: grant model '{model}'; {len(state['acl'])} grants to PUBLIC and the API roles; {len(exposures)} exposure(s); "
        f"{len(state['default_acl'])} default-privilege entries")
    after_009 = livecheck.default_acl_after_009(state["default_acl"], OWNER)
    changes = livecheck.default_acl_changes(state["default_acl"], after_009)
    say(f"  note: 009 would change {len(changes['removed'])} default-privilege entr{'y' if len(changes['removed']) == 1 else 'ies'} "
        f"of {OWNER} in public")
    plan = livecheck.plan_009(state["acl"], json.loads(sv.ACL_AFTER_009.read_text(encoding="utf-8")))
    if model != "009":
        say(f"  note: 009 would take the grants from {plan['before']} to {plan['after']}: {len(plan['revoked'])} revoked, "
            f"{len(plan['granted'])} granted, {plan['unchanged']} unchanged")
    caps = sv.g008_capability_checks(conn)
    for name, good, detail in caps:
        say(f"  note (for 008): [{'yes' if good else 'NO'}] {name}" + (f" — {detail}" if detail else ""))
    storage = livecheck.storage_facts(conn)
    fired = livecheck.update_triggers_on(state["storage_triggers"], "buckets", livecheck.LIMIT_COLUMNS)
    say(f"  note (for 008): {len(state['storage_triggers'])} trigger(s) on storage.objects and storage.buckets; an update of the "
        f"two limit columns fires: {', '.join(fired) or 'none'}")
    say("  note (for 008): the buckets " + ("are exactly the three private ones without limits"
                                            if state["buckets"] == dbcheck.BUCKETS_BEFORE_008 else "are NOT the three private ones without limits"))
    files, docs = livecheck.stored_files(conn), livecheck.documents(conn)
    quiet = livecheck.quiet_checks(conn)
    for name, good, detail in quiet:
        say(f"  note: [{'yes' if good else 'NO'}] {name}" + (f" — {detail}" if detail else ""))
    signups: dict[str, Any] | None = None
    if isinstance(target, lt.LiveTarget) and target.api_url and target.publishable_key:
        signups = auth_reader(target)
        flag = signups.get("disable_signup")
        say("  note: new sign-ups are " + ("off" if flag is True else "ON: the owner decides in the dashboard" if flag is False
                                           else f"not readable (HTTP {signups.get('status')})"))
    else:
        say("  note: new sign-ups were not read (no publishable key in the live env file, or a local rehearsal)")
    readiness = livecheck.dump_readiness(conn)
    unread = [t for t, readable, _ in readiness if not readable]
    stopped = [t for t, _, blocked in readiness if blocked]
    say(f"  note (for the backup): {len(readiness) - len(unread)} of {len(readiness)} tables in auth and storage readable"
        + (f"; not readable: {', '.join(unread[:6])}" if unread else "")
        + (f"; row-level security would stop a dump at: {', '.join(stopped[:6])}" if stopped else ""))
    again = capture_state(conn)
    drift = livecheck.state_differences(state, again)
    ok &= check("nothing changed while the inventory ran: the same structure before and after", not drift, "; ".join(drift[:2]))
    moved = livecheck.data_differences(data, livecheck.data_record(conn))
    say("  note: data while the inventory ran: " + ("unchanged" if not moved else "moved (the system is in use): " + "; ".join(moved[:3])))
    ev.data.update(
        server_fingerprint=fp, history=names(history), history_digest_mismatch=mismatch, grant_model=model,
        exposures=exposures, default_acl_after_009=after_009, default_acl_changes_by_009=changes,
        plan_009={k: v for k, v in plan.items() if k not in ("revoked", "granted")}, sentinels=livecheck.sentinels(conn),
        capabilities_008=[list(c) for c in caps], storage=storage, limit_column_triggers=fired, stored_files=files,
        documents=docs, quiet=[list(c) for c in quiet], sessions=livecheck.sessions(conn), data=data, signups=signups,
        backup_readiness={"tables": readiness, "unreadable": unread, "row_security_stops_dump": stopped})
    ev.save_json(f"live-plan-009_{stamp}.json", plan)
    if ok:                      # only a state whose checks passed can ever be named as a reference
        ev.data["reference_state"] = reference_record(ev, state, f"live-state_inventory_{stamp}.json", "inventory")


# ---- the three gates ------------------------------------------------------------------------------------------------
def gate_entry(conn: Any, target: Target, ev: sv.Evidence, gate: str, fp: str, ref_name: str | None
               ) -> tuple[bool, dict[str, Any] | None]:
    """The state this migration was prepared for: exactly what the reference recorded, on this server. Read-only."""
    if not identity_checks(conn, target, fp):
        return False, None
    _, ref_state, why = load_reference(ev.dir, ref_name, fp, phases=(
        "live-inventory", f"live-migrate-{PRIOR[gate]}", f"live-validate-{PRIOR[gate]}"))
    ok = check("the reference record is on file, passed every check and belongs to this server", ref_state is not None,
               why or str(ref_name))
    state = capture_state(conn)
    want = expected_history(PRIOR[gate])
    ok &= check(f"migration history is exactly {history_text(want)} (versions and names): {gate} is next",
                names(state["history"]) == want, history_text(state["history"]))
    if ref_state is not None:
        ok &= check("the recorded statements of every applied migration are those the reference recorded",
                    state["history"] == ref_state["history"], "")
        diffs = livecheck.state_differences(ref_state, state)
        ok &= check("nothing changed in structure since the reference: schema inventory, exact grants, default privileges, "
                    "everything outside public, buckets, owners, storage triggers and roles", not diffs, "; ".join(diffs[:3]))
    e, applied = release.entry(gate), [str(r[0]) for r in state["history"]]
    ok &= check(f"{gate}'s approved deployment version {e.version} is later than every applied version ({max(applied, default='')})",
                bool(e.version) and all(str(e.version) > v for v in applied))
    me = state["roles"]["current_user"]
    ok &= check(f"the connecting role is {OWNER}, which owns every object in public", me == OWNER
                and not livecheck.not_owned_by(state["owners"], OWNER), f"current_user={me}")
    if gate == "009":
        m = privileges.matrix(conn)
        ok &= check("the objects 009 names exist exactly: 22 relations, 3 sequences, 44 functions",
                    sorted(m["tables"]) == sorted(privileges.BASELINE_RELATIONS)
                    and sorted(m["sequences"]) == sorted(privileges.BASELINE_SEQUENCES)
                    and sorted(m["functions"]) == sorted(privileges.BASELINE_FUNCTIONS),
                    f"{len(m['tables'])} relations, {len(m['sequences'])} sequences, {len(m['functions'])} functions")
        for c in boot.api_role_isolation_checks(conn):
            ok &= check(*c)
        ok &= check("009 is not applied: the grant model is not '009'", privileges.grant_model(conn) != "009",
                    privileges.grant_model(conn))
    elif gate == "007":
        ok &= check(*dbcheck.no_007_objects(conn))
        bad = dbcheck.additive_violations(e.path().read_text(encoding="utf-8"))
        ok &= check("proposal 007 is additive (nothing existing is dropped, altered or deleted)", not bad, "; ".join(bad[:3]))
    else:
        ok &= check(*dbcheck.no_008_objects(conn))
        for c in sv.g008_capability_checks(conn):
            ok &= check(*c)
    for c in livecheck.quiet_checks(conn):
        ok &= check(*c)
    return ok, state


def backup_record(ev_dir: Path, name: str | None, fp: str) -> tuple[dict[str, Any] | None, str]:
    """(record, why not). The record of a restore test this server's backup passed, named on the command line."""
    if not name or Path(name).name != name:
        return None, "--backup-record must be the bare name of a record in the evidence folder"
    try:
        rec = json.loads((ev_dir / name).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None, f"{name} is not a readable record"
    if not isinstance(rec, dict) or rec.get("phase") != BACKUP_PHASE:
        return None, f"{name} is not the record of a restore test"
    if rec.get("failed") != 0 or not rec.get("passed") or rec.get("refused"):
        return None, f"{name} did not pass every check"
    if rec.get("server_fingerprint") != fp:
        return None, f"{name} belongs to another server"
    if not isinstance(rec.get("dump"), dict) or not isinstance(rec.get("data"), dict) \
            or not all(isinstance(rec["data"].get(k), dict) for k in ("records", "rows")):
        return None, f"{name} does not say which dump it tested, or what data that dump holds"
    return rec, ""


def backup_of_today(conn: Any, ev: sv.Evidence, name: str | None, fp: str, *, need_files: bool, today: Any = None) -> bool:
    """Plan 31, section 3: no migration is executed without that day's backup and its restore test. For 008 the
    backup must also hold a current, checked copy of the stored files: 008 is the first change that lets one be
    removed, and such a file comes back from nothing else."""
    rec, why = backup_record(ev.dir, name, fp)
    ok = check("the record of a backup of this server is on file, and its restore test passed every check", rec is not None,
               why or str(name))
    if rec is None:
        return False
    try:
        taken = datetime.fromisoformat(str(rec["dump"].get("finished_at"))).astimezone().date()
    except ValueError:
        taken = None
    day = today or datetime.now().astimezone().date()
    ok &= check("that backup was taken today", taken == day, str(taken))
    ev.data["backup"] = {"record": name, "dump_sha256": rec["dump"].get("sha256"), "taken_on": str(taken),
                         "files_checked": bool((rec.get("files") or {}).get("checked"))}
    now = livecheck.normal(livecheck.data_record(conn))
    unread = livecheck.unreadable_data(now)
    moved = livecheck.data_differences(rec["data"], now)
    ok &= check("that backup holds exactly the data there is now: rows and a digest per table, Auth users and stored-object "
                "records" + (" (so the owner's copy of the stored files is current too)" if need_files else ""),
                not unread and not moved, "; ".join((unread + moved)[:3]) or "nothing moved since the backup")
    if need_files:
        files = rec.get("files") or {}
        ok &= check("its restore test checked the owner's copy of the stored files, and every file check passed",
                    files.get("checked") is True and files.get("failed") == 0, str(files.get("reason") or ""))
    return ok


def app_in_use(ev: sv.Evidence, checkout: str | None, save_as: str | None) -> bool:
    """Plan 31, section 8.1: the web app in use is inside the 009 matrix. Its statements are read from git, at the
    commit the named checkout is at, and that checkout has no change under apps/web. Offline: git objects only, and
    nothing is written in that checkout (git is told to take no optional lock)."""
    path = Path(checkout or "")
    try:
        report = appcheck.run_check(path, "HEAD", "009", path)
        branch = appcheck.git(path, "rev-parse", "--abbrev-ref", "HEAD").strip()
    except (RuntimeError, ValueError, OSError) as e:
        return check("the checkout the web app in use runs from can be read with git", False, scrub(str(e), sv.SECRETS)[:160])
    if save_as:
        ev.save_json(save_as, report)
        ev.data["app_in_use"] = {
            "file": save_as, "branch": branch, "commit": report["commit"], "source_files": report["files"],
            "relations_read": len(report["relations_read"]), "functions_called": len(report["functions_called"]),
            "writes": [f"{w['kind']} {w['relation']} ({', '.join(w['columns'])})" for w in report["writes"]],
            "passed": report["passed"], "failed": report["failed"]}
    say(f"  the web app in use: branch {branch} at {report['commit'][:12]}, {report['files']} source files")
    return report_all([(f"app in use: {c['check']}", bool(c["ok"]), str(c["detail"])) for c in report["checks"]])


def rollback_009(conn: Any, ev: sv.Evidence, state: dict[str, Any], pinned_sha: str | None, *, must_match: bool) -> tuple[bool, Path | None]:
    """The rollback of 009 for this project, generated from its own grants as they are now. The dry run puts it on
    file; an execution requires that regenerating it gives exactly the file whose SHA-256 the owner was shown."""
    after = json.loads(sv.ACL_AFTER_009.read_text(encoding="utf-8"))
    text = livecheck.rollback_009_sql(state["acl"], after, livecheck.sentinels(conn))
    sha = hashlib.sha256(text.encode("utf-8")).hexdigest()
    path = ev.dir / f"live-rollback-009_{sha[:16]}.sql"
    if not path.exists():
        path.write_text(text, encoding="utf-8")
    same = hashlib.sha256(path.read_bytes()).hexdigest() == sha
    ev.data.update(rollback_009_file=path.name, rollback_009_sha256=sha)
    ok = check("the rollback of 009 for this project is on file, generated from its own grants as they are now", same,
               f"{path.name}, sha256 {sha[:16]}…")
    if must_match:
        ok &= check("it is exactly the rollback the owner was shown (--rollback-sha256)", pinned_sha == sha,
                    f"{(pinned_sha or 'not given')[:16]}…")
    return ok, path


def plan_for(gate: str, state: dict[str, Any]) -> dict[str, Any]:
    if gate == "009":
        plan = livecheck.plan_009(state["acl"], json.loads(sv.ACL_AFTER_009.read_text(encoding="utf-8")))
        after = livecheck.default_acl_after_009(state["default_acl"], OWNER)
        plan["default_privileges"] = livecheck.default_acl_changes(state["default_acl"], after)
        return plan
    return sv.plan_007() if gate == "007" else sv.plan_008()


def plan_summary(gate: str, plan: dict[str, Any]) -> str:
    if gate == "009":
        return (f"grants {plan['before']} -> {plan['after']}: {len(plan['revoked'])} revoked, {len(plan['granted'])} granted, "
                f"{plan['unchanged']} unchanged; {len(plan['default_privileges']['removed'])} default-privilege entr"
                f"{'y' if len(plan['default_privileges']['removed']) == 1 else 'ies'} of {OWNER} in public lose the API roles")
    if gate == "007":
        return (f"adds {len(plan['tables'])} tables, {len(plan['functions'])} functions, {len(plan['trigger_functions'])} trigger "
                f"functions, {len(plan['triggers'])} triggers, {len(plan['policies'])} policies, {len(plan['grants'])} grants and "
                f"{plan['reference_rows']['pipeline_transitions']} reference rows; nothing existing changes")
    return (f"adds 1 function, 1 delete policy on storage.objects and {len(plan['grants'])} grant, and sets limits on "
            f"{len(plan['buckets_after'])} bucket rows; nothing existing changes")


def staged(entries: list[release.Entry]) -> tuple[bool, Path | None]:
    probs = release.problems()
    ok = check("deployment manifest db/release/sequence.json is sound (order, names, pinned SHA-256 of every source)",
               not probs, "; ".join(probs[:2]))
    if not ok:
        return False, None
    work = release.stage(entries)
    return sv.push_folder_ok(work, entries), work


def owners_ok(before: list[Any], after: list[Any]) -> tuple[bool, str]:
    b, a = livecheck.row_set(before), livecheck.row_set(after)
    new = [json.loads(r) for r in a - b]
    return not (b - a) and all(r[2] == OWNER for r in new), f"{len(new)} new, {len(b - a)} changed or gone"


def gate_post(conn: Any, ev: sv.Evidence, gate: str, before: dict[str, Any], data: dict[str, Any], *, strict_data: bool
              ) -> tuple[bool, dict[str, Any]]:
    """Everything the gate must find once its migration is committed, against the state recorded immediately before
    the push. Read-only. `strict_data`: right after the push the data must be exactly as before; in a later
    validation the system has been in use, so a difference in data is a note."""
    after = capture_state(conn)
    e = release.entry(gate)
    want = [*names(before["history"]), [str(e.version), e.name]]
    ok = check(f"migration history is exactly {history_text(want)} (versions and names)", names(after["history"]) == want,
               history_text(after["history"]))
    ok &= check("the recorded statements of the earlier migrations are unchanged", after["history"][:-1] == before["history"])
    pin = release.statement_digests().get(str(e.version))
    ok &= check(f"the SQL {gate} ran is byte-identical to the pinned file (CLI-recorded statements, SHA-256)",
                bool(after["history"]) and after["history"][-1][2] == pin, f"{str(pin)[:16]}…")
    b_cat, a_cat = before["catalogue"], after["catalogue"]
    m = privileges.matrix(conn)
    if gate == "009":
        diff = dbcheck.snapshot_diff({k: v for k, v in b_cat.items() if k not in GRANT_PARTS},
                                     {k: v for k, v in a_cat.items() if k not in GRANT_PARTS})
        ok &= check("the schema inventory is unchanged apart from grants: no object and no definition changed", not diff, "; ".join(diff[:3]))
        want_acl = json.loads(sv.ACL_AFTER_009.read_text(encoding="utf-8"))
        ok &= check("exact grants equal the rehearsed result of 009", sv._sorted_rows(after["acl"]) == sv._sorted_rows(want_acl),
                    f"{len(after['acl'])} grants")
        aud = privileges.audit(m, privileges.TARGET_009)
        ok &= check("privilege matrix is exactly proposal 009's (audit empty)", not aud, "; ".join(aud[:3]))
        want_defaults = livecheck.default_acl_after_009(before["default_acl"], OWNER)
        ok &= check(f"default privileges: the entries of {OWNER} in public no longer name an API role; every other entry is "
                    "unchanged, text for text", sorted(after["default_acl"]) == want_defaults, f"{len(after['default_acl'])} entries")
        expected_whole = {**before["whole"], "default_acl": livecheck.default_acl_after_009(before["whole"].get("default_acl", []), OWNER)}
        target_name = "009"
        outside_want = before["outside"]
        ok &= check("buckets unchanged", after["buckets"] == before["buckets"])
        ignore: tuple[str, ...] = ()
    elif gate == "007":
        diff = dbcheck.snapshot_diff(b_cat, dbcheck.without_007(a_cat))
        ok &= check("nothing outside 007 changed: the inventory minus 007's objects equals the one before (grants included)",
                    not diff, "; ".join(diff[:3]))
        for c in dbcheck.verify_007_schema(conn) + dbcheck.verify_007_privileges(conn) + [dbcheck.transitions_match_state_machine(conn)]:
            ok &= check(*c)
        rest, seven = dbcheck.split_007_acl(after["acl"])
        ok &= check("exact grants on everything that existed are exactly as before", sv._sorted_rows(rest) == sv._sorted_rows(before["acl"]))
        want7 = dbcheck.expected_007_grants()
        ok &= check(f"exact grants on 007's own objects are the {len(want7)} reviewed ones, nothing else", seven == want7, f"{len(seven)} found")
        aud = privileges.audit(m, privileges.TARGET_007)
        ok &= check("privilege matrix is exactly proposal 009's plus proposal 007's (audit empty)", not aud, "; ".join(aud[:3]))
        ok &= check("every default-privilege entry is unchanged, text for text", after["default_acl"] == before["default_acl"])
        expected_whole = None
        target_name = "007"
        outside_want = before["outside"]
        ok &= check("buckets unchanged", after["buckets"] == before["buckets"])
        ignore = tuple(dbcheck.PIPELINE_TABLES)
    else:
        rest_cat, own = dbcheck.split_008(a_cat)
        diff = dbcheck.snapshot_diff(b_cat, rest_cat)
        ok &= check("nothing outside 008 changed: the inventory minus 008's objects equals the one before (grants included)",
                    not diff, "; ".join(diff[:3]))
        ok &= check("what 008 added to the inventory equals the rehearsed rows: one function, its three grant rows, one policy",
                    own == dbcheck.expected_008(), str({k: len(v) for k, v in own.items()}))
        for c in dbcheck.verify_008(conn):
            ok &= check(*c)
        rest, eight = dbcheck.split_008_acl(after["acl"])
        ok &= check("exact grants on everything that existed are exactly as before", sv._sorted_rows(rest) == sv._sorted_rows(before["acl"]))
        ok &= check("exact grants on 008's function: EXECUTE for authenticated, nothing else", eight == dbcheck.expected_008_grants(), str(eight))
        aud = privileges.audit(m, privileges.TARGET_008)
        ok &= check("privilege matrix is exactly proposal 009's plus 007's plus 008's (audit empty)", not aud, "; ".join(aud[:3]))
        ok &= check("every default-privilege entry is unchanged, text for text", after["default_acl"] == before["default_acl"])
        expected_whole = None
        target_name = "008"
        outside_want = {**before["outside"], "policies_outside": [*before["outside"].get("policies_outside", []),
                                                                  *dbcheck.expected_008()["policies"]]}
        ignore = ()
    ok &= check("only the reviewed exposure remains (anon EXECUTE is_owner())",
                privileges.exposures(m) == list(privileges.ACCEPTED_EXPOSURES_009), str(privileges.exposures(m))[:160])
    ok &= check("grant model is '009' (the browser reads, no API role can TRUNCATE)", privileges.grant_model(conn) == "009")
    if gate == "009":
        assert expected_whole is not None
        changes, want_changes = sv.snapshot_changes(before["whole"], after["whole"]), sv.snapshot_changes(before["whole"], expected_whole)
        what = f"the only change outside object grants is in the default privileges of {OWNER} in public"
    elif gate == "007":
        changes, want_changes = sv.snapshot_changes(before["whole"], after["whole"]), sv.expected_changes_for_007(conn, before["whole"])
        what = "only 007's six tables, their indexes and sequences, seven functions and six policies were added"
    else:
        changes, want_changes = sv.snapshot_changes(before["whole"], after["whole"]), sv.expected_changes_for_008(before["whole"])
        what = "the only changes are one more function in public and one more policy, on storage.objects"
    ev.data["changes"] = changes
    ok &= check(f"whole-database comparison: {what}; roles, extensions, event triggers, publications, other schemas and the "
                "bucket list unchanged", changes == want_changes, json.dumps(changes)[:200])
    od = privprobe.snapshot_differences(outside_want, after["outside"])
    ok &= check("nothing outside public changed (every schema's privileges, Supabase's schemas, roles, memberships, other "
                "defaults)" if gate != "008" else "outside public the only change is the one reviewed policy on storage.objects",
                not od, "; ".join(od[:2]))
    good, detail = owners_ok(before["owners"], after["owners"])
    ok &= check(f"no existing object changed its owner; every new object belongs to {OWNER}", good, detail)
    ok &= check("the triggers on the storage tables and the role facts are unchanged",
                after["storage_triggers"] == before["storage_triggers"] and after["roles"] == before["roles"])
    data_after = livecheck.data_record(conn)
    moved = livecheck.data_differences(data, data_after, ignore_tables=ignore)
    if strict_data:
        ok &= check("existing records, Auth users and stored-object records are exactly as before the push", not moved, "; ".join(moved[:3]))
    else:
        say("  note: data since the push: " + ("unchanged" if not moved else "moved (the system is in use): " + "; ".join(moved[:3])))
    if gate == "007":
        rows = data_after["rows"]
        only = rows.get("pipeline_transitions") == dbcheck.transition_count() and not any(
            rows.get(t) for t in dbcheck.PIPELINE_TABLES if t != "pipeline_transitions")
        if strict_data:
            ok &= check(f"007's tables hold the {dbcheck.transition_count()} reference rows and nothing else", only,
                        str({t: rows.get(t) for t in dbcheck.PIPELINE_TABLES}))
    ok &= sv.readonly_probe_checks(conn, ev, "authorization_after", target=target_name)
    ev.data["data_after"] = data_after
    return ok, after


class Interrupted(Exception):
    """A signal ended the run (the terminal closed, a TERM): handled like Ctrl-C, so the record is still written."""


def arm_signals() -> dict[int, Any]:
    """SIGTERM and SIGHUP end the run the way Ctrl-C does: as an exception, so the record of the run is written."""
    def stop(signum: int, frame: Any) -> None:
        raise Interrupted(signal.Signals(signum).name)

    previous: dict[int, Any] = {}
    for sig in (signal.SIGTERM, signal.SIGHUP):
        try:
            previous[sig] = signal.signal(sig, stop)
        except (ValueError, OSError):                     # not the main thread: nothing to arm
            pass
    return previous


def disarm_signals(previous: dict[int, Any]) -> None:
    for sig, handler in previous.items():
        signal.signal(sig, handler)


def intent_record(ev: sv.Evidence, kind: str, gate: str, stamp: str, **fields: Any) -> str:
    """The record filed immediately before a push: what is about to be pushed, onto which state. It stays on file
    whatever happens next. If the run's own record is never written (the process killed hard, the power gone), this one
    still says that a push was started, and from which state."""
    name = f"live-intent-{kind}-{gate}_{stamp}.json"
    ev.save_json(name, {"phase": f"live-{kind}-{gate}", "gate": gate, "intent": True, "push_started": True, "outcome": "unknown",
                        "started_at": datetime.now(UTC).isoformat(timespec="seconds"), **fields})
    return name


def revert_name(gate: str) -> str:
    return ROLLBACK_009_NAME if gate == "009" else release.entry(f"{gate}_rollback").name


STOP_UNKNOWN = {
    "migrate": ("STOP: the push may or may not have been committed. Do not run it again. The read-only "
                "validate-{gate} --reference <the record of this run, or its intent record> finds out, and records the state."),
    "revert": ("STOP: the revert may or may not have been committed. Do not run it again with its execute flag. The same "
               "revert-{gate} command WITHOUT --execute-revert-{gate}, a read-only dry run, finds out whether it was committed "
               "(while another session of this role is busy it says 'not settled yet': run it again once that has ended)."),
}


def phase_migrate(conn: Any, target: Target, ev: sv.Evidence, gate: str, a: argparse.Namespace, fp: str, stamp: str, *,
                  execute: bool, with_cli: bool, confirm: Callable[[], bool] | None = None) -> None:
    say(f"## {'migrate' if with_cli else 'preflight'}-{gate} ({LABEL[gate]})" + ("" if execute else " — read-only"))
    if not sv.session_read_only(conn, "this session is read-only (the server refuses any write, DDL included)"
                                + ("; the push runs in the CLI's own session" if execute else "")):
        return
    ok, state = gate_entry(conn, target, ev, gate, fp, a.reference)
    if not ok or state is None:
        say(f"REFUSED: the database is not the state the reference recorded, or {gate} cannot start from it; nothing was changed")
        return
    data = livecheck.data_record(conn)
    plan = plan_for(gate, state)
    ev.save_json(f"live-plan-{gate}_{stamp}.json", plan)
    before_file = f"live-state_before-{gate}_{stamp}.json"
    ev.save_json(before_file, state)
    ev.data.update(server_fingerprint=fp, gate=gate, plan_summary=plan_summary(gate, plan), data_before=data,
                   before_state={"file": before_file, "digests": livecheck.state_digests(state), "history": names(state["history"])})
    say(f"  plan (not executed): {plan_summary(gate, plan)} (details: live-plan-{gate}_{stamp}.json)")
    ok = True
    if gate == "009":
        ok, _ = rollback_009(conn, ev, state, a.rollback_sha256, must_match=execute)
    ok &= sv.readonly_probe_checks(conn, ev, "authorization_before", target=PROBE_BEFORE[gate])
    if a.backup_record:                                   # required for an execution; a dry run shows whether it would pass
        ok &= backup_of_today(conn, ev, a.backup_record, fp, need_files=gate == "008")
    if not with_cli:
        if not ok:
            say("REFUSED: a check above failed; nothing was changed")
        return
    if gate == "009":
        ok &= app_in_use(ev, a.app_checkout, f"live-app-check_{stamp}.json")
    ok &= report_all(cli_url_checks(target))
    ok &= cli_version_ok()
    entries = release.prefix(gate)
    good, work = staged(entries)
    if not (ok and good and work):
        say("REFUSED: a check above failed; nothing was pushed")
        if work:
            shutil.rmtree(work, ignore_errors=True)
        return
    name = entries[-1].filename
    try:
        code, out = push(target.dsn, work, dry_run=True)
        ev.data["cli_dry_run_output"] = out.strip()[-3000:]
        if not check(f"CLI dry run lists exactly one pending migration: {name}", code == 0 and sv.parse_pending(out) == [name],
                     f"exit {code} pending={sv.parse_pending(out)}"):
            say("    " + out.strip().replace("\n", "\n    ")[:1500])
            return
        if not execute:
            diffs = livecheck.state_differences(state, capture_state(conn))
            moved = livecheck.data_differences(data, livecheck.data_record(conn))
            check("the dry run changed nothing: structure and data exactly as before", not diffs and not moved, "; ".join((diffs + moved)[:2]))
            say(f"  (read-only dry run only; the owner's instruction '{lt.INSTRUCTIONS[gate]}' is needed for --execute-{gate})")
            return
        if confirm is None or not confirm():                  # the phrase, now that this run's own checks have passed
            return
        say("## repeated immediately before the push")
        again, state2 = gate_entry(conn, target, ev, gate, fp, a.reference)
        if again and state2 is not None:
            moved = livecheck.data_differences(data, livecheck.data_record(conn))
            again &= check("structure and data did not move since the checks above", not livecheck.state_differences(state, state2)
                           and not moved, "; ".join(moved[:2]))
        if gate == "009" and again and state2 is not None:
            again &= rollback_009(conn, ev, state2, a.rollback_sha256, must_match=True)[0]
        if gate == "009":
            again &= app_in_use(ev, a.app_checkout, None)
        again &= backup_of_today(conn, ev, a.backup_record, fp, need_files=gate == "008")
        again &= report_all(cli_url_checks(target))
        again &= cli_version_ok()
        again &= sv.push_folder_ok(work, entries, before_push=True)
        again &= report_all(push_preconditions(conn))
        if not again:
            say("REFUSED: a check repeated immediately before the push failed; nothing was pushed")
            return
        e = entries[-1]
        ev.data.update(push_started=datetime.now(UTC).isoformat(timespec="seconds"), outcome="unknown")
        ev.data["intent_record"] = intent_record(
            ev, "migrate", gate, stamp, server_fingerprint=fp, reference=a.reference, before_state=ev.data["before_state"],
            data_before=data, push={"version": str(e.version), "name": e.name, "file": name},
            **{k: ev.data[k] for k in ("rollback_009_file", "rollback_009_sha256") if k in ev.data})
        sessions = PushSessions(conn, work / "supabase" / "migrations" / name, ev, LOCK_WAIT_LIMIT_S,
                                reconnect=lambda: fresh_connection(target, fp))
        code, out = push(target.dsn, work, dry_run=False, watch=sessions.watch, on_stop=sessions.end)
        ev.data["cli_push_output"] = out.strip()[-4000:]
        if not check(f"supabase db push --yes exit 0 ({gate} with its own checks in one transaction)", code == 0, f"exit {code}"):
            say("    " + out.strip().replace("\n", "\n    ")[:1500])
            if not judge_failed_push(conn, sessions, "migrate", gate):
                ev.data["outcome"] = "unknown"
                return
            diffs = livecheck.state_differences(state, capture_state(conn))
            moved = livecheck.data_differences(data, livecheck.data_record(conn))
            nothing = check("nothing was committed: history, structure and data are exactly as before the push (the file is one "
                            "transaction)", not diffs and not moved, "; ".join((diffs + moved)[:2]))
            ev.data["outcome"] = "not committed" if nothing else "unknown"
            if nothing:
                say("  STOP: preserve this evidence; no automatic retry, reset or rollback")
            return
        ev.data.update(executed=True, outcome="committed")
        code, out = push(target.dsn, work, dry_run=True)
        check("second dry run: nothing pending", code == 0 and sv.parse_pending(out) == [], f"pending={sv.parse_pending(out)}")
    finally:
        shutil.rmtree(work, ignore_errors=True)
    say("## post-checks (after commit)")
    good, after = gate_post(conn, ev, gate, state, data, strict_data=True)
    ev.data["after_state"] = reference_record(ev, after, f"live-state_after-{gate}_{stamp}.json", f"after-{gate}")
    if good and not any(not r[1] for r in sv.RESULTS):          # only a state whose checks all passed starts the next gate
        ev.data["reference_state"] = ev.data["after_state"]


def executed_record(ev: sv.Evidence, gate: str, ref_name: str | None, fp: str
                    ) -> tuple[dict[str, Any] | None, dict[str, Any] | None, dict[str, Any] | None, str]:
    """(record, state before, state after, why not) of the execution of this gate, named on the command line: the
    record of the push itself, or of a later validation of it. The state after is None when the execution ended
    before it could record one; validate-NNN then records it."""
    phases = (f"live-migrate-{gate}", f"live-validate-{gate}")
    rec, before, why = load_reference(ev.dir, ref_name, fp, phases=phases, key="before_state", require_pass=False)
    if rec is None or before is None:
        return None, None, None, why
    if not rec.get("executed") and not (rec.get("push_started") and rec.get("outcome") == "unknown"):
        return None, None, None, f"{ref_name} is a dry run, or a push that was not committed: not the execution of {gate}"
    _, after, _ = load_reference(ev.dir, ref_name, fp, phases=phases, key="after_state", require_pass=False)
    return rec, before, after, ""


def outcome_now(conn: Any, gate: str, before: dict[str, Any]) -> tuple[str, list[str]]:
    """Whether a push of unknown outcome was committed, from the history as it is now: ("committed", []) when the
    history holds it with its pinned digest (a commit is final); ("busy", why) while another session of the connecting
    role is still running a statement or sits in an open transaction, since it could still commit; ("not committed",
    []) when neither, and the structure is exactly the state before; otherwise ("neither", why)."""
    e = release.entry(gate)
    state = capture_state(conn)
    rows = [r for r in state["history"] if [str(r[0]), str(r[1])] == [str(e.version), e.name]]
    if rows:
        pinned = release.statement_digests().get(str(e.version))
        if pinned and str(rows[0][2]) == pinned:
            return "committed", []
        return "neither", ["the history holds it, but not with its pinned statement digest"]
    busy = busy_sessions(conn)
    if busy:
        return "busy", [f"pid {p} {st}" for p, st, _ in busy[:3]]
    diffs = livecheck.state_differences(before, state)
    return ("not committed", []) if not diffs else ("neither", diffs)


def revert_reading_settled(conn: Any, ev: sv.Evidence, gate: str) -> bool:
    """For a revert's dry run, which is also how a revert of unknown outcome is settled: a revert that is not in the
    history counts as not committed only while no other session of the connecting role is busy, since such a session
    (an earlier run's, which could not be ended) could still commit it. The same rule as validate-NNN."""
    busy = busy_sessions(conn)
    if check(f"no other session of this role is still running a statement or sits in an open transaction: what the "
             f"history says about revert-{gate} is final", not busy, "; ".join(f"pid {p} {st}" for p, st, _ in busy[:3])):
        return True
    ev.data["outcome"] = "not settled yet (another session of the connecting role is busy)"
    say(f"  not settled yet: another session of this role is busy. If an earlier run of revert-{gate} has an unknown "
        "outcome, that session could still commit it. Run this dry run again once it has ended")
    return False


def phase_validate(conn: Any, target: Target, ev: sv.Evidence, gate: str, a: argparse.Namespace, fp: str, stamp: str) -> None:
    say(f"## validate-{gate} (the post-checks of {LABEL[gate]} again, read-only; compares with the records of its execution)")
    if not sv.session_read_only(conn, f"this session is read-only (validate-{gate} changes nothing)"):
        return
    if not identity_checks(conn, target, fp):
        return
    rec, before, after, why = executed_record(ev, gate, a.reference, fp)
    if not check(f"the record of the execution of {gate}, with the state before it, is on file", before is not None, why or str(a.reference)):
        return
    assert rec is not None and before is not None
    ev.data.update(server_fingerprint=fp, gate=gate, executed=True, validated_from=a.reference, before_state=rec.get("before_state"),
                   data_before=rec.get("data_before"), **{k: rec[k] for k in ("rollback_009_file", "rollback_009_sha256") if k in rec})
    if not rec.get("executed"):                           # a push whose outcome nobody saw: find out from the history now
        outcome, unexplained = outcome_now(conn, gate, before)
        if outcome == "busy":
            check("no other session of this role is still running a statement or sits in an open transaction: the outcome "
                  "can be settled now", False, "; ".join(unexplained))
            ev.data["outcome"] = "unknown"
            say(f"  not settled yet: such a session could still commit. Run validate-{gate} again once it has ended")
            return
        if outcome == "not committed":
            check(f"the outcome of the push is known now: it was NOT committed. The history does not hold {gate}, and the "
                  "structure is exactly the state before the push", True)
            ev.data.update(executed=False, outcome="not committed (found by validate)")
            say(f"  nothing to validate: {gate} can start again with a new dry run, from its original reference "
                f"({rec.get('reference') or 'the record that started it'})")
            return
        if not check(f"the outcome of the push is known now: it was committed (the history holds {gate} with its pinned "
                     "statement digest)", outcome == "committed", "; ".join(unexplained[:3])):
            ev.data["outcome"] = "unknown"
            say("  STOP: the database is neither the state before the push nor one with it committed; keep every record")
            return
        ev.data["outcome"] = "committed (found by validate)"
    if after is not None:
        diffs = livecheck.state_differences(after, capture_state(conn))
        check(f"nothing changed in structure since {gate} was applied: the state recorded after it is the state now", not diffs,
              "; ".join(diffs[:3]))
    else:
        say("  note: the execution left no record of the state after it (it ended before its post-checks); this run records it")
    good, now = gate_post(conn, ev, gate, before, rec.get("data_before") or {"records": {}, "rows": {}}, strict_data=False)
    ev.data["after_state"] = reference_record(ev, now, f"live-state_validated-{gate}_{stamp}.json", f"validated-{gate}")
    if good and not any(not r[1] for r in sv.RESULTS):
        ev.data["reference_state"] = ev.data["after_state"]


def canonical_defaults(state: dict[str, Any]) -> dict[str, Any]:
    """A state with every default-privilege entry's items sorted: a restore gives the same grants, and PostgreSQL may
    print them in another order."""
    def canon(rows: Any) -> list[list[Any]]:
        out = []
        for r in rows or []:
            r = list(r)
            r[3] = "{" + ",".join(sorted(str(r[3]).strip().strip("{}").split(","))) + "}"
            out.append(r)
        return sorted(out)

    return {**state, "default_acl": canon(state.get("default_acl")),
            "whole": {**state.get("whole", {}), "default_acl": canon(state.get("whole", {}).get("default_acl"))}}


def revert_entries(gate: str, history: list[list[Any]], version: str, rollback: Path | None, sha: str | None) -> list[release.Entry]:
    """The push folder for a revert: every applied file in order, then the revert under its new version."""
    by_name = {e.name: e for e in release.load()["sequence"]}
    out: list[release.Entry] = []
    for v, name, _ in history:
        if name in by_name and str(by_name[name].version) == str(v):
            out.append(by_name[name])
        elif name in ("007_rollback", "008_rollback"):
            out.append(release.entry(name).with_version(str(v)))
        else:
            raise TargetRefused(f"the history holds {name}, which this tool cannot stage; a revert needs its own plan here")
    if gate == "009":
        assert rollback is not None and sha is not None
        out.append(release.Entry(ROLLBACK_009_NAME, ROLLBACK_009_NAME, str(rollback), sha, version))
    else:
        out.append(release.entry(f"{gate}_rollback").with_version(version))
    return out


def phase_revert(conn: Any, target: Target, ev: sv.Evidence, gate: str, a: argparse.Namespace, fp: str, stamp: str, *, execute: bool,
                 confirm: Callable[[], bool] | None = None) -> None:
    """Undo one gate by rolling forward: its compensating script pushed as a NEW migration with a later version, so the
    history stays a true record. It starts only from the exact state the gate's execution left."""
    say(f"## revert-{gate} (undo {LABEL[gate]} by a new migration)" + ("" if execute else " — read-only dry run"))
    if not sv.session_read_only(conn, "this session is read-only" + ("; the push runs in the CLI's own session" if execute
                                                                     else " (dry run)")):
        return
    if not identity_checks(conn, target, fp):
        return
    rec, before, after, why = executed_record(ev, gate, a.reference, fp)
    if before is not None and after is None:
        why = f"{a.reference} holds no state after the push; run validate-{gate} first and name its record here"
    if not check(f"the record of the execution of {gate}, with the state before and after it, is on file",
                 before is not None and after is not None, why or str(a.reference)):
        return
    assert rec is not None and before is not None and after is not None
    ev.data.update(server_fingerprint=fp, gate=gate)
    state = capture_state(conn)
    data = livecheck.data_record(conn)
    parts = tuple(p for p in livecheck.STATE_PARTS if p != "history")
    if a.revert_version and [str(a.revert_version), revert_name(gate)] in names(state["history"]):
        say(f"  note: the history already holds the revert {a.revert_version} ({revert_name(gate)}): an earlier run committed it")
        if not check("this revert is not in the history yet: nothing is ever pushed twice", not execute, "it is there already"):
            say("REFUSED: nothing was pushed")
            return
        diffs = livecheck.state_differences(canonical_defaults(before), canonical_defaults(state), parts)
        found = check(f"the outcome of the earlier revert is known now: it was committed, and the structure is exactly what it "
                      f"was before {gate}", not diffs, "; ".join(diffs[:3]))
        ev.data["outcome"] = "committed (found by a dry run of the same revert)"
        found &= sv.readonly_probe_checks(conn, ev, "authorization_after_revert", target=PROBE_BEFORE[gate])
        if found and not any(not r[1] for r in sv.RESULTS):
            ev.data["reference_state"] = reference_record(ev, state, f"live-state_after-revert-{gate}_{stamp}.json",
                                                          f"after-revert-{gate}")
        return
    if not execute and not revert_reading_settled(conn, ev, gate):      # an execution checks this right before its push
        return
    diffs = livecheck.state_differences(after, state, parts)
    ok = check(f"the database is exactly in the state {gate} left: nothing was applied on top of it, or it was reverted first",
               not diffs, "; ".join(diffs[:3]))
    head = names(state["history"])[:len(after["history"])] == names(after["history"])
    tail = names(state["history"])[len(after["history"]):]
    later = {release.entry(g).name: g for g in GATES if GATES.index(g) > GATES.index(gate)}
    applied = sorted(later[n] for _, n in tail if n in later)
    undone = sorted(n.split("_")[0] for _, n in tail if n.endswith("_rollback") and n.split("_")[0] in later.values())
    pairs = len(applied) + len(undone) == len(tail) and applied == undone and len(set(applied)) == len(applied)
    ok &= check(f"the history is that of {gate}'s execution, followed only by later migrations that were each reverted",
                head and pairs, history_text(state["history"]))
    last = max((str(r[0]) for r in state["history"]), default="")
    ok &= check(f"--revert-version {a.revert_version} is a 14-digit UTC version later than every applied one ({last})",
                bool(re.fullmatch(r"\d{14}", a.revert_version or "")) and str(a.revert_version) > last)
    rollback: Path | None = None
    if gate == "009":
        sha = str(rec.get("rollback_009_sha256") or "")
        rollback = ev.dir / str(rec.get("rollback_009_file") or "missing")
        on_file = rollback.is_file() and hashlib.sha256(rollback.read_bytes()).hexdigest() == sha
        ok &= check("the rollback generated from this project's own grants before 009 is on file with the recorded SHA-256, "
                    "and it is the one named on the command line (--rollback-sha256)", on_file and a.rollback_sha256 == sha,
                    f"{rollback.name}, sha256 {sha[:16]}…")
    if gate == "007":
        rows = data["rows"]
        only = rows.get("pipeline_transitions") == dbcheck.transition_count() and not any(
            rows.get(t) for t in dbcheck.PIPELINE_TABLES if t != "pipeline_transitions")
        ok &= check("007's tables hold nothing but the reference rows: a revert destroys no pipeline history", only,
                    str({t: rows.get(t) for t in dbcheck.PIPELINE_TABLES}))
    for c in livecheck.quiet_checks(conn):
        ok &= check(*c)
    if a.backup_record:
        ok &= backup_of_today(conn, ev, a.backup_record, fp, need_files=False)
    ok &= report_all(cli_url_checks(target))
    ok &= cli_version_ok()
    if not ok:
        say("REFUSED: a check above failed; nothing was pushed")
        return
    entries = revert_entries(gate, state["history"], str(a.revert_version), rollback, a.rollback_sha256)
    good, work = staged(entries)
    if not (good and work):
        say("REFUSED: the push folder could not be staged; nothing was pushed")
        if work:
            shutil.rmtree(work, ignore_errors=True)
        return
    name = entries[-1].filename
    try:
        code, out = push(target.dsn, work, dry_run=True)
        if not check(f"CLI dry run lists exactly one pending migration: {name}", code == 0 and sv.parse_pending(out) == [name],
                     f"exit {code} pending={sv.parse_pending(out)}"):
            return
        if not execute:
            diffs = livecheck.state_differences(state, capture_state(conn))
            check("the dry run changed nothing: structure and data exactly as before",
                  not diffs and not livecheck.data_differences(data, livecheck.data_record(conn)), "; ".join(diffs[:2]))
            say(f"  (read-only dry run only; the owner's instruction '{lt.REVERT_INSTRUCTIONS[gate]}' is needed for --execute-revert-{gate})")
            return
        if confirm is None or not confirm():                  # the phrase, now that this run's own checks have passed
            return
        if gate == "007":
            ev.save_json(f"live-export-007-tables_{stamp}.json", {t: [r[0] for r in conn.execute(
                f"select row_to_json(x) from public.{t} x").fetchall()] for t in dbcheck.PIPELINE_TABLES})
            check("the six 007 tables were exported before anything is dropped (reference rows only)", True)
        say("## repeated immediately before the push")
        state2 = capture_state(conn)
        again = check("structure and data did not move since the checks above", not livecheck.state_differences(state, state2)
                      and not livecheck.data_differences(data, livecheck.data_record(conn)))
        for c in livecheck.quiet_checks(conn):
            again &= check(*c)
        again &= backup_of_today(conn, ev, a.backup_record, fp, need_files=False)
        again &= sv.push_folder_ok(work, entries, before_push=True)
        again &= report_all(push_preconditions(conn))
        if not again:
            say("REFUSED: a check repeated immediately before the push failed; nothing was pushed")
            return
        ev.data.update(push_started=datetime.now(UTC).isoformat(timespec="seconds"), outcome="unknown")
        ev.data["intent_record"] = intent_record(ev, "revert", gate, stamp, server_fingerprint=fp, reference=a.reference,
                                                 revert={"version": str(a.revert_version), "name": revert_name(gate), "file": name})
        sessions = PushSessions(conn, work / "supabase" / "migrations" / name, ev, LOCK_WAIT_LIMIT_S,
                                reconnect=lambda: fresh_connection(target, fp))
        code, out = push(target.dsn, work, dry_run=False, watch=sessions.watch, on_stop=sessions.end)
        ev.data["cli_push_output"] = out.strip()[-4000:]
        if not check("supabase db push --yes exit 0 (the revert in one transaction)", code == 0, f"exit {code}"):
            say("    " + out.strip().replace("\n", "\n    ")[:1500])
            if not judge_failed_push(conn, sessions, "revert", gate):
                ev.data["outcome"] = "unknown"
                return
            nothing = check("nothing was committed: structure and data are exactly as before the push", not livecheck.state_differences(
                state, capture_state(conn)) and not livecheck.data_differences(data, livecheck.data_record(conn)))
            ev.data["outcome"] = "not committed" if nothing else "unknown"
            if nothing:
                say("  STOP: preserve this evidence; no automatic retry, reset or rollback")
            return
        ev.data.update(executed=True, outcome="committed")
        code, out = push(target.dsn, work, dry_run=True)
        check("second dry run: nothing pending", code == 0 and sv.parse_pending(out) == [], f"pending={sv.parse_pending(out)}")
    finally:
        shutil.rmtree(work, ignore_errors=True)
    say("## post-checks (after commit)")
    now = capture_state(conn)
    want = [*names(state["history"]), [str(a.revert_version), entries[-1].name]]
    ok = check(f"migration history is exactly {history_text(want)}: it keeps {gate} and records its revert (no migration repair)",
               names(now["history"]) == want, history_text(now["history"]))
    diffs = livecheck.state_differences(canonical_defaults(before), canonical_defaults(now), parts)
    ok &= check(f"structure is exactly what it was before {gate}: schema inventory, exact grants, default privileges, "
                "everything outside public, buckets, owners, storage triggers and roles", not diffs, "; ".join(diffs[:3]))
    moved = livecheck.data_differences(data, livecheck.data_record(conn), ignore_tables=dbcheck.PIPELINE_TABLES if gate == "007" else ())
    ok &= check("existing records, Auth users and stored-object records are exactly as before the push", not moved, "; ".join(moved[:3]))
    ok &= sv.readonly_probe_checks(conn, ev, "authorization_after_revert", target=PROBE_BEFORE[gate])
    if ok and not any(not r[1] for r in sv.RESULTS):
        ev.data["reference_state"] = reference_record(ev, now, f"live-state_after-revert-{gate}_{stamp}.json", f"after-revert-{gate}")


# ---- command line -----------------------------------------------------------------------------------------------------
def instruction_for(phase: str, a: argparse.Namespace) -> str | None:
    """The owner's phrase this run needs, or None for a run that writes nothing."""
    kind, gate = phase.rsplit("-", 1)
    if kind == "migrate" and getattr(a, f"execute_{gate}"):
        return lt.INSTRUCTIONS[gate]
    if kind == "revert" and getattr(a, f"execute_revert_{gate}"):
        return lt.REVERT_INSTRUCTIONS[gate]
    return None


def typed_instruction(target: Target, phrase: str, a: argparse.Namespace, prompt: Callable[[str], str] | None,
                      interactive: bool | None) -> tuple[bool, str]:
    """(matched, why not). On the live project the phrase is typed at this prompt, in a terminal. A local rehearsal
    passes it with --rehearsal-phrase, which the live project refuses."""
    if isinstance(target, LocalTarget):
        if a.rehearsal_phrase is None:
            return False, "a local rehearsal passes the phrase with --rehearsal-phrase"
        return a.rehearsal_phrase.strip() == phrase, "not the phrase"
    if a.rehearsal_phrase is not None:
        return False, "--rehearsal-phrase belongs to a local rehearsal; on the live project the phrase is typed at the prompt"
    tty = sys.stdin.isatty() if interactive is None else interactive
    if not tty:
        return False, "run this in a terminal: the owner's instruction is typed at the prompt, never piped"
    ask = prompt or input
    try:
        given = ask(f"Every check above passed. This run now WRITES to the live project {target.project_ref[:4]}…. Type the "
                    f"owner's instruction exactly ({phrase}) to continue, anything else to stop: ")
    except (EOFError, KeyboardInterrupt):
        return False, "no phrase was typed"
    return given.strip() == phrase, "not the phrase"


def unique_stamp(ev_dir: Path) -> str:
    """A UTC stamp no file of this folder carries yet: two runs in the same second never share their state files."""
    base = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    stamp, n = base, 1
    while any(ev_dir.glob(f"*_{stamp}.json")):
        n += 1
        stamp = f"{base}-{n}"
    return stamp


def refusals_before_connecting(a: argparse.Namespace, fp: str) -> str | None:
    if a.phase != "connect" and not re.fullmatch(r"[0-9a-f]{64}", fp):
        return "--expect-server-fingerprint <64 hex characters> is required for this phase (from the read-only connect)"
    gate_phase = a.phase in GATE_PHASES
    kind = a.phase.rsplit("-", 1)[0] if gate_phase else a.phase
    if gate_phase and not a.reference:
        return "--reference <evidence file> is required: the record that holds the state this phase must find"
    if not gate_phase and a.reference:
        return f"--reference does not belong to --phase {a.phase}"
    if kind == "revert" and not a.revert_version:
        return "--revert-version <14-digit UTC version, later than every applied migration> is required"
    if kind != "revert" and a.revert_version:
        return f"--revert-version does not belong to --phase {a.phase}"
    for g in GATES:
        if getattr(a, f"execute_{g}") and a.phase != f"migrate-{g}":
            return f"--execute-{g} does not belong to --phase {a.phase}"
        if getattr(a, f"execute_revert_{g}") and a.phase != f"revert-{g}":
            return f"--execute-revert-{g} does not belong to --phase {a.phase}"
    needs_sha = (a.phase == "migrate-009" and a.execute_009) or a.phase == "revert-009"
    if needs_sha and not re.fullmatch(r"[0-9a-f]{64}", a.rollback_sha256 or ""):
        return "--rollback-sha256 <the SHA-256 of the generated rollback, from the dry run's record> is required"
    if a.rollback_sha256 and a.phase not in ("migrate-009", "revert-009"):
        return f"--rollback-sha256 does not belong to --phase {a.phase}"
    if a.phase == "migrate-009" and not a.app_checkout:
        return ("--app-checkout <the checkout the web app in use runs from> is required: 009 is not prepared, dry-run or "
                "pushed unless that app is inside the 009 matrix (docs/v2/31, section 8.1)")
    if a.app_checkout and a.phase != "migrate-009":
        return f"--app-checkout does not belong to --phase {a.phase}"
    writes = gate_phase and instruction_for(a.phase, a) is not None
    if writes and not a.backup_record:
        return ("--backup-record <the record of today's restore test> is required: no migration is executed without that "
                "day's backup (docs/v2/31, section 3)")
    if a.backup_record and kind not in ("preflight", "migrate", "revert"):
        return f"--backup-record does not belong to --phase {a.phase}"
    if a.rehearsal_phrase is not None and not writes:
        return "--rehearsal-phrase belongs to an executing phase of a local rehearsal"
    return None


def main(argv: list[str] | None = None, *, prompt: Callable[[str], str] | None = None, interactive: bool | None = None,
         auth_reader: Callable[[lt.LiveTarget], dict[str, Any]] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--live-env", help="the live env file (LIVE_* names), owner-approved")
    ap.add_argument("--expect-ref", help="the approved live project ref, typed for this command (required with --live-env)")
    ap.add_argument("--repo-root", help="the InternPilot checkout whose private/ folder holds the live files and evidence")
    ap.add_argument("--local-dsn", help="offline rehearsal against a throwaway PostgreSQL on this machine")
    ap.add_argument("--phase", required=True, choices=PHASES)
    ap.add_argument("--expect-server-fingerprint", help="SHA-256 of the server's system identifier (every phase except connect)")
    ap.add_argument("--reference", help="the evidence file whose recorded state this phase must find (gate phases)")
    for g in GATES:
        ap.add_argument(f"--execute-{g}", action="store_true", help=f"push {g} (the owner's '{lt.INSTRUCTIONS[g]}')")
        ap.add_argument(f"--execute-revert-{g}", action="store_true", help=f"push the revert of {g} ('{lt.REVERT_INSTRUCTIONS[g]}')")
    ap.add_argument("--revert-version", help="14-digit UTC version for a revert migration")
    ap.add_argument("--rollback-sha256", help="SHA-256 of the generated rollback of 009 (from the dry run's record)")
    ap.add_argument("--backup-record", help="the record of today's restore test of this server's backup (required to execute)")
    ap.add_argument("--app-checkout", help="migrate-009: the checkout the web app in use runs from (read with git, never written)")
    ap.add_argument("--rehearsal-phrase", help="local rehearsal only: the instruction phrase (the live project asks at its prompt)")
    ap.add_argument("--evidence-dir", help="local rehearsal only, and required there; the live project always uses its own folder")
    a = ap.parse_args(argv)
    sv.RESULTS.clear()
    sv.LINES.clear()
    sv.SECRETS.clear()
    privprobe.PROGRESS = say                        # the probes say what they are doing: minutes of silence invite a Ctrl-C
    say(f"# P4.5 live rollout — phase={a.phase} — {datetime.now().astimezone().isoformat(timespec='seconds')}")
    if a.live_env and not (sys.stdin.isatty() if interactive is None else interactive):
        say("REFUSED: run this in a terminal: every command on the live project is the owner's own, the read-only ones "
            "included; nothing was read and no connection was opened")
        return 2
    fp = (a.expect_server_fingerprint or "").strip().lower()
    try:
        if a.live_env and not a.repo_root:
            raise TargetRefused("--repo-root <your checkout> is required with --live-env: the live files and records are read "
                                "from that checkout's private/ folder, never from where the tools lie")
        root = checked_repo_root(a.repo_root) if a.repo_root else ROOT
        target = resolve_target(a, root)
        live = isinstance(target, lt.LiveTarget)
        if live and a.evidence_dir:
            raise TargetRefused("--evidence-dir belongs to a local rehearsal; the live project's records go to its own folder")
        if not live and not a.evidence_dir:
            raise TargetRefused("a local rehearsal needs its own --evidence-dir, so that it can never mix with the live records")
        why = refusals_before_connecting(a, fp)
        if why:
            raise TargetRefused(why)
    except TargetRefused as e:
        say(f"REFUSED: {e}")
        return 2
    say(f"target: {target.label()}")
    ev = sv.Evidence(Path(a.evidence_dir) if a.evidence_dir else root / lt.LIVE_EVIDENCE_DIR, f"live-{a.phase}")
    stamp = unique_stamp(ev.dir)
    if isinstance(target, lt.LiveTarget):
        say("## pre-connection target verification (nothing has been contacted yet)")
        shown = [check(n, ok, d) for n, ok, d in lt.live_preconnect_checks(target, root)]    # every line printed, then decided
        if a.phase != "connect":
            bound = lt.approved_fingerprint(root)
            shown.append(check("the expected fingerprint is the one the owner bound into the approval (the database itself "
                               "reported it in the passing read-only connect)", bound is not None and bound == fp,
                               f"{(bound or 'not bound yet')[:16]}…"))
        if not all(shown):
            say("REFUSED: the target does not match the owner's approval; no connection was opened")
            ev.data["refused"] = "pre-connection verification failed"
            ev.finish()
            return 2
        ev.data["preconnect"] = [{"check": n, "ok": ok, "detail": d} for n, ok, d in sv.RESULTS]
    phrase = instruction_for(a.phase, a) if a.phase in GATE_PHASES else None

    def confirm() -> bool:
        """The owner's phrase, asked once this run's own checks have passed; they are repeated right after it."""
        if phrase is None:
            return False
        matched, why_not = typed_instruction(target, phrase, a, prompt, interactive)
        ev.data["instruction"] = {"phrase": phrase, "matched": matched, "at": datetime.now(UTC).isoformat(timespec="seconds")}
        if not check(f"the owner's instruction was typed exactly: {phrase}", matched, "" if matched else why_not):
            say("REFUSED: without the owner's instruction nothing is written; nothing was pushed")
            ev.data["refused"] = "the owner's instruction was not typed"
            return False
        return True
    one_transaction = a.phase == "connect"
    armed = arm_signals()
    try:
        with psycopg.connect(target.dsn, autocommit=not one_transaction, application_name=APP_NAME, connect_timeout=15) as conn:
            if one_transaction:
                conn.read_only = True                       # BEGIN READ ONLY: the server itself refuses any write
                try:
                    phase_connect(conn, target, ev, root)
                finally:
                    conn.rollback()
            elif a.phase == "inventory":
                phase_inventory(conn, target, ev, fp, stamp, auth_reader or auth_settings)
            else:
                kind, gate = a.phase.rsplit("-", 1)
                if kind in ("preflight", "migrate"):
                    phase_migrate(conn, target, ev, gate, a, fp, stamp, execute=bool(getattr(a, f"execute_{gate}")),
                                  with_cli=kind == "migrate", confirm=confirm)
                elif kind == "validate":
                    phase_validate(conn, target, ev, gate, a, fp, stamp)
                else:
                    phase_revert(conn, target, ev, gate, a, fp, stamp, execute=bool(getattr(a, f"execute_revert_{gate}")),
                                 confirm=confirm)
    except TargetRefused as e:
        say(f"REFUSED: {e}")
        ev.data["refused"] = str(e)
        if not (ev.data.get("push_started") and ev.data.get("outcome") == "unknown"):
            ev.finish()
            return 2
        check("the run reached its end", False, "refused after a push had started")
    except psycopg.Error as e:
        check("database connection and statements", False, str(e).splitlines()[0][:160] if str(e) else type(e).__name__)
    except BaseException as e:  # noqa: BLE001 - Ctrl-C, a closed terminal, a timeout, any error: the record is still written
        ev.data["interrupted"] = type(e).__name__
        check("the run reached its end", False, f"{type(e).__name__}: {str(e).splitlines()[0][:160]}" if str(e) else type(e).__name__)
    finally:
        disarm_signals(armed)
    unknown = bool(ev.data.get("push_started")) and ev.data.get("outcome") == "unknown"
    if unknown:
        kind, gate = a.phase.rsplit("-", 1)
        say("  " + STOP_UNKNOWN[kind].format(gate=gate))
    out = ev.finish()
    failed = [n for n, ok, _ in sv.RESULTS if not ok]
    say(f"## summary: {len(sv.RESULTS) - len(failed)} passed, {len(failed)} failed" + (f" — {failed}" if failed else ""))
    say(f"evidence: {out}" + (f"; intent record: {ev.data['intent_record']}" if ev.data.get("intent_record") else ""))
    return 3 if unknown else (1 if failed else 0)


if __name__ == "__main__":
    sys.exit(main())
