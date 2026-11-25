"""Local PostgreSQL harness: starts a throwaway cluster, stubs Supabase schemas, applies supabase/migrations in order.

Skips the whole module when no PostgreSQL binaries are found. This approximates Supabase; the hosted
validation in docs/PHASE_ACCEPTANCE.md (P1-03..P1-06) is still required.
"""

from __future__ import annotations

import glob
import os
import re
import shutil
import socket
import subprocess
import tempfile
import uuid
from pathlib import Path

import psycopg
import psycopg.sql
import pytest

REPO = Path(__file__).resolve().parents[3]
MIGRATIONS = sorted((REPO / "supabase" / "migrations").glob("*.sql"))
STUB = Path(__file__).parent / "stubs" / "supabase_stub.sql"


MIN_PG_MAJOR = 15  # hosted Supabase runs PostgreSQL 17; `create view ... with (security_invoker)` needs >= 15
PG_BIN_GLOBS = (
    "/opt/homebrew/opt/postgresql@*/bin",       # Homebrew (Apple Silicon), versioned kegs
    "/opt/homebrew/opt/postgresql/bin",
    "/usr/local/opt/postgresql@*/bin",          # Homebrew (Intel)
    "/usr/local/opt/postgresql/bin",
    "/Applications/Postgres.app/Contents/Versions/*/bin",
    "/Library/PostgreSQL/*/bin",                # EDB installer
    "/usr/lib/postgresql/*/bin",                # Debian/Ubuntu
    "/usr/pgsql-*/bin",                         # RHEL
)


def _pg_major(bin_dir: Path) -> int | None:
    """Major version reported by the binaries themselves (never inferred from the path or from psycopg/pg_config)."""
    try:
        out = subprocess.run([str(bin_dir / "pg_ctl"), "--version"], capture_output=True, text=True, timeout=10, check=True).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    m = re.search(r"\(PostgreSQL\)\s+(\d+)", out)
    return int(m.group(1)) if m else None


def _pg_candidates() -> list[tuple[int, Path]]:
    """Every installed server (version, bin dir), newest first. INTERNPILOT_PG_BIN pins one explicitly."""
    dirs: list[Path] = []
    pinned = os.environ.get("INTERNPILOT_PG_BIN")
    if pinned:
        dirs.append(Path(pinned))
    for name in ("pg_ctl", "initdb"):
        p = shutil.which(name)
        if p:
            dirs.append(Path(p).resolve().parent)
    for g in PG_BIN_GLOBS:
        dirs.extend(Path(c) for c in glob.glob(g))
    seen: set[Path] = set()
    found: list[tuple[int, Path]] = []
    for d in dirs:
        if d in seen or not (d / "initdb").exists() or not (d / "pg_ctl").exists():
            continue
        seen.add(d)
        major = _pg_major(d)
        if major is not None:
            found.append((major, d))
    if pinned:
        return [c for c in found if c[1] == Path(pinned)] or found
    return sorted(found, key=lambda c: c[0], reverse=True)


def _find_pg_bin() -> Path | None:
    """Newest installed PostgreSQL >= MIN_PG_MAJOR. Older servers are reported, not used: a 'first on PATH' choice
    once picked an older server and failed on `security_invoker` while PostgreSQL 16 was installed alongside."""
    cands = _pg_candidates()
    ok = [c for c in cands if c[0] >= MIN_PG_MAJOR]
    if ok:
        return ok[0][1]
    if cands:
        pytest.skip(
            f"no PostgreSQL >= {MIN_PG_MAJOR} found; installed servers: "
            + ", ".join(f"{v} at {d}" for v, d in cands)
            + " (install e.g. `brew install postgresql@16`, or set INTERNPILOT_PG_BIN)"
        )
    return None


HARNESS_INFO: dict[str, str] = {}


def pytest_terminal_summary(terminalreporter, exitstatus, config):  # noqa: ARG001 - pytest hook signature
    """Always show which PostgreSQL server ran the DB tests, even under -q (the fixture's print is captured otherwise)."""
    if HARNESS_INFO.get("line"):
        terminalreporter.write_line(HARNESS_INFO["line"])
    elif not (os.environ.get("INTERNPILOT_STAGING_ENV") or os.environ.get("INTERNPILOT_HOSTED_DSN")):
        terminalreporter.write_line("[internpilot pg harness] no local PostgreSQL cluster was started (DB tests skipped or not selected)")


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="session")
def pg_dsn(request):
    target = getattr(request.config, "_internpilot_staging_target", None)  # resolved (or refused) at session start
    if target is not None:
        # Hosted mode: only the approved disposable staging project, recognised by its marker on the database itself.
        # Migrations were applied by the Supabase CLI; every test still runs in a rolled-back transaction.
        from internpilot.targets import (
            TargetRefused,
            assert_connected_as,
            verify_staging_connection,
        )

        with psycopg.connect(target.dsn, autocommit=True) as c:
            try:
                assert_connected_as(c, target)
                verify_staging_connection(c, target, expect="marked")
            except TargetRefused as e:
                pytest.exit(f"REFUSED: {e}", returncode=4)
        HARNESS_INFO["line"] = f"[internpilot pg harness] hosted staging mode: {target.label()}"
        yield target.dsn
        return
    pg_bin = _find_pg_bin()
    if pg_bin is None:
        pytest.skip("no PostgreSQL binaries found (initdb/pg_ctl)")
    tmp = Path(tempfile.mkdtemp(prefix="internpilot-pg-"))
    data = tmp / "data"
    port = _free_port()
    subprocess.run(
        [str(pg_bin / "initdb"), "-D", str(data), "-U", "postgres", "--auth=trust", "-E", "UTF8"],
        check=True,
        capture_output=True,
    )
    subprocess.run(
        [
            str(pg_bin / "pg_ctl"),
            "-D",
            str(data),
            "-l",
            str(tmp / "server.log"),
            "-o",
            f"-p {port} -c listen_addresses=127.0.0.1 -c unix_socket_directories=''",
            "-w",
            "start",
        ],
        check=True,
        capture_output=True,
    )
    admin = f"host=127.0.0.1 port={port} user=postgres dbname=postgres"
    try:
        with psycopg.connect(admin, autocommit=True) as c:
            c.execute("create database internpilot_test")
        dsn = f"host=127.0.0.1 port={port} user=postgres dbname=internpilot_test"
        with psycopg.connect(dsn, autocommit=True) as c:
            ver = c.execute("select current_setting('server_version'), current_setting('server_version_num')::int").fetchone()
            HARNESS_INFO["line"] = f"[internpilot pg harness] binaries {pg_bin} → server {ver[0]}"
            print("\n" + HARNESS_INFO["line"])  # visible with -s; also reported in the terminal summary without -s
            assert ver[1] >= MIN_PG_MAJOR * 10000, f"test server {ver[0]} is older than PostgreSQL {MIN_PG_MAJOR}"
            # P4.4 G-C0: INTERNPILOT_STUB_PROFILE=2026 reproduces a 2026 Supabase project (API roles get only
            # TRUNCATE/REFERENCES/TRIGGER/MAINTAIN on new tables); INTERNPILOT_AFTER_MIGRATIONS applies extra SQL files
            # (e.g. the least-privilege proposal) after 001-006. Defaults: the legacy profile, nothing extra.
            profile = os.environ.get("INTERNPILOT_STUB_PROFILE", "legacy")
            from internpilot.rehearsal import stub_sql

            c.execute(stub_sql(profile, ver[1]) if profile != "legacy" else STUB.read_text())
            for m in MIGRATIONS:
                c.execute(m.read_text())
            for extra in filter(None, os.environ.get("INTERNPILOT_AFTER_MIGRATIONS", "").split(os.pathsep)):
                c.execute((REPO / extra).read_text())
            HARNESS_INFO["line"] += f" · stub profile {profile}" + (f" · after: {os.environ['INTERNPILOT_AFTER_MIGRATIONS']}"
                                                                    if os.environ.get("INTERNPILOT_AFTER_MIGRATIONS") else "")
        yield dsn
    finally:
        subprocess.run(
            [str(pg_bin / "pg_ctl"), "-D", str(data), "-w", "-m", "immediate", "stop"],
            check=False,
            capture_output=True,
        )
        shutil.rmtree(tmp, ignore_errors=True)


@pytest.fixture()
def db(pg_dsn):
    """One transaction per test, rolled back at the end, so tests never see each other's rows."""
    with psycopg.connect(pg_dsn, autocommit=False) as conn:
        yield conn
        conn.rollback()


class Actors:
    """Two authenticated identities (A = configured owner, B = stranger) plus helpers."""

    def __init__(self, conn: psycopg.Connection):
        self.conn = conn
        self.A = uuid.UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa1")
        self.B = uuid.UUID("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbb2")
        conn.execute(
            "insert into auth.users(id,email) values (%s,'a@example.test'),(%s,'b@example.test')",
            (self.A, self.B),
        )
        conn.execute("insert into public.app_owner(owner_id) values (%s)", (self.A,))

    def as_user(self, user: uuid.UUID | None):
        """Switch to the `authenticated` role with the given JWT subject (None = anon)."""
        if user is None:
            self.conn.execute("set local role anon")
            self.conn.execute("select set_config('request.jwt.claim.sub', '', true)")
        else:
            self.conn.execute("set local role authenticated")
            self.conn.execute("select set_config('request.jwt.claim.sub', %s, true)", (str(user),))

    def as_service(self):
        self.conn.execute("set local role service_role")
        self.conn.execute("select set_config('request.jwt.claim.sub', '', true)")

    def as_superuser(self):
        self.conn.execute("reset role")

    def peek(self, sql, params=None):
        """Read one row as the table owner, then return to the current role (the JWT claim is a transaction setting
        and survives). For assertions on tables the browser role cannot read under least privilege (proposal 009):
        application_packages, applications and approvals are written by owner functions and never read by the web."""
        role = self.conn.execute("select current_user").fetchone()[0]
        self.conn.execute("reset role")
        try:
            return self.conn.execute(sql, params).fetchone()
        finally:
            self.conn.execute(psycopg.sql.SQL("set local role {}").format(psycopg.sql.Identifier(role)))


@pytest.fixture()
def actors(db):
    return Actors(db)


def expect_error(conn, sql, params=None, contains: str | None = None):
    """Run sql inside a savepoint and assert it raises; return the error message."""
    conn.execute("savepoint sp")
    try:
        conn.execute(sql, params)
    except psycopg.Error as e:
        msg = str(e)
        conn.execute("rollback to savepoint sp")
        if contains is not None:
            assert contains in msg, f"expected {contains!r} in error, got: {msg}"
        return msg
    conn.execute("release savepoint sp")
    raise AssertionError(f"expected an error from: {sql}")
