"""In-process scheduler for the always-on worker (ADR-004). Enqueues durable work items; never runs work inline.

Daily discovery at 00:00 UTC (= 08:00 Asia/Singapore). Optional priority refresh every PRIORITY_REFRESH_HOURS when
ENABLE_PRIORITY_REFRESH=true. Idempotency keys make repeated ticks harmless. pg_cron can enqueue the same keys
(docs/07) as a belt-and-braces alternative; both paths collapse on the unique key.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

import psycopg

from .config import Settings

PRIORITY_REFRESH_HOURS = 6


def daily_key(owner_id: uuid.UUID, now: datetime) -> str:
    return f"scan_daily:{owner_id}:{now.astimezone(UTC):%Y-%m-%d}"


def priority_key(owner_id: uuid.UUID, now: datetime) -> str:
    bucket = now.astimezone(UTC).hour // PRIORITY_REFRESH_HOURS
    return f"scan_priority:{owner_id}:{now.astimezone(UTC):%Y-%m-%d}:{bucket}"


def tick(
    conn: psycopg.Connection[Any],
    settings: Settings,
    owner_id: uuid.UUID,
    now: datetime | None = None,
) -> list[str]:
    """Enqueue whatever is due. Returns the kinds enqueued (empty when nothing new)."""
    now = now or datetime.now(UTC)
    enqueued: list[str] = []
    with conn.transaction():
        before = conn.execute(
            "select count(*) from public.work_items where owner_id=%s and idempotency_key=%s",
            (owner_id, daily_key(owner_id, now)),
        ).fetchone()
        conn.execute(
            "select public.enqueue_system_work(%s,'scan_daily','{}'::jsonb,%s)",
            (owner_id, daily_key(owner_id, now)),
        )
        if before is not None and before[0] == 0:
            enqueued.append("scan_daily")
        if settings.ENABLE_PRIORITY_REFRESH:
            k = priority_key(owner_id, now)
            before = conn.execute(
                "select count(*) from public.work_items where owner_id=%s and idempotency_key=%s",
                (owner_id, k),
            ).fetchone()
            conn.execute(
                "select public.enqueue_system_work(%s,'scan_priority','{}'::jsonb,%s)",
                (owner_id, k),
            )
            if before is not None and before[0] == 0:
                enqueued.append("scan_priority")
    return enqueued
