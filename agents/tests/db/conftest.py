"""Local PostgreSQL harness: starts a throwaway cluster, stubs Supabase schemas, applies supabase/migrations in order.

Skips the whole module when no PostgreSQL binaries are found. This approximates Supabase; the hosted
validation in docs/PHASE_ACCEPTANCE.md (P1-03..P1-06) is still required.
"""

from __future__ import annotations

import glob
import os
import shutil
import socket
import subprocess
import tempfile
import uuid
from pathlib import Path

import psycopg
import pytest

REPO = Path(__file__).resolve().parents[3]
MIGRATIONS = sorted((REPO / "supabase" / "migrations").glob("*.sql"))
STUB = Path(__file__).parent / "stubs" / "supabase_stub.sql"


def _find_pg_bin() -> Path | None:
    for name in ("initdb", "pg_ctl"):
        p = shutil.which(name)
        if p:
            return Path(p).parent
    candidates = (
        glob.glob("/Library/PostgreSQL/*/bin")
        + glob.glob("/opt/homebrew/opt/postgresql*/bin")
        + glob.glob("/usr/lib/postgresql/*/bin")
    )
    for c in sorted(candidates, reverse=True):
        if (Path(c) / "initdb").exists():
            return Path(c)
    return None


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="session")
def pg_dsn():
    hosted = os.environ.get("INTERNPILOT_HOSTED_DSN")
    if hosted:
        # Hosted mode: migrations were applied by the Supabase CLI; every test still runs in a rolled-back transaction.
        yield hosted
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
            c.execute(STUB.read_text())
            for m in MIGRATIONS:
                c.execute(m.read_text())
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
