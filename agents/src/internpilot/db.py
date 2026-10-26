"""Thin database layer for the worker (service connection; bypasses RLS, so every statement scopes owner_id)."""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import psycopg
from psycopg.rows import dict_row


def connect(dsn: str) -> psycopg.Connection[Any]:
    return psycopg.connect(
        dsn, row_factory=dict_row, autocommit=False, application_name="internpilot-worker"
    )


@dataclass(frozen=True)
class WorkItem:
    id: uuid.UUID
    owner_id: uuid.UUID
    kind: str
    payload: dict[str, Any]
    attempts: int
    max_attempts: int


def get_owner_id(conn: psycopg.Connection[Any]) -> uuid.UUID | None:
    row = conn.execute("select owner_id from public.app_owner limit 1").fetchone()
    return row["owner_id"] if row else None


def record_heartbeat(
    conn: psycopg.Connection[Any],
    owner_id: uuid.UUID,
    worker_id: str,
    settings_view: dict[str, object],
) -> uuid.UUID:
    """One agent_runs row per worker per minute (idempotent)."""
    minute = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M")
    key = f"heartbeat:{worker_id}:{minute}"
    row = conn.execute(
        """insert into public.agent_runs(owner_id, run_type, status, finished_at, result_summary, idempotency_key)
           values (%s, 'heartbeat', 'success', now(), %s::jsonb, %s)
           on conflict (owner_id, idempotency_key) where idempotency_key is not null do update set finished_at = now()
           returning id""",
        (owner_id, json.dumps({"worker_id": worker_id, "settings": settings_view}), key),
    ).fetchone()
    conn.commit()
    assert row is not None
    return uuid.UUID(str(row["id"]))


def claim_work_item(
    conn: psycopg.Connection[Any],
    worker_id: str,
    lease_seconds: int,
    item_id: uuid.UUID | None = None,
) -> WorkItem | None:
    """Claim the next claimable item (or only `item_id`, if given) with a lease; FOR UPDATE SKIP LOCKED."""
    row = conn.execute(
        """update public.work_items w set status = 'leased', leased_by = %s, lease_expires_at = now() + make_interval(secs => %s), attempts = attempts + 1
           where w.id = (
             select id from public.work_items
             where ((status = 'queued' and run_after <= now()) or (status = 'leased' and lease_expires_at < now()))
               and (%s::uuid is null or id = %s::uuid)
             order by run_after for update skip locked limit 1)
           returning id, owner_id, kind, payload, attempts, max_attempts""",
        (worker_id, lease_seconds, item_id, item_id),
    ).fetchone()
    conn.commit()
    if not row:
        return None
    return WorkItem(
        row["id"],
        row["owner_id"],
        row["kind"],
        row["payload"],
        row["attempts"],
        row["max_attempts"],
    )


def complete_work_item(
    conn: psycopg.Connection[Any], item_id: uuid.UUID, worker_id: str | None = None
) -> bool:
    """Mark succeeded. With `worker_id`, only if this worker still holds the lease (fencing): a worker whose lease
    was taken over must not overwrite the new owner's state. Returns whether the row was updated."""
    sql = "update public.work_items set status = 'succeeded', finished_at = now(), lease_expires_at = null where id = %s"
    args: tuple[Any, ...] = (item_id,)
    if worker_id is not None:
        sql += " and status = 'leased' and leased_by = %s"
        args = (item_id, worker_id)
    updated = conn.execute(sql, args).rowcount == 1
    conn.commit()
    return updated


def fail_work_item(
    conn: psycopg.Connection[Any],
    item: WorkItem,
    error: str,
    retry_after_seconds: int = 60,
    retry: bool = True,
    worker_id: str | None = None,
) -> str:
    """Bounded retries; after max_attempts — or when `retry` is False (e.g. an interrupted run that must not be
    re-executed implicitly) — the item is `dead` (visible, never silently dropped). Fenced like complete_work_item."""
    msg = error[:500]
    fence = ""
    fence_args: tuple[Any, ...] = ()
    if worker_id is not None:
        fence = " and status = 'leased' and leased_by = %s"
        fence_args = (worker_id,)
    if not retry or item.attempts >= item.max_attempts:
        cur = conn.execute(
            "update public.work_items set status = 'dead', finished_at = now(), last_error = %s, lease_expires_at = null where id = %s"
            + fence,
            (msg, item.id, *fence_args),
        )
        status = "dead"
    else:
        cur = conn.execute(
            "update public.work_items set status = 'queued', last_error = %s, lease_expires_at = null, run_after = now() + make_interval(secs => %s) where id = %s"
            + fence,
            (msg, retry_after_seconds, item.id, *fence_args),
        )
        status = "queued"
    if cur.rowcount != 1:
        status = "not_owner"
    conn.commit()
    return status


def extend_lease(
    conn: psycopg.Connection[Any], item_id: uuid.UUID, worker_id: str, lease_seconds: int
) -> bool:
    """Heartbeat for long work: push the lease forward only while this worker still owns the item."""
    updated = (
        conn.execute(
            "update public.work_items set lease_expires_at = now() + make_interval(secs => %s) "
            "where id = %s and status = 'leased' and leased_by = %s",
            (lease_seconds, item_id, worker_id),
        ).rowcount
        == 1
    )
    conn.commit()
    return updated


SCAN_LOCK_NAMESPACE = "internpilot:scan:"


def try_scan_lock(conn: psycopg.Connection[Any], owner_id: uuid.UUID) -> bool:
    """Session-level advisory lock: at most one scan per owner at a time, across workers (Session pooler keeps the
    backend for the connection's lifetime, so session locks are reliable; a dead connection releases it)."""
    row = conn.execute(
        "select pg_try_advisory_lock(hashtextextended(%s, 0))",
        (SCAN_LOCK_NAMESPACE + str(owner_id),),
    ).fetchone()
    conn.commit()
    if row is None:
        return False
    value = row["pg_try_advisory_lock"] if isinstance(row, dict) else row[0]
    return bool(value)


def release_scan_lock(conn: psycopg.Connection[Any], owner_id: uuid.UUID) -> None:
    conn.execute(
        "select pg_advisory_unlock(hashtextextended(%s, 0))", (SCAN_LOCK_NAMESPACE + str(owner_id),)
    )
    conn.commit()


def fail_unfinished_runs(
    conn: psycopg.Connection[Any],
    owner_id: uuid.UUID,
    item_id: uuid.UUID,
    keep_key: str | None,
    reason: str,
) -> int:
    """Close earlier attempts of this work item that never finished (status stays truthful: failed, not success)."""
    n = conn.execute(
        """update public.agent_runs set status = 'failed', finished_at = now(),
                  errors = errors || jsonb_build_array(jsonb_build_object('code', 'INTERRUPTED', 'message', %s::text))
           where owner_id = %s and status = 'running'
             and (idempotency_key = %s or idempotency_key like %s)
             and idempotency_key is distinct from %s""",
        (reason[:300], owner_id, f"run:{item_id}", f"run:{item_id}:a%", keep_key),
    ).rowcount
    conn.commit()
    return n


def log_audit(
    conn: psycopg.Connection[Any],
    owner_id: uuid.UUID,
    event_type: str,
    entity_type: str,
    entity_id: uuid.UUID | None,
    metadata: dict[str, Any],
) -> None:
    conn.execute(
        "insert into public.audit_events(owner_id, actor, event_type, entity_type, entity_id, metadata) values (%s, 'worker', %s, %s, %s, %s::jsonb)",
        (owner_id, event_type, entity_type, entity_id, json.dumps(metadata)),
    )
    conn.commit()
