"""Owner review path through the database: a dry-run store replayed into proposal 007 (local PostgreSQL only).

The replay goes through pipeline_transition(), so the database re-checks every state change. Then the owner, through
row-level security, sees the review queue, opens a posting (an event, never a state change), rejects one role and
confirms a submission for another. Synthetic candidate and postings; nothing leaves the throwaway cluster.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import psycopg
import pytest

import internpilot.pipeline.run as run_module
from internpilot.notify import DryRunSender
from internpilot.pipeline.db_sync import NotLocalDatabase, assert_local, sync_store
from internpilot.pipeline.run import DiscoveredPosting, Store, run_daily

REPO = Path(__file__).resolve().parents[3]
P007 = REPO / "db" / "proposals" / "007_internpilot2_pipeline.proposed.sql"
O = uuid.UUID("abababab-1111-4111-8111-abababababab")
STRANGER = uuid.UUID("cdcdcdcd-2222-4222-8222-cdcdcdcdcdcd")
NOW = datetime(2026, 11, 19, 1, 0, tzinfo=UTC)


@pytest.fixture()
def conn(pg_dsn):
    with psycopg.connect(pg_dsn, autocommit=False) as c:
        c.execute("insert into auth.users(id,email) values (%s,'o@example.test'),(%s,'s@example.test') on conflict do nothing", (O, STRANGER))
        c.execute("delete from public.app_owner")
        c.execute("insert into public.app_owner(owner_id) values (%s)", (O,))
        c.execute(P007.read_text())
        yield c
        c.rollback()


def fake_tailor(registry, target, out_dir, stub, version, now, **kw):  # type: ignore[no-untyped-def]
    qa = SimpleNamespace(status="passed", errors=(), sha256=lambda: "c" * 64)
    return SimpleNamespace(pdf_path=out_dir / f"{stub}_v{version}.pdf", docx_path=out_dir / f"{stub}_v{version}.docx",
                           cv_sha256=hashlib.sha256(target.job_key.encode()).hexdigest(), docx_sha256="d" * 64, qa=qa,
                           template_id="ats-a4-v1", registry_sha256="e" * 64, jd_snapshot_sha256=target.jd_snapshot_sha256,
                           created_at=now.isoformat(), notify_allowed=True)


@pytest.fixture()
def store(tmp_path, v2_profile, v2_registry, v2_cases, monkeypatch) -> Store:
    monkeypatch.setattr(run_module, "tools_ready", lambda: True)
    monkeypatch.setattr(run_module, "tailor_cv", fake_tailor)
    ids = ("product_intern_intake_unknown", "digital_marketing_end_after_availability", "product_data_analyst_mandarin_sql")
    posts = [DiscoveredPosting(employer=v2_cases[i]["posting"]["employer"], title=v2_cases[i]["posting"]["title"],
                               url=v2_cases[i]["posting"]["url"], location="Singapore", location_signal="singapore",
                               description=v2_cases[i]["posting"]["description"]) for i in ids]
    s = Store()
    run_daily(posts, profile=v2_profile, registry=v2_registry, store=s, now=NOW, local_date="2026-11-19", cv_dir=tmp_path / "cv",
              sender=DryRunSender(tmp_path / "outbox"), owner_ref="owner-1", app_base_url="https://internpilot.example")
    return s


def as_owner(c, user=O):
    c.execute("set local role authenticated")
    c.execute("select set_config('request.jwt.claim.sub', %s, true)", (str(user),))


def as_service(c):
    c.execute("reset role")
    c.execute("select set_config('request.jwt.claim.sub', '', true)")


def states(c) -> dict[str, str]:
    return dict(c.execute("select j.canonical_key, p.state from public.opportunity_pipeline p join public.jobs j on j.id = p.job_id").fetchall())


def test_replay_is_accepted_by_the_database_and_is_idempotent(conn, store) -> None:
    first = sync_store(conn, store)
    assert states(conn) == {k: o.state for k, o in store.opportunities.items()}
    assert set(states(conn).values()) == {"READY_FOR_OWNER_REVIEW", "NEEDS_CONFIRMATION", "INELIGIBLE"}
    assert first.jobs == 3 and first.registered == 3 and first.transitions_applied > 0 and first.transitions_already_present == 0
    db_events = conn.execute("select count(*) from public.opportunity_events where event_type='state_changed'").fetchone()[0]
    assert db_events == sum(1 for e in store.events if e["event_type"] == "state_changed") == first.transitions_applied
    again = sync_store(conn, store)
    assert (again.registered, again.transitions_applied, again.snapshots, again.notifications, again.attempts) == (0, 0, 0, 0, 0)
    assert again.transitions_already_present == first.transitions_applied
    ready_key = next(k for k, o in store.opportunities.items() if o.state == "READY_FOR_OWNER_REVIEW")
    cv = store.opportunities[ready_key].resume_versions[0]
    payload = conn.execute("select e.payload from public.opportunity_events e join public.jobs j on j.id = e.job_id"
                           " where j.canonical_key=%s and e.to_state='READY_FOR_OWNER_REVIEW'", (ready_key,)).fetchone()[0]
    assert payload == {"resume_version": cv["version"], "cv_sha256": cv["cv_sha256"]}        # same version and hash end to end
    kinds = sorted(r[0] for r in conn.execute("select kind from public.notifications"))
    assert kinds == ["cv_ready", "daily_digest"]
    assert conn.execute("select count(*) from public.notification_attempts where outcome='sent' and delivery_mode='dry_run'").fetchone()[0] == 2
    assert conn.execute("select count(*) from public.job_snapshots").fetchone()[0] == 3


def test_owner_sees_the_queue_and_decides_and_a_link_click_changes_nothing(conn, store) -> None:
    sync_store(conn, store)
    keys = {o.state: k for k, o in store.opportunities.items()}
    job = dict(conn.execute("select canonical_key, id from public.jobs").fetchall())
    ready, blocked = job[keys["READY_FOR_OWNER_REVIEW"]], job[keys["NEEDS_CONFIRMATION"]]
    cv = store.opportunities[keys["READY_FOR_OWNER_REVIEW"]].resume_versions[0]
    conn.execute("savepoint stranger")
    as_owner(conn, STRANGER)                                              # another signed-in user cannot decide for the owner
    assert conn.execute("select count(*) from public.opportunity_pipeline").fetchone()[0] == 0
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        conn.execute("select public.pipeline_transition(%s,'REJECTED_BY_OWNER',%s::jsonb,%s)", (blocked, json.dumps({"reason": "not my role"}), "k" * 20))
    conn.execute("rollback to savepoint stranger")
    as_owner(conn)
    queue = conn.execute("select state, count(*) from public.opportunity_pipeline group by state order by state").fetchall()
    assert dict(queue) == {"INELIGIBLE": 1, "NEEDS_CONFIRMATION": 1, "READY_FOR_OWNER_REVIEW": 1}
    conn.execute("select public.pipeline_event(%s,'apply_link_opened','{}'::jsonb,%s)", (ready, "apply-link-opened-0001"))
    assert conn.execute("select state from public.opportunity_pipeline where job_id=%s", (ready,)).fetchone()[0] == "READY_FOR_OWNER_REVIEW"
    conn.execute("select public.pipeline_transition(%s,'REJECTED_BY_OWNER',%s::jsonb,%s)",
                 (blocked, json.dumps({"reason": "the end date does not work for me"}), "owner-reject-000000001"))
    conn.execute("select public.pipeline_transition(%s,'OWNER_REVIEWED',%s::jsonb,%s)",
                 (ready, json.dumps({"resume_version": cv["version"], "cv_sha256": cv["cv_sha256"]}), "owner-reviewed-0000001"))
    conn.execute("savepoint s1")
    with pytest.raises(psycopg.errors.InsufficientPrivilege, match="SUBMISSION_NOT_CONFIRMED"):
        conn.execute("select public.pipeline_transition(%s,'SUBMITTED_USER_CONFIRMED',%s::jsonb,%s)",
                     (ready, json.dumps({"owner_statement": "opened the posting", "confirmed_at": "2026-11-20", "trigger": "apply_link_opened"}), "bad-confirm-000000001"))
    conn.execute("rollback to savepoint s1")
    conn.execute("select public.pipeline_transition(%s,'SUBMITTED_USER_CONFIRMED',%s::jsonb,%s)",
                 (ready, json.dumps({"owner_statement": "I submitted it myself on the employer site", "confirmed_at": "2026-11-20"}), "owner-submit-000000001"))
    final = dict(conn.execute("select job_id, state from public.opportunity_pipeline").fetchall())
    assert final[ready] == "SUBMITTED_USER_CONFIRMED" and final[blocked] == "REJECTED_BY_OWNER"
    actors = conn.execute("select actor, count(*) from public.opportunity_events where to_state in ('REJECTED_BY_OWNER','OWNER_REVIEWED','SUBMITTED_USER_CONFIRMED') group by actor").fetchall()
    assert actors == [("owner", 3)]
    as_service(conn)
    again = sync_store(conn, store)                                        # a later replay never undoes the owner's decisions
    assert again.transitions_applied == 0 and dict(conn.execute("select job_id, state from public.opportunity_pipeline").fetchall()) == final


def test_the_replay_refuses_a_database_that_is_not_local() -> None:
    class Remote:
        def execute(self, *a):  # type: ignore[no-untyped-def]
            return SimpleNamespace(fetchone=lambda: ("203.0.113.10/32",))

    class Socket:
        def execute(self, *a):  # type: ignore[no-untyped-def]
            return SimpleNamespace(fetchone=lambda: (None,))

    with pytest.raises(NotLocalDatabase):
        assert_local(Remote())
    assert_local(Socket())
