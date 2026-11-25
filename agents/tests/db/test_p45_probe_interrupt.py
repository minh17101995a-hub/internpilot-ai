"""P4.5, before L6 (docs/v2/34, section 9): a stopped probe is recorded as what stopped it. A local cluster only.

The tool's own probe (staging_validate.readonly_probe_checks, on internpilot.privprobe) runs in a child process, inside
the same except clauses as live_rollout.main, against a throwaway database of this cluster with enough tables to take a
moment. It is stopped while it runs:
- one Ctrl-C;
- two Ctrl-C half a millisecond apart;
- two Ctrl-C while the cancel request takes 2 s, as it may through a remote pooler;
- the server ending the session.

Before the fix, the first, second and third gave "another command is already in progress" in the record (docs/v2/32,
section 17.4: the experiment of 25 Nov). Now a Ctrl-C reads "interrupted", and a lost session reads its own error."""

import signal
import subprocess
import sys
import time
import uuid
from pathlib import Path

import psycopg
import pytest
from psycopg import sql

REPO = Path(__file__).resolve().parents[3]
TABLES = 700
APP = "probe-interrupt-test"
BUSY = "another command is already in progress"

CHILD = r'''
import sys, time
sys.path.insert(0, sys.argv[2] + "/scripts"); sys.path.insert(0, sys.argv[2] + "/agents/src")
import psycopg
import staging_validate as sv
if sys.argv[3] == "slow-cancel":                    # the cancel request takes 2 s, as a remote pooler may
    real = psycopg.Connection._try_cancel
    def slow(self, *a, **k):
        time.sleep(2.0)
        return real(self, *a, **k)
    psycopg.Connection._try_cancel = slow
class Ev:
    data = {}
try:
    with psycopg.connect(sys.argv[1], autocommit=True, application_name=sys.argv[4]) as conn:
        print("CHILD probing", flush=True)
        sv.readonly_probe_checks(conn, Ev(), "authorization", target=None)
    print("RESULT the probe completed", flush=True)
except psycopg.Error as e:                            # as live_rollout.main records it
    print("RESULT database connection and statements: " + (str(e).splitlines()[0][:160] if str(e) else type(e).__name__), flush=True)
except BaseException as e:
    print("RESULT interrupted: " + type(e).__name__, flush=True)
'''


@pytest.fixture(scope="module")
def probe_db(pg_dsn):
    if "dbname=internpilot_test" not in pg_dsn:
        pytest.skip("a local cluster only: this test creates and drops its own database")
    name = f"probe_interrupt_{uuid.uuid4().hex[:8]}"
    admin = pg_dsn.replace("dbname=internpilot_test", "dbname=postgres")
    with psycopg.connect(admin, autocommit=True) as c:
        c.execute(sql.SQL("create database {}").format(sql.Identifier(name)))
    dsn = pg_dsn.replace("dbname=internpilot_test", f"dbname={name}")
    try:
        with psycopg.connect(dsn, autocommit=True) as c:
            c.execute(";".join(f"create table public.t{i} (id int primary key, a text, b int)" for i in range(TABLES)))
            c.execute("grant usage on schema public to anon, authenticated, service_role")
            c.execute("grant all on all tables in schema public to anon, authenticated, service_role")
        yield dsn, admin
    finally:
        with psycopg.connect(admin, autocommit=True) as c:
            c.execute(sql.SQL("drop database {} with (force)").format(sql.Identifier(name)))


def _stopped(dsn, mode, action):
    p = subprocess.Popen([sys.executable, "-I", "-B", "-c", CHILD, dsn, str(REPO), mode, APP],
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    first = p.stdout.readline()                         # "CHILD probing": the probe starts now
    time.sleep(0.6)
    action(p)
    out, _ = p.communicate(timeout=120)
    return next((line for line in (first + out).splitlines() if line.startswith("RESULT")), "RESULT (none)")


def _ctrl_c_twice(gap):
    def act(p):
        p.send_signal(signal.SIGINT)
        time.sleep(gap)
        p.send_signal(signal.SIGINT)
    return act


@pytest.mark.parametrize(("mode", "action"), [
    ("plain", lambda p: p.send_signal(signal.SIGINT)),
    ("plain", _ctrl_c_twice(0.0005)),
    ("slow-cancel", _ctrl_c_twice(1.0)),
], ids=["one-ctrl-c", "two-ctrl-c-0.5ms", "two-ctrl-c-slow-cancel"])
def test_a_ctrl_c_during_the_probe_is_recorded_as_interrupted(probe_db, mode, action):
    result = _stopped(probe_db[0], mode, action)
    assert result != "RESULT the probe completed", "the probe ended before the stop: make it longer (TABLES)"
    assert result == "RESULT interrupted: KeyboardInterrupt", result


def test_a_session_the_server_ends_is_recorded_as_its_own_error(probe_db):
    dsn, admin = probe_db

    def terminate(_p):
        with psycopg.connect(admin, autocommit=True) as c:
            c.execute("select pg_terminate_backend(pid) from pg_stat_activity where application_name = %s", (APP,))

    result = _stopped(dsn, "plain", terminate)
    assert result != "RESULT the probe completed", "the probe ended before the stop: make it longer (TABLES)"
    assert result.startswith("RESULT database connection and statements: ") and BUSY not in result, result
