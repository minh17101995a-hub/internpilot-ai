import uuid

from internpilot import db
from internpilot.config import Settings
from internpilot.worker import process_one


def _owner(conn):
    A = uuid.UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa1")
    conn.execute(
        "insert into auth.users(id,email) values (%s,'a@example.test') on conflict do nothing", (A,)
    )
    conn.execute("insert into public.app_owner(owner_id) values (%s) on conflict do nothing", (A,))
    conn.commit()
    return A


def test_heartbeat_and_queue_semantics(pg_dsn):
    settings = Settings(WORKER_ID="w1", SUPABASE_DATABASE_URL=pg_dsn)
    with db.connect(pg_dsn) as conn:
        try:
            A = _owner(conn)
            r1 = db.record_heartbeat(conn, A, "w1", settings.redacted())
            r2 = db.record_heartbeat(conn, A, "w1", settings.redacted())
            assert r1 == r2, "heartbeat is idempotent per minute"
            conn.execute(
                "select public.enqueue_system_work(%s,'heartbeat','{}'::jsonb,'hb:1')", (A,)
            )
            conn.execute(
                "select public.enqueue_system_work(%s,'render_package','{}'::jsonb,'rp:1')", (A,)
            )
            conn.commit()
            # two workers: each claim gets a different item; a third claim gets nothing
            with db.connect(pg_dsn) as conn2:
                i1 = db.claim_work_item(conn, "w1", 600)
                i2 = db.claim_work_item(conn2, "w2", 600)
                assert i1 and i2 and i1.id != i2.id
                assert db.claim_work_item(conn, "w1", 600) is None
                conn2.rollback()
            # release both so process_one can take them (simulate lease expiry)
            conn.execute("update public.work_items set status='queued', lease_expires_at=null")
            conn.commit()
            assert process_one(conn, settings) is True
            assert process_one(conn, settings) is True
            assert process_one(conn, settings) is False
            rows = {
                r["kind"]: r["status"]
                for r in conn.execute("select kind, status from public.work_items").fetchall()
            }
            assert rows["heartbeat"] == "succeeded"
            assert rows["render_package"] == "queued", (
                "unhandled kinds are retried (bounded), not dropped"
            )
            err = conn.execute(
                "select last_error from public.work_items where kind='render_package'"
            ).fetchone()["last_error"]
            assert err.startswith("NOT_IMPLEMENTED")
        finally:
            conn.rollback()
            conn.execute(
                "delete from public.work_items; delete from public.agent_runs; delete from public.app_owner"
            )
            conn.commit()


def test_execute_application_item_is_refused_even_if_present(pg_dsn):
    settings = Settings(WORKER_ID="w1", SUPABASE_DATABASE_URL=pg_dsn)
    with db.connect(pg_dsn) as conn:
        try:
            A = _owner(conn)
            conn.execute("alter table public.work_items disable trigger trg_work_items_guard")
            conn.execute(
                "insert into public.work_items(owner_id, kind, idempotency_key) values (%s,'execute_application','x:1')",
                (A,),
            )
            conn.execute("alter table public.work_items enable trigger trg_work_items_guard")
            conn.commit()
            assert process_one(conn, settings) is True
            row = conn.execute("select status, last_error from public.work_items").fetchone()
            assert row["status"] in ("queued", "dead") and row["last_error"].startswith(
                "SUBMISSION_DISABLED"
            )
            assert (
                conn.execute(
                    "select count(*) from public.audit_events where event_type='execution_refused'"
                ).fetchone()["count"]
                >= 1
            )
        finally:
            conn.rollback()
            conn.execute(
                "delete from public.work_items; delete from public.agent_runs; delete from public.app_owner"
            )
            conn.commit()
