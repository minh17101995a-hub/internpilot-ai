"""P4.5, before L6 (docs/v2/34, section 9): the privilege probe records what happened. Offline, with a fake connection.

- Only the server's answer to a statement counts. An error without a SQLSTATE (the client's own), or one about the
  connection, the server's resources, a cancel or a shutdown, is raised and never read as "allowed".
- A stop (Ctrl-C, a closing terminal, a lost connection) leaves the probe as that exception: a failing ROLLBACK TO
  SAVEPOINT in the clean-up never replaces it. Without an exception in flight, a failing clean-up is raised as before.
- With PROGRESS set, the probe says what it is doing, per role and kind of object."""

import psycopg
import pytest
from psycopg import errors, sql

from internpilot import privprobe

BUSY = "sending query failed: another command is already in progress"


class _Rows:
    def __init__(self, rows):
        self.rows = rows

    def fetchall(self):
        return self.rows

    def fetchone(self):
        return self.rows[0] if self.rows else None


class _Conn:
    """Answers the probe's statements. `statement` raises for the probed statement, `rollback` for the clean-up,
    `relations` for the catalogue read that starts a read-only probe."""

    def __init__(self, statement=None, rollback=None, relations=None):
        self.statement, self.rollback, self.relations = statement, rollback, relations
        self.log: list[str] = []

    def execute(self, query, params=None):
        text = query if isinstance(query, str) else query.as_string(None)
        self.log.append(text)
        if text.startswith("rollback to savepoint"):
            if self.rollback is not None:
                raise self.rollback
            return _Rows([])
        if text.startswith(("savepoint", "release savepoint", "set local role")):
            return _Rows([])
        if text.startswith("select pg_has_role"):
            return _Rows([(True,)])
        if "relkind in ('r','p','v')" in text:
            if self.relations is not None:
                raise self.relations
            return _Rows([("jobs", "r")])
        if text.startswith("select attname"):
            return _Rows([("id",)])
        if "relkind = 'S'" in text:
            return _Rows([("jobs_id_seq",)])
        if text.startswith("select has_any_column_privilege"):
            return _Rows([(False,)])
        if text.startswith("explain") and self.statement is not None:
            raise self.statement
        return _Rows([])


def _ask(conn):
    return privprobe._Session(conn, "authenticated").allowed(
        sql.SQL("explain select * from {}").format(sql.Identifier("public", "jobs")), own="jobs", label="SELECT on jobs")


@pytest.mark.parametrize("error", [
    psycopg.OperationalError("consuming input failed: server closed the connection unexpectedly"),   # no SQLSTATE
    errors.AdminShutdown("terminating connection due to administrator command"),                   # 57P01
    errors.QueryCanceled("canceling statement due to user request"),                               # 57014
    errors.ConnectionFailure("connection failure"),                                                # 08006
    errors.OutOfMemory("out of memory"),                                                           # 53200
    errors.InternalError_("cache lookup failed"),                                                  # XX000
], ids=["client-side", "admin-shutdown", "query-canceled", "connection-failure", "out-of-memory", "internal-error"])
def test_an_error_that_is_not_the_servers_answer_is_raised_never_counted_as_allowed(error):
    conn = _Conn(statement=error)
    with pytest.raises(type(error)):
        _ask(conn)
    assert conn.log[-2:] == ["rollback to savepoint gc3_try", "release savepoint gc3_try"], "the savepoint is still rolled back"


def test_the_servers_answers_are_read_as_before():
    refused = privprobe._Session(_Conn(statement=errors.InsufficientPrivilege("permission denied for table jobs")), "anon")
    assert refused.allowed(sql.SQL("explain select * from jobs"), own="jobs") is False
    assert refused.refusals == ["permission denied for table jobs"]
    past = _Conn(statement=errors.NotNullViolation('null value in column "id" violates not-null constraint'))
    assert _ask(past) is True, "an error after the privilege check still means the privilege was there"
    with pytest.raises(errors.UndefinedTable):            # the probe itself wrong: raised, as before
        _ask(_Conn(statement=errors.UndefinedTable('relation "jobs" does not exist')))
    assert _ask(_Conn()) is True


@pytest.mark.parametrize("stop", [KeyboardInterrupt(), psycopg.OperationalError("SSL SYSCALL error: EOF detected"),
                                  errors.AdminShutdown("terminating connection due to administrator command")],
                         ids=["ctrl-c", "client-side-connection-error", "admin-shutdown"])
def test_a_stop_is_not_replaced_by_a_failing_clean_up(stop):
    conn = _Conn(statement=stop, rollback=psycopg.OperationalError(BUSY))
    with pytest.raises(type(stop)) as raised:
        _ask(conn)
    assert raised.value is stop, "the exception that stopped the probe is the one the caller sees"


def test_without_an_exception_in_flight_a_failing_clean_up_is_raised():
    with pytest.raises(psycopg.OperationalError, match="another command is already in progress"):
        _ask(_Conn(rollback=psycopg.OperationalError(BUSY)))


@pytest.mark.parametrize("stop", [KeyboardInterrupt(), psycopg.OperationalError("the connection is lost")],
                         ids=["ctrl-c", "connection-lost"])
def test_the_outer_clean_up_of_a_read_only_probe_never_replaces_a_stop(stop):
    conn = _Conn(relations=stop, rollback=psycopg.OperationalError(BUSY))
    with pytest.raises(type(stop)) as raised:
        privprobe.probe(conn, "authenticated", read_only=True)
    assert raised.value is stop
    assert "rollback to savepoint gc3_probe_all" in conn.log


def test_progress_lines_per_role_and_kind_of_object_only_when_asked(monkeypatch):
    seen: list[str] = []
    out = privprobe.probe(_Conn(), "authenticated", read_only=True)
    assert out["tables"] == {"jobs": ["DELETE", "INSERT", "SELECT", "UPDATE"]}
    monkeypatch.setattr(privprobe, "PROGRESS", seen.append)
    privprobe.probe(_Conn(), "authenticated", read_only=True)
    assert seen == ["  probing as authenticated, read-only: 1 tables and views",
                    "  probing as authenticated, read-only: 1 sequences"]
