"""Greenhouse Job Board API — public GET only (docs/SOURCE_INTEGRATION.md §1). Application POST is never implemented here."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from ..net import HttpError, SafeHttpClient
from ..text import classify_internship, html_to_text
from .base import SourceConfig, SourceRunResult, source_block, validate_job_record

BASE = "https://boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true"


class GreenhouseAdapter:
    provider = "greenhouse"

    def discover(
        self, source: SourceConfig, client: SafeHttpClient, now: datetime
    ) -> SourceRunResult:
        res = SourceRunResult(source.id, self.provider, now, "failed")
        try:
            resp = client.get(BASE.format(token=source.site_token))
            data = resp.json()
        except HttpError as e:
            res.error_code, res.error_message, res.http_status = e.code, str(e)[:200], e.status
            res.status = "blocked" if e.code in ("SOURCE_BLOCKED", "RATE_LIMITED") else "failed"
            return res
        jobs = data.get("jobs") if isinstance(data, dict) else None
        if not isinstance(jobs, list):
            res.error_code, res.error_message = "INVALID_RESPONSE", "missing jobs[]"
            return res
        company = str(source.config.get("company_name") or source.site_token)
        res.fetched = len(jobs)
        for j in jobs:
            rec = self._map(j, source, company, now)
            if rec is None:
                res.invalid.append("unmappable job entry")
                continue
            errs = validate_job_record(rec)
            if errs:
                res.invalid.append("; ".join(errs)[:200])
                continue
            res.items.append(rec)
        res.status = "ok" if not res.invalid else "partial"
        for rec in res.items:
            rec["source"]["count"] = len(res.items)
            rec["source"]["status"] = res.status
        return res

    def _map(
        self, j: Any, source: SourceConfig, company: str, now: datetime
    ) -> dict[str, Any] | None:
        if (
            not isinstance(j, dict)
            or j.get("id") is None
            or not j.get("title")
            or not j.get("absolute_url")
        ):
            return None
        loc_raw = j.get("location")
        loc: dict[str, Any] = loc_raw if isinstance(loc_raw, dict) else {}
        text = html_to_text(j.get("content")) if isinstance(j.get("content"), str) else None
        return {
            "schema_version": "1.0",
            "source": source_block(self.provider, source.site_token, "ok", now, 0, None),
            "external_job_id": str(j["id"]),
            "canonical_key": f"greenhouse:{source.site_token}:{j['id']}",
            "company": company,
            "title": str(j["title"]).strip()[:300],
            "location": (str(loc.get("name")).strip()[:200] if loc.get("name") else None),
            "original_url": str(j["absolute_url"]),
            "description_text": text,
            "internship_type": classify_internship(str(j["title"])),
            "last_observed_at": now.isoformat().replace("+00:00", "Z"),
            "limitations": [] if text else ["description missing in board response"],
        }
