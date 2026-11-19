"""In-process scheduler for the always-on worker (ADR-004). Enqueues durable work items; never runs work inline.

Daily discovery at 00:00 UTC (= 08:00 Asia/Singapore) by default; with DAILY_RUN_LOCAL_TIME=09:00 it is due from
09:00 in APP_TIMEZONE, once per local date (InternPilot 2.0). Optional priority refresh every PRIORITY_REFRESH_HOURS when
ENABLE_PRIORITY_REFRESH=true. Idempotency keys make repeated ticks harmless. pg_cron can enqueue the same keys
(docs/07) as a belt-and-braces alternative; both paths collapse on the unique key.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any
from zoneinfo import ZoneInfo

import psycopg

from .config import Settings

PRIORITY_REFRESH_HOURS = 6


def daily_due(now: datetime, settings: Settings | None = None) -> tuple[bool, str]:
    """(due, date) for the daily run. Without DAILY_RUN_LOCAL_TIME: due on every tick, keyed by the UTC date (P2
    behaviour). With it (InternPilot 2.0: "09:00"): due from that time in APP_TIMEZONE, keyed by the local date."""
    local_time = settings.DAILY_RUN_LOCAL_TIME if settings is not None else None
    if not local_time or settings is None:
        return True, f"{now.astimezone(UTC):%Y-%m-%d}"
    local = now.astimezone(ZoneInfo(settings.APP_TIMEZONE))
    hh, mm = (int(x) for x in local_time.split(":"))
    return (local.hour, local.minute) >= (hh, mm), f"{local:%Y-%m-%d}"


def daily_key(owner_id: uuid.UUID, now: datetime, settings: Settings | None = None) -> str:
    return f"scan_daily:{owner_id}:{daily_due(now, settings)[1]}"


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
        if daily_due(now, settings)[0]:
            key = daily_key(owner_id, now, settings)
            before = conn.execute(
                "select count(*) from public.work_items where owner_id=%s and idempotency_key=%s",
                (owner_id, key),
            ).fetchone()
            conn.execute(
                "select public.enqueue_system_work(%s,'scan_daily','{}'::jsonb,%s)",
                (owner_id, key),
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
