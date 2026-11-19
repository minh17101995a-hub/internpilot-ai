"""Greenhouse Job Board API — public GET only (docs/SOURCE_INTEGRATION.md §1). Application POST is never implemented here.

Discovery strategy (bounded, P2):
1. `GET /v1/boards/{token}/jobs?content=true` — the whole board with descriptions in one request. Used whenever it
   fits the HTTP client's response-size cap (net.MAX_BYTES, unchanged).
2. Only if that request is refused by the client's own size cap: `GET /v1/boards/{token}/jobs` (listing without
   descriptions). Every valid posting is stored, with explicit description status and provenance.
3. Individual descriptions via `GET /v1/boards/{token}/jobs/{id}` for prioritised titles only (text.detail_priority:
   internship → early-career / AI / innovation / strategy / growth → the same with seniority markers), Singapore and
   regional locations first, at most MAX_DETAIL_FETCHES requests per board per run. Descriptions already stored whose
   source `updated_at` is unchanged are not re-fetched. All requests go through SafeHttpClient (GET-only, https,
   allowlist, SSRF guard, size cap, bounded retries, 1 req/s per host).

Discovery does not judge eligibility or fit (P3). A stored listing is not a claim that the role suits the owner.

EU-hosted boards (P4.1). Some employers publish on the EU viewer domain `job-boards.eu.greenhouse.io`. Greenhouse's
Job Board API documentation names one API host, `boards-api.greenhouse.io`, and no EU API host; independent reports
(Oct-Nov 2026) state that `boards-api.eu.greenhouse.io` does not resolve and that EU-hosted boards are served by the
documented host. So an EU board is read with the same requests as any other board; only its viewer domain differs.
`parse_board_ref` accepts a token or an official board/job URL on the US or EU viewer domains, and every record
carries the viewer region of its `absolute_url` in the run metadata. Job identity stays `greenhouse:<token>:<id>` for
both regions, which is also what pipeline.identity derives from either viewer URL, so a job found by the adapter and
the same job entered by URL are one opportunity.
"""

from __future__ import annotations

import re
from collections import Counter
from datetime import datetime
from typing import Any
from urllib.parse import parse_qs, urlsplit

from ..net import HttpError, SafeHttpClient, is_size_cap
from ..text import (
    LOCATION_RANK,
    classify_internship,
    detail_priority,
    html_to_text,
    location_signal,
    normalize_location,
)
from .base import SourceConfig, SourceRunResult, source_block, validate_job_record

API_HOST = "boards-api.greenhouse.io"  # the only Job Board API host in Greenhouse's documentation
BOARD = "https://boards-api.greenhouse.io/v1/boards/{token}/jobs"     # same host for US- and EU-hosted boards
# official public viewer domains -> region; job URLs on these domains name the board token as the first path segment
VIEWER_HOSTS = {"boards.greenhouse.io": "us", "job-boards.greenhouse.io": "us",
                "job-boards.eu.greenhouse.io": "eu", "boards.eu.greenhouse.io": "eu"}
_TOKEN = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")


class BoardRefError(ValueError):
    pass


def parse_board_ref(ref: str) -> tuple[str, str | None]:
    """A board token, or an official Greenhouse board or job URL (US or EU viewer domain) -> (token, region).
    The region is None for a bare token (it is learnt from the jobs' own URLs). Any other host is refused."""
    ref = (ref or "").strip()
    if "://" not in ref:
        token = ref.lower()
        if not _TOKEN.match(token):
            raise BoardRefError("not a Greenhouse board token")
        return token, None
    u = urlsplit(ref)
    host = (u.hostname or "").lower()
    if u.scheme != "https" or host not in VIEWER_HOSTS or u.username or u.password:
        raise BoardRefError("not an official Greenhouse board URL (https, boards/job-boards[.eu].greenhouse.io)")
    parts = [s for s in u.path.split("/") if s]
    if parts[:2] == ["embed", "job_board"] or parts[:1] == ["embed"]:
        token = (parse_qs(u.query).get("for") or [""])[0].lower()
    else:
        token = parts[0].lower() if parts else ""
    if not _TOKEN.match(token):
        raise BoardRefError("the URL does not name a board token")
    return token, VIEWER_HOSTS[host]


def viewer_region(url: str, token: str) -> tuple[str | None, str | None]:
    """(region of the job's viewer domain, limitation) for a job's absolute_url. A custom career domain has no region;
    a viewer URL naming another board is recorded as a limitation, never silently re-assigned."""
    u = urlsplit(url)
    region = VIEWER_HOSTS.get((u.hostname or "").lower())
    if region is None:
        return None, None
    parts = [s for s in u.path.split("/") if s]
    named = parts[0].lower() if parts else ""
    if named and named != "embed" and named != token:
        return region, f"absolute_url names another board ({named})"
    return region, None
BASE = BOARD + "?content=true"
DETAIL = BOARD + "/{job_id}"
# hard ceiling per board per run; source.config["max_detail_fetches"] may only lower it
MAX_DETAIL_FETCHES = 50
# tiers fetched in fallback mode (text.detail_priority); tier 3 stays listing-only
DETAIL_TIERS = (0, 1, 2)

STOP_DETAIL_CODES = ("RATE_LIMITED", "SOURCE_BLOCKED")

LIMITATION = {
    "missing": "description missing in board response",
    "not_fetched": "description not fetched: listing-only record (full board exceeds the response-size cap; "
    "title not prioritised for a detail request)",
    "limit_reached": "description not fetched: per-run detail request limit reached",
    "fetch_deferred": "description not fetched: deferred after the source throttled or blocked a detail request",
    "unchanged": "description not re-fetched: stored description is current (source updated_at unchanged)",
}


def _detail_budget(source: SourceConfig) -> int:
    raw = source.config.get("max_detail_fetches", MAX_DETAIL_FETCHES)
    try:
        n = int(raw)
    except (TypeError, ValueError):
        n = MAX_DETAIL_FETCHES
    return max(0, min(n, MAX_DETAIL_FETCHES))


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
            if is_size_cap(e):
                return self._discover_from_listing(source, client, now)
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
            has_jd = bool(rec["description_text"])
            region, _note = viewer_region(rec["original_url"], source.site_token)
            res.meta[rec["external_job_id"]] = {
                "fetch_mode": "full_board",
                "jd_status": "included" if has_jd else "missing",
                "source_updated_at": _updated_at(j),
                "jd_source_updated_at": _updated_at(j) if has_jd else None,
                "viewer_region": region,
            }
        res.status = "ok" if not res.invalid else "partial"
        _stamp(res)
        return res

    # ---- fallback: listing first, descriptions selectively -------------------------------------------------------
    def _discover_from_listing(
        self, source: SourceConfig, client: SafeHttpClient, now: datetime
    ) -> SourceRunResult:
        res = SourceRunResult(source.id, self.provider, now, "failed")
        cause = "full board with descriptions exceeds the response-size cap; listing fallback used"
        try:
            data = client.get(BOARD.format(token=source.site_token)).json()
        except HttpError as e:
            res.error_code, res.http_status = e.code, e.status
            res.error_message = f"{cause}; listing request failed: {e}"[:300]
            res.status = "blocked" if e.code in ("SOURCE_BLOCKED", "RATE_LIMITED") else "failed"
            return res
        jobs = data.get("jobs") if isinstance(data, dict) else None
        if not isinstance(jobs, list):
            res.error_code, res.error_message = (
                "INVALID_RESPONSE",
                f"{cause}; listing missing jobs[]",
            )
            return res
        company = str(source.config.get("company_name") or source.site_token)
        res.fetched = len(jobs)

        entries: list[tuple[dict[str, Any], dict[str, Any]]] = []  # (raw listing entry, record)
        for j in jobs:
            rec = self._map(j, source, company, now, listing_only=True)
            if rec is None:
                res.invalid.append("unmappable job entry")
                continue
            errs = validate_job_record(rec)
            if errs:
                res.invalid.append("; ".join(errs)[:200])
                continue
            entries.append((j, rec))

        status: dict[str, str] = {}
        tier: dict[str, int] = {}
        queue: list[tuple[int, int, int, dict[str, Any]]] = []
        for idx, (j, rec) in enumerate(entries):
            ext = rec["external_job_id"]
            tier[ext] = detail_priority(rec["title"])
            upd = _updated_at(j)
            # reliable freshness check: same source updated_at as when the stored description was obtained
            if ext in source.known_descriptions and upd and source.known_descriptions[ext] == upd:
                status[ext] = "unchanged"
            elif tier[ext] in DETAIL_TIERS:
                rank = LOCATION_RANK.get(location_signal(rec["location"]), 3)
                queue.append((tier[ext], rank, idx, rec))
            else:
                status[ext] = "not_fetched"
        queue.sort(key=lambda q: (q[0], q[1], q[2]))

        budget = _detail_budget(source)
        used = 0
        stop: HttpError | None = None
        failures: list[str] = []
        for _tier, _rank, _idx, rec in queue:
            ext = rec["external_job_id"]
            if stop is not None:
                status[ext] = "fetch_deferred"
                continue
            if used >= budget:
                status[ext] = "limit_reached"
                continue
            used += 1
            try:
                detail = client.get(DETAIL.format(token=source.site_token, job_id=ext)).json()
            except HttpError as e:
                status[ext] = "fetch_failed"
                failures.append(f"{ext}:{e.code}")
                rec["limitations"] = [f"description fetch failed: {e.code}"]
                if e.code in STOP_DETAIL_CODES:
                    stop = e
                continue
            content = detail.get("content") if isinstance(detail, dict) else None
            text = html_to_text(content) if isinstance(content, str) else None
            if not text:
                status[ext] = "fetch_failed"
                failures.append(f"{ext}:NO_CONTENT")
                rec["limitations"] = [
                    "description fetch failed: detail response had no description"
                ]
                continue
            rec["description_text"] = text
            rec["limitations"] = []
            status[ext] = "fetched"

        counts: Counter[str] = Counter()
        for j, rec in entries:
            ext = rec["external_job_id"]
            st = status[ext]
            counts[st] += 1
            if st in LIMITATION:
                keep = [x for x in rec["limitations"] if x.startswith("absolute_url names another board")]
                rec["limitations"] = [LIMITATION[st], *keep]
            errs = validate_job_record(rec)
            if errs:  # defensive: description_text is str | None either way
                res.invalid.append("; ".join(errs)[:200])
                continue
            res.items.append(rec)
            upd = _updated_at(j)
            res.meta[ext] = {
                "fetch_mode": "listing_fallback",
                "jd_status": st,
                "jd_priority_tier": tier[ext],
                "source_updated_at": upd,
                "jd_source_updated_at": upd if st == "fetched" else None,
                "viewer_region": viewer_region(rec["original_url"], source.site_token)[0],
            }

        incomplete = counts["limit_reached"] + counts["fetch_failed"] + counts["fetch_deferred"]
        res.status = "partial" if (incomplete or res.invalid) else "ok"
        res.listing_complete = not res.invalid
        if stop is not None:
            res.error_code, res.http_status = stop.code, stop.status
        summary = ", ".join(f"{k} {counts[k]}" for k in sorted(counts))
        res.error_message = (
            f"{cause}; listed {len(entries)}; detail requests {used}/{budget}; descriptions: {summary}"
            + (f"; failures: {', '.join(failures[:10])}" if failures else "")
        )[:500]
        _stamp(res)
        return res

    def _map(
        self,
        j: Any,
        source: SourceConfig,
        company: str,
        now: datetime,
        listing_only: bool = False,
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
        text = None
        if not listing_only and isinstance(j.get("content"), str):
            text = html_to_text(j.get("content"))
        if text:
            limitations: list[str] = []
        else:
            limitations = [] if listing_only else [LIMITATION["missing"]]
        _region, other_board = viewer_region(str(j["absolute_url"]), source.site_token)
        if other_board:
            limitations.append(other_board)
        return {
            "schema_version": "1.0",
            "source": source_block(self.provider, source.site_token, "ok", now, 0, None),
            "external_job_id": str(j["id"]),
            "canonical_key": f"greenhouse:{source.site_token}:{j['id']}",
            "company": company,
            "title": str(j["title"]).strip()[:300],
            "location": normalize_location(loc.get("name")) if loc.get("name") else None,
            "original_url": str(j["absolute_url"]),
            "description_text": text,
            "internship_type": classify_internship(str(j["title"])),
            "last_observed_at": now.isoformat().replace("+00:00", "Z"),
            "limitations": limitations,
        }


def _updated_at(j: Any) -> str | None:
    v = j.get("updated_at") if isinstance(j, dict) else None
    return str(v) if v else None


def _stamp(res: SourceRunResult) -> None:
    for rec in res.items:
        rec["source"]["count"] = len(res.items)
        rec["source"]["status"] = res.status
        rec["source"]["error"] = res.error_message[:500] if res.error_message else None
