"""The 09:00 Asia/Singapore gate against the real queue (local PostgreSQL): one scan_daily item per local date."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from internpilot.config import Settings
from internpilot.scheduler import tick

A = uuid.UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa1")


def test_gated_tick_enqueues_once_per_local_date(db):
    db.execute("insert into auth.users(id,email) values (%s,'a@example.test')", (A,))
    db.execute("insert into public.app_owner(owner_id) values (%s)", (A,))
    db.execute("set local role postgres")
    s = Settings(DAILY_RUN_LOCAL_TIME="09:00")
    early = datetime(2026, 11, 19, 0, 30, tzinfo=UTC)                      # 08:30 in Singapore
    assert tick(db, s, A, early) == []
    assert tick(db, s, A, early + timedelta(minutes=30)) == ["scan_daily"]   # 09:00
    assert tick(db, s, A, early + timedelta(hours=6)) == []                  # same local date: nothing new
    assert tick(db, s, A, early + timedelta(hours=16)) == []                 # 00:30 next local date: not due yet
    assert tick(db, s, A, early + timedelta(hours=25)) == ["scan_daily"]     # 09:30 next local date
    keys = [r[0] for r in db.execute("select idempotency_key from public.work_items where kind='scan_daily' order by 1").fetchall()]
    assert keys == [f"scan_daily:{A}:2026-11-19", f"scan_daily:{A}:2026-11-20"]
    assert db.execute("select count(*) from public.work_items where kind='execute_application'").fetchone()[0] == 0
