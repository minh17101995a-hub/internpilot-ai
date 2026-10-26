"""Owner-approved recovery of an interrupted scan work item (scripts/p2_hosted_validate.py --phase recover).

Reproduces the hosted state of 2026-10-26 (item leased with an expired lease, its run still `running`) on the local
PostgreSQL harness and checks: dry run writes nothing; execution is guarded, append-only audited, deletes nothing;
refusals when a worker may still be alive; and validation runs refuse to drain while such an item is claimable.
"""

from __future__ import annotations

import importlib.util
import sys
import uuid
from pathlib import Path

import psycopg
import pytest

REPO = Path(__file__).resolve().parents[3]
D = uuid.UUID("ffffffff-ffff-4fff-8fff-fffffffffff6")


@pytest.fixture()
def v():
    spec = importlib.util.spec_from_file_location(
        "p2_validate_recovery", REPO / "scripts" / "p2_hosted_validate.py"
    )
    assert spec and spec.loader
    m = importlib.util.module_from_spec(spec)
    sys.modules["p2_validate_recovery"] = m
    spec.loader.exec_module(m)
    m.RESULTS.clear()
    m.LINES.clear()
    return m


@pytest.fixture()
def stuck(pg_dsn):
    """An interrupted live scan exactly as found on hosted: leased, attempts=1, lease long expired, run running."""
    with psycopg.connect(pg_dsn, autocommit=True) as c:
        c.execute(
            "insert into auth.users(id,email) values (%s,'f@example.test') on conflict do nothing",
            (D,),
        )
        c.execute("delete from public.app_owner")
        c.execute("insert into public.app_owner(owner_id) values (%s)", (D,))
        wid = c.execute(
            "select public.enqueue_system_work(%s,'scan_manual','{}'::jsonb,'scan_manual:p2-live:20261025T161204Z')",
            (D,),
        ).fetchone()[0]
        c.execute(
            "update public.work_items set status='leased', attempts=1, leased_by='p2-hosted-live-x', "
            "lease_expires_at=now() - interval '9 hours' where id=%s",
            (wid,),
        )
        rid = c.execute(
            "insert into public.agent_runs(owner_id, run_type, status, idempotency_key) values (%s,'scan_manual','running',%s) returning id",
            (D, f"run:{wid}"),
        ).fetchone()[0]
    yield wid, rid
    with psycopg.connect(pg_dsn, autocommit=True) as c:
        c.execute("delete from public.work_items where owner_id=%s", (D,))
        c.execute("delete from public.agent_runs where owner_id=%s", (D,))
        c.execute("alter table public.audit_events disable trigger trg_audit_immutable")
        c.execute("delete from public.audit_events where owner_id=%s", (D,))
        c.execute("alter table public.audit_events enable trigger trg_audit_immutable")
        c.execute("delete from public.app_owner where owner_id=%s", (D,))


def state(dsn, wid, rid):
    with psycopg.connect(dsn, autocommit=True) as c:
        item = c.execute(
            "select status, last_error, finished_at is not null from public.work_items where id=%s",
            (wid,),
        ).fetchone()
        run = c.execute(
            "select status, errors from public.agent_runs where id=%s", (rid,)
        ).fetchone()
        audits = dict(
            c.execute(
                "select event_type, count(*) from public.audit_events where owner_id=%s group by 1",
                (D,),
            ).fetchall()
        )
        counts = c.execute(
            "select (select count(*) from public.work_items where owner_id=%s), (select count(*) from public.agent_runs where owner_id=%s)",
            (D, D),
        ).fetchone()
    return item, run, audits, counts


def test_investigate_is_read_only_and_reports_the_stuck_item(pg_dsn, stuck, v):
    wid, rid = stuck
    before = state(pg_dsn, wid, rid)
    with v.connect(pg_dsn) as conn:
        v.phase_investigate(conn)
    assert state(pg_dsn, wid, rid) == before
    text = "\n".join(v.LINES)
    assert str(wid) in text and "status=leased" in text and "lease_expired_for=" in text
    assert str(rid) in text and "status=running" in text


def test_recover_dry_run_changes_nothing(pg_dsn, stuck, v):
    wid, rid = stuck
    before = state(pg_dsn, wid, rid)
    with v.connect(pg_dsn) as conn:
        v.phase_recover(conn, pg_dsn, str(wid)[:8], approve=False)
    assert state(pg_dsn, wid, rid) == before
    assert any("DRY RUN complete" in line for line in v.LINES)
    assert all(ok for n, ok, _ in v.RESULTS if n.startswith("precondition"))


def test_recover_executes_guarded_transition_with_audit_and_no_deletes(pg_dsn, stuck, v):
    wid, rid = stuck
    with v.connect(pg_dsn) as conn:
        v.phase_recover(conn, pg_dsn, str(wid)[:8], approve=True, expect_runs=[str(rid)])
    (item_status, last_error, finished), (run_status, errors), audits, counts = state(
        pg_dsn, wid, rid
    )
    assert item_status == "dead" and last_error.startswith("INTERRUPTED") and finished
    assert run_status == "failed" and errors[-1]["code"] == "INTERRUPTED"
    assert audits == {"work_item_recovered": 1, "agent_run_marked_failed": 1}
    assert counts == (1, 1), "nothing deleted"
    assert all(ok for _, ok, _ in v.RESULTS)
    # a second recovery attempt is refused (item no longer leased) and changes nothing
    v.RESULTS.clear()
    with v.connect(pg_dsn) as conn:
        v.phase_recover(conn, pg_dsn, str(wid)[:8], approve=True)
    assert state(pg_dsn, wid, rid)[2] == audits
    assert any(
        n == "precondition: item is leased (not terminal)" and not ok for n, ok, _ in v.RESULTS
    )


def test_recover_refuses_while_lease_is_recent(pg_dsn, stuck, v):
    wid, rid = stuck
    with psycopg.connect(pg_dsn, autocommit=True) as c:
        c.execute(
            "update public.work_items set lease_expires_at = now() - interval '30 seconds' where id=%s",
            (wid,),
        )
    before = state(pg_dsn, wid, rid)
    with v.connect(pg_dsn) as conn:
        v.phase_recover(conn, pg_dsn, str(wid)[:8], approve=True)
    assert state(pg_dsn, wid, rid) == before
    assert any("REFUSED" in line for line in v.LINES)


def test_recover_refuses_while_a_worker_session_is_open(pg_dsn, stuck, v):
    wid, rid = stuck
    before = state(pg_dsn, wid, rid)
    with (
        psycopg.connect(pg_dsn, autocommit=True, application_name="internpilot-worker"),
        v.connect(pg_dsn) as conn,
    ):
        v.phase_recover(conn, pg_dsn, str(wid)[:8], approve=True)
    assert state(pg_dsn, wid, rid) == before
    assert any(
        n == "precondition: no worker database session is open" and not ok for n, ok, _ in v.RESULTS
    )


def test_recover_refuses_while_scan_lock_is_held(pg_dsn, stuck, v):
    wid, rid = stuck
    before = state(pg_dsn, wid, rid)
    with psycopg.connect(pg_dsn, autocommit=True) as holder:
        holder.execute(
            "select pg_advisory_lock(hashtextextended(%s, 0))", (v.SCAN_LOCK_NS + str(D),)
        )
        with v.connect(pg_dsn) as conn:
            v.phase_recover(conn, pg_dsn, str(wid)[:8], approve=True)
    assert state(pg_dsn, wid, rid) == before


def test_recover_refuses_unknown_prefix(pg_dsn, stuck, v):
    with v.connect(pg_dsn) as conn:
        v.phase_recover(conn, pg_dsn, "00000000", approve=True)
    assert any(
        n == "work item prefix matches exactly one item" and not ok for n, ok, _ in v.RESULTS
    )


@pytest.mark.parametrize("bad", ["FULL_WORK_ITEM_UUID", "________", "%", "051cd0d1%", "short"])
def test_recover_rejects_placeholders_and_sql_wildcards(pg_dsn, stuck, v, bad):
    """'_' and '%' are LIKE wildcards: a placeholder such as FULL_WORK_ITEM_UUID must never match a real item."""
    wid, rid = stuck
    before = state(pg_dsn, wid, rid)
    with v.connect(pg_dsn) as conn:
        v.phase_recover(conn, pg_dsn, bad, approve=True)
    assert state(pg_dsn, wid, rid) == before
    assert any(n.startswith("work item id prefix is 8–36 hex") and not ok for n, ok, _ in v.RESULTS)


def test_recover_accepts_the_full_uuid(pg_dsn, stuck, v):
    wid, _rid = stuck
    with v.connect(pg_dsn) as conn:
        v.phase_recover(conn, pg_dsn, str(wid), approve=False)
    assert any("DRY RUN complete" in line for line in v.LINES)


def test_validation_refuses_to_drain_while_another_item_is_claimable(pg_dsn, stuck, v, monkeypatch):
    started = []
    monkeypatch.setattr(
        v, "run_worker", lambda *a, **k: started.append(1) or (0, "exited", "", Path("x"))
    )
    with v.connect(pg_dsn) as conn:
        _wid, run = v.enqueue_and_drain(conn, D, "scan_manual:p2-hosted:guard", "guard", {}, pg_dsn)
    assert started == [] and run is None
    assert any(n.startswith("no other claimable work items") and not ok for n, ok, _ in v.RESULTS)


# ---- execution is bound to the owner-approved run id ------------------------------------------------------------
def test_execute_requires_expect_run(pg_dsn, stuck, v):
    wid, rid = stuck
    before = state(pg_dsn, wid, rid)
    with v.connect(pg_dsn) as conn:
        v.phase_recover(conn, pg_dsn, str(wid), approve=True)
    assert state(pg_dsn, wid, rid) == before
    assert any(
        n == "precondition: --expect-run names the approved run(s)" and not ok
        for n, ok, _ in v.RESULTS
    )


def test_execute_refuses_when_unfinished_runs_differ_from_approval(pg_dsn, stuck, v):
    wid, rid = stuck
    with psycopg.connect(
        pg_dsn, autocommit=True
    ) as c:  # a second unfinished run appeared after approval
        c.execute(
            "insert into public.agent_runs(owner_id, run_type, status, idempotency_key) values (%s,'scan_manual','running',%s)",
            (D, f"run:{wid}:a2"),
        )
    before = state(pg_dsn, wid, rid)
    with v.connect(pg_dsn) as conn:
        v.phase_recover(conn, pg_dsn, str(wid), approve=True, expect_runs=[str(rid)])
    assert state(pg_dsn, wid, rid) == before
    assert any(
        n == "precondition: unfinished runs are exactly the approved run(s)" and not ok
        for n, ok, _ in v.RESULTS
    )


def test_execute_refuses_wrong_run_id(pg_dsn, stuck, v):
    wid, rid = stuck
    before = state(pg_dsn, wid, rid)
    with v.connect(pg_dsn) as conn:
        v.phase_recover(conn, pg_dsn, str(wid), approve=True, expect_runs=[str(uuid.uuid4())])
    assert state(pg_dsn, wid, rid) == before


def test_investigate_shows_a_recovered_item_its_run_and_audit_events(pg_dsn, stuck, v):
    wid, rid = stuck
    with v.connect(pg_dsn) as conn:
        v.phase_recover(conn, pg_dsn, str(wid), approve=True, expect_runs=[str(rid)])
    v.LINES.clear()
    before = state(pg_dsn, wid, rid)
    with v.connect(pg_dsn) as conn:
        v.phase_investigate(conn, str(wid))
    assert state(pg_dsn, wid, rid) == before, "read-only"
    text = "\n".join(v.LINES)
    assert f"work_item {wid}" in text and "status=dead" in text and "INTERRUPTED" in text
    assert f"agent_run {rid}" in text and "status=failed" in text
    assert "work_item_recovered" in text and "agent_run_marked_failed" in text


def test_investigate_item_view_rejects_partial_ids(pg_dsn, stuck, v):
    with v.connect(pg_dsn) as conn:
        v.phase_investigate(conn, "051cd0d1")
    assert any(n == "work item id is a full UUID" and not ok for n, ok, _ in v.RESULTS)
