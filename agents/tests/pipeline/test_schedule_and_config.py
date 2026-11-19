"""Daily schedule gate (09:00 Asia/Singapore when configured) and the 2.0 settings. No database needed here."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from internpilot.config import Settings
from internpilot.scheduler import daily_due, daily_key

OWNER = uuid.UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa1")


def test_without_the_setting_the_p2_schedule_is_unchanged() -> None:
    s = Settings()
    assert s.DAILY_RUN_LOCAL_TIME is None
    for hour in (0, 1, 12, 23):
        now = datetime(2026, 11, 19, hour, 0, tzinfo=UTC)
        assert daily_due(now, s) == (True, "2026-11-19") and daily_due(now) == (True, "2026-11-19")
        assert daily_key(OWNER, now) == daily_key(OWNER, now, s) == f"scan_daily:{OWNER}:2026-11-19"


def test_with_0900_singapore_the_run_is_due_from_0900_local_once_per_local_date() -> None:
    s = Settings(DAILY_RUN_LOCAL_TIME="09:00")
    assert s.APP_TIMEZONE == "Asia/Singapore"
    assert daily_due(datetime(2026, 11, 19, 0, 59, tzinfo=UTC), s) == (False, "2026-11-19")      # 08:59 SGT
    assert daily_due(datetime(2026, 11, 19, 1, 0, tzinfo=UTC), s) == (True, "2026-11-19")        # 09:00 SGT
    assert daily_due(datetime(2026, 11, 19, 15, 59, tzinfo=UTC), s) == (True, "2026-11-19")      # 23:59 SGT
    assert daily_due(datetime(2026, 11, 19, 16, 30, tzinfo=UTC), s) == (False, "2026-11-20")     # 00:30 SGT, next local date
    assert daily_key(OWNER, datetime(2026, 11, 19, 1, 0, tzinfo=UTC), s) == f"scan_daily:{OWNER}:2026-11-19"
    assert daily_key(OWNER, datetime(2026, 11, 19, 23, 0, tzinfo=UTC), s).endswith(":2026-11-20")


def test_settings_have_no_live_email_mode_and_keep_submission_disabled() -> None:
    s = Settings()
    assert (s.EMAIL_DELIVERY_MODE, s.AUTO_TAILOR_MIN_SCORE, s.REVIEW_MIN_SCORE, s.MAX_CV_PACKAGES_PER_RUN) == ("disabled", 80.0, 65.0, 3)
    assert Settings(EMAIL_DELIVERY_MODE="dry_run").EMAIL_DELIVERY_MODE == "dry_run"
    for bad in ({"EMAIL_DELIVERY_MODE": "live"}, {"DAILY_RUN_LOCAL_TIME": "9am"}, {"DAILY_RUN_LOCAL_TIME": "24:00"},
                {"MAX_CV_PACKAGES_PER_RUN": 11}, {"AUTO_TAILOR_MIN_SCORE": 101}):
        with pytest.raises(ValidationError):
            Settings(**bad)  # type: ignore[arg-type]
    with pytest.raises(RuntimeError, match="SUBMISSION_MODE must be 'disabled'"):
        Settings(SUBMISSION_MODE="assisted").assert_development_policy()
