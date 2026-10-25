"""Synthetic source for offline development and tests. Never contacts the network."""

from __future__ import annotations

import json
from datetime import datetime
from importlib import resources
from typing import Any

from ..net import HttpError, SafeHttpClient
from .base import SourceConfig, SourceRunResult, validate_job_record


def load_fixture_jobs() -> list[dict[str, Any]]:
    data: list[dict[str, Any]] = json.loads(
        resources.files("internpilot.data").joinpath("mock_jobs.json").read_text()
    )
    return data


class FixtureAdapter:
    provider = "fixture"

    def discover(
        self, source: SourceConfig, client: SafeHttpClient, now: datetime
    ) -> SourceRunResult:
        res = SourceRunResult(source.id, self.provider, now, "failed")
        fail = source.config.get(
            "fail"
        )  # test/demo hook: 'timeout' | '429' | 'blocked' | 'invalid'
        if fail:
            codes = {
                "timeout": "SOURCE_TIMEOUT",
                "429": "RATE_LIMITED",
                "blocked": "SOURCE_BLOCKED",
                "invalid": "INVALID_RESPONSE",
            }
            e = HttpError(codes.get(str(fail), "SOURCE_UNAVAILABLE"), f"simulated failure: {fail}")
            res.error_code, res.error_message = e.code, str(e)
            res.status = "blocked" if e.code in ("SOURCE_BLOCKED", "RATE_LIMITED") else "failed"
            return res
        subset = source.config.get(
            "subset"
        )  # optional list of external ids to emit (simulates postings disappearing)
        items = []
        for rec in load_fixture_jobs():
            if subset is not None and rec["external_job_id"] not in subset:
                continue
            rec = json.loads(json.dumps(rec))
            rec["source"]["source_key"] = source.site_token
            rec["source"]["checked_at"] = now.isoformat().replace("+00:00", "Z")
            rec["last_observed_at"] = rec["source"]["checked_at"]
            rec["canonical_key"] = f"fixture:{source.site_token}:{rec['external_job_id']}"
            errs = validate_job_record(rec)
            if errs:
                res.invalid.append("; ".join(errs))
                continue
            items.append(rec)
        res.items, res.fetched = items, len(items)
        for rec in items:
            rec["source"]["count"] = len(items)
        res.status = "ok" if not res.invalid else "partial"
        return res
