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
    conn: psycopg.Connection[Any], worker_id: str, lease_seconds: int
) -> WorkItem | None:
    row = conn.execute(
        """update public.work_items w set status = 'leased', leased_by = %s, lease_expires_at = now() + make_interval(secs => %s), attempts = attempts + 1
           where w.id = (
             select id from public.work_items
             where (status = 'queued' and run_after <= now()) or (status = 'leased' and lease_expires_at < now())
             order by run_after for update skip locked limit 1)
           returning id, owner_id, kind, payload, attempts, max_attempts""",
        (worker_id, lease_seconds),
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


def complete_work_item(conn: psycopg.Connection[Any], item_id: uuid.UUID) -> None:
    conn.execute(
        "update public.work_items set status = 'succeeded', finished_at = now(), lease_expires_at = null where id = %s",
        (item_id,),
    )
    conn.commit()


def fail_work_item(
    conn: psycopg.Connection[Any], item: WorkItem, error: str, retry_after_seconds: int = 60
) -> str:
    """Bounded retries; after max_attempts the item is `dead` (visible, never silently dropped)."""
    msg = error[:500]
    if item.attempts >= item.max_attempts:
        conn.execute(
            "update public.work_items set status = 'dead', finished_at = now(), last_error = %s, lease_expires_at = null where id = %s",
            (msg, item.id),
        )
        status = "dead"
    else:
        conn.execute(
            "update public.work_items set status = 'queued', last_error = %s, lease_expires_at = null, run_after = now() + make_interval(secs => %s) where id = %s",
            (msg, retry_after_seconds, item.id),
        )
        status = "queued"
    conn.commit()
    return status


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
