"""Synthetic source for offline development and tests. Never contacts the network."""

from __future__ import annotations

import json
from datetime import datetime
from importlib import resources
from typing import Any

from ..net import HttpError, SafeHttpClient
from ..text import classify_internship
from .base import SourceConfig, SourceRunResult, source_block, validate_job_record

MAX_GENERATED = 5000
_BENCH_LOCATIONS = ("Singapore", "Remote - APAC", None, "London")


def generate_benchmark_jobs(token: str, n: int, now: datetime) -> list[dict[str, Any]]:
    """Clearly synthetic, schema-valid postings for volume benchmarks (no network, no real employer)."""
    checked = now.isoformat().replace("+00:00", "Z")
    out = []
    for i in range(1, n + 1):
        title = (
            f"Synthetic Benchmark Intern {i}" if i % 10 == 0 else f"Synthetic Benchmark Posting {i}"
        )
        ext = f"bench-{i:05d}"
        out.append(
            {
                "schema_version": "1.0",
                "source": source_block("fixture", token, "ok", now, n, None),
                "external_job_id": ext,
                "canonical_key": f"fixture:{token}:{ext}",
                "company": "Example Benchmark Co",
                "title": title,
                "location": _BENCH_LOCATIONS[i % len(_BENCH_LOCATIONS)],
                "original_url": f"https://example.invalid/benchmark/{ext}",
                "description_text": f"Synthetic benchmark description {i}. Not a real job; for load testing only.",
                "internship_type": classify_internship(title),
                "last_observed_at": checked,
                "limitations": ["synthetic benchmark record"],
            }
        )
    return out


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
        generate = source.config.get("generate")
        if generate is not None:
            n = max(0, min(int(generate), MAX_GENERATED))
            gen = generate_benchmark_jobs(source.site_token, n, now)
            for rec in gen:
                errs = validate_job_record(rec)
                if errs:
                    res.invalid.append("; ".join(errs))
                else:
                    res.items.append(rec)
            res.fetched = n
            res.status = "ok" if not res.invalid else "partial"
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
