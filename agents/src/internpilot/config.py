"""Worker settings. Every value comes from the environment (never from chat, never from the repo).

Policy enforcement lives here in code (CLAUDE.md #8): the worker refuses to start if SUBMISSION_MODE is
anything but `disabled` during P1–P5, and model calls are off unless explicitly enabled.
"""

from __future__ import annotations

from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

SubmissionMode = Literal["disabled", "assisted", "permitted_browser", "authorized_api"]
LIVE_READS_HINT = "set WORKER_MODE=live_readonly and ENABLE_REAL_JOB_FETCH=true for this run"
WorkerMode = Literal["dry_run", "live_readonly"]

# Hosts the worker may ever talk to (docs/SUBMISSION_POLICY.md §4). Anything else is UNAUTHORIZED_CHANNEL.
DEFAULT_EGRESS_ALLOWLIST = (
    "boards-api.greenhouse.io",
    "api.lever.co",
    "api.eu.lever.co",
    "api.anthropic.com",
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=None, extra="ignore", case_sensitive=True)

    SUBMISSION_MODE: SubmissionMode = "disabled"
    WORKER_MODE: WorkerMode = "dry_run"
    MODEL_CALLS_ENABLED: bool = False
    ENABLE_GMAIL_INGESTION: bool = False
    ENABLE_PRIORITY_REFRESH: bool = False
    ENABLE_REAL_JOB_FETCH: bool = False
    DAILY_CV_DRAFT_LIMIT: int = Field(default=5, ge=0, le=50)
    DAILY_APPLICATION_LIMIT: int = Field(default=0, ge=0, le=20)
    MAX_EVALUATIONS_PER_RUN: int = Field(default=60, ge=1, le=500)
    APP_TIMEZONE: str = "Asia/Singapore"
    # InternPilot 2.0 (docs/v2/06_OPERATIONS.md). Unset = the P2 behaviour (first tick of the UTC day, 08:00 SGT).
    # "09:00" = the daily run is due from 09:00 in APP_TIMEZONE, once per local date.
    DAILY_RUN_LOCAL_TIME: str | None = Field(default=None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    AUTO_TAILOR_MIN_SCORE: float = Field(default=80.0, ge=0, le=100)
    REVIEW_MIN_SCORE: float = Field(default=65.0, ge=0, le=100)
    MAX_CV_PACKAGES_PER_RUN: int = Field(default=3, ge=0, le=10)
    # Owner notifications. There is no live mode in this build: `dry_run` writes message files and sends nothing.
    EMAIL_DELIVERY_MODE: Literal["disabled", "dry_run"] = "disabled"
    SUPABASE_DATABASE_URL: str | None = None
    SUPABASE_URL: str | None = None
    SUPABASE_SECRET_KEY: str | None = None
    ANTHROPIC_API_KEY: str | None = None
    WORKER_ID: str = "worker-local"
    WORKER_EGRESS_ALLOWLIST: str = ",".join(DEFAULT_EGRESS_ALLOWLIST)
    WORKER_LEASE_SECONDS: int = Field(default=600, ge=30, le=3600)
    WORKER_POLL_SECONDS: float = Field(default=5.0, ge=0.5, le=300)
    # background lease renewal while a scan runs (must be well below WORKER_LEASE_SECONDS)
    WORKER_HEARTBEAT_SECONDS: float = Field(default=60.0, gt=0, le=600)
    # hard upper bound for one scan attempt; past it the scan is interrupted and recorded as failed (DEADLINE)
    WORKER_SCAN_MAX_SECONDS: int = Field(default=2400, ge=1, le=14400)

    @field_validator("APP_TIMEZONE")
    @classmethod
    def _tz(cls, v: str) -> str:
        from zoneinfo import ZoneInfo

        ZoneInfo(v)  # raises for unknown zones
        return v

    @property
    def live_reads_allowed(self) -> bool:
        """The one rule for reading real job boards, used by every entry point (scan, worker, daily run, validators):
        both explicit switches must be set for the run. Anything else reads fixtures only."""
        return self.WORKER_MODE == "live_readonly" and self.ENABLE_REAL_JOB_FETCH

    @property
    def egress_allowlist(self) -> frozenset[str]:
        hosts = {h.strip().lower() for h in self.WORKER_EGRESS_ALLOWLIST.split(",") if h.strip()}
        if self.SUPABASE_URL:
            from urllib.parse import urlparse

            host = urlparse(self.SUPABASE_URL).hostname
            if host:
                hosts.add(host.lower())
        return frozenset(hosts)

    def assert_development_policy(self) -> None:
        """P1–P5 invariant (docs/SUBMISSION_POLICY.md): refuse to run with any live submission mode."""
        if self.SUBMISSION_MODE != "disabled":
            raise RuntimeError(
                "SUBMISSION_MODE must be 'disabled' until a P6 go-live decision is recorded; refusing to start"
            )
        if self.DAILY_APPLICATION_LIMIT != 0:
            raise RuntimeError("DAILY_APPLICATION_LIMIT must be 0 while SUBMISSION_MODE=disabled")

    def redacted(self) -> dict[str, object]:
        """Safe-to-log view: secrets are reported as present/absent only."""
        out: dict[str, object] = {}
        for k, v in self.model_dump().items():
            if k in {"SUPABASE_DATABASE_URL", "SUPABASE_SECRET_KEY", "ANTHROPIC_API_KEY"}:
                out[k] = "<set>" if v else "<unset>"
            else:
                out[k] = v
        return out


def load_settings() -> Settings:
    s = Settings()
    s.assert_development_policy()
    return s
