"""Lever Postings API — public GET only (docs/SOURCE_INTEGRATION.md §1). The apply endpoint is never implemented here."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from ..net import HttpError, SafeHttpClient
from ..text import classify_internship, html_to_text, normalize_location, normalize_ws
from .base import SourceConfig, SourceRunResult, source_block, validate_job_record

BASES = {
    "us": "https://api.lever.co/v0/postings/{site}",
    "eu": "https://api.eu.lever.co/v0/postings/{site}",
}
PAGE = 100
MAX_PAGES = 20


class LeverAdapter:
    provider = "lever"

    def discover(
        self, source: SourceConfig, client: SafeHttpClient, now: datetime
    ) -> SourceRunResult:
        res = SourceRunResult(source.id, self.provider, now, "failed")
        base = BASES.get(str(source.config.get("region", "us")), BASES["us"]).format(
            site=source.site_token
        )
        company = str(source.config.get("company_name") or source.site_token)
        raw: list[Any] = []
        for page in range(MAX_PAGES):
            try:
                data = client.get(f"{base}?mode=json&limit={PAGE}&skip={page * PAGE}").json()
            except HttpError as e:
                res.error_code, res.error_message, res.http_status = e.code, str(e)[:200], e.status
                res.status = "blocked" if e.code in ("SOURCE_BLOCKED", "RATE_LIMITED") else "failed"
                if raw:  # keep what we already have; the run is partial, never a silent zero
                    res.status = "partial"
                    break
                return res
            if not isinstance(data, list):
                res.error_code, res.error_message = "INVALID_RESPONSE", "expected a JSON array"
                return res
            raw.extend(data)
            if len(data) < PAGE:
                break
        else:
            # every page was full: more postings may exist beyond MAX_PAGES * PAGE — never a silent truncation
            res.status = "partial"
            res.error_message = (
                f"stopped after {MAX_PAGES} pages ({MAX_PAGES * PAGE} postings); more may exist"
            )
        res.fetched = len(raw)
        for p in raw:
            rec = self._map(p, source, company, now)
            if rec is None:
                res.invalid.append("unmappable posting")
                continue
            errs = validate_job_record(rec)
            if errs:
                res.invalid.append("; ".join(errs)[:200])
                continue
            res.items.append(rec)
            res.meta[rec["external_job_id"]] = {
                "fetch_mode": "paginated",
                "jd_status": "included" if rec["description_text"] else "missing",
                "source_updated_at": None,  # Lever's public postings API documents no update timestamp
                "jd_source_updated_at": None,
            }
        if res.status != "partial":
            res.status = "ok" if not res.invalid else "partial"
        for rec in res.items:
            rec["source"]["count"] = len(res.items)
            rec["source"]["status"] = res.status
            rec["source"]["error"] = res.error_message[:500] if res.error_message else None
        return res

    def _map(
        self, p: Any, source: SourceConfig, company: str, now: datetime
    ) -> dict[str, Any] | None:
        if (
            not isinstance(p, dict)
            or not p.get("id")
            or not p.get("text")
            or not p.get("hostedUrl")
        ):
            return None
        cats_raw = p.get("categories")
        cats: dict[str, Any] = cats_raw if isinstance(cats_raw, dict) else {}
        plain = p.get("descriptionPlain")
        text = (
            normalize_ws(str(plain))
            if isinstance(plain, str) and plain.strip()
            else html_to_text(p.get("description"))
            if isinstance(p.get("description"), str)
            else None
        )
        lists = p.get("lists")
        if isinstance(lists, list):
            extra = [
                f"{li.get('text', '')}\n{html_to_text(li.get('content')) or ''}"
                for li in lists
                if isinstance(li, dict)
            ]
            if extra:
                text = normalize_ws((text or "") + "\n\n" + "\n\n".join(extra))
        commitment = str(cats.get("commitment")) if cats.get("commitment") else None
        return {
            "schema_version": "1.0",
            "source": source_block(self.provider, source.site_token, "ok", now, 0, None),
            "external_job_id": str(p["id"]),
            "canonical_key": f"lever:{source.site_token}:{p['id']}",
            "company": company,
            "title": str(p["text"]).strip()[:300],
            "location": normalize_location(cats.get("location")) if cats.get("location") else None,
            "original_url": str(p["hostedUrl"]),
            "description_text": text,
            "internship_type": classify_internship(str(p["text"]), commitment),
            "last_observed_at": now.isoformat().replace("+00:00", "Z"),
            "limitations": ([] if text else ["description missing"])
            + ([f"commitment: {commitment}"] if commitment else []),
        }
