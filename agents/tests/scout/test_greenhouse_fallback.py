"""Bounded Greenhouse fallback (P2-03 readiness): oversize board → listing + selective descriptions.

All network is faked through SafeHttpClient's transport, so the real size cap, allowlist, SSRF guard, retries and
GET-only behaviour are exercised. No test talks to Greenhouse.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from urllib.parse import urlsplit

import pytest

from internpilot.net import HttpResponse, SafeHttpClient
from internpilot.sources import GreenhouseAdapter, LeverAdapter, SourceConfig, validate_job_record
from internpilot.sources.base import JD_STATUSES
from internpilot.sources.greenhouse import MAX_DETAIL_FETCHES
from internpilot.text import detail_priority, location_signal

NOW = datetime(2026, 10, 25, 0, 0, tzinfo=UTC)
TOKEN = "examplecorp"
FULL = f"https://boards-api.greenhouse.io/v1/boards/{TOKEN}/jobs?content=true"
LISTING = f"https://boards-api.greenhouse.io/v1/boards/{TOKEN}/jobs"
CAP = 64 * 1024  # small cap for tests; production uses net.MAX_BYTES (5 MB), unchanged


def detail_url(job_id: int | str) -> str:
    return f"{LISTING}/{job_id}"


def job(job_id: int, title: str, loc: str | None = "Singapore", updated: str | None = "U1") -> dict:
    j: dict = {
        "id": job_id,
        "title": title,
        "absolute_url": f"https://boards.greenhouse.io/{TOKEN}/jobs/{job_id}",
    }
    if loc is not None:
        j["location"] = {"name": loc}
    if updated is not None:
        j["updated_at"] = updated
    return j


def detail(job_id: int, text: str = "Role description.") -> dict:
    return {"id": job_id, "content": f"&lt;p&gt;{text} #{job_id}&lt;/p&gt;"}


class Fake:
    """Routes GETs to canned responses; records every URL requested (in order)."""

    def __init__(self, routes: dict[str, object]):
        self.routes = routes
        self.calls: list[str] = []

    def transport(self, url, headers, timeout):
        self.calls.append(url)
        r = self.routes.get(url)
        if r is None:
            return HttpResponse(404, {}, b"{}", url)
        if isinstance(r, HttpResponse):
            return r
        if isinstance(r, bytes):
            return HttpResponse(200, {}, r, url)
        return HttpResponse(200, {}, json.dumps(r).encode(), url)

    def client(self) -> SafeHttpClient:
        return SafeHttpClient(
            allowlist=frozenset({"boards-api.greenhouse.io", "api.lever.co"}),
            transport=self.transport,
            resolver=lambda h: ["8.8.8.8"],
            sleep=lambda s: None,
            min_interval=0,
            max_bytes=CAP,
        )


def oversized() -> bytes:
    return json.dumps({"jobs": [{"id": 1, "content": "x" * (CAP + 10)}]}).encode()


def src(config: dict | None = None, known: dict | None = None) -> SourceConfig:
    return SourceConfig(
        "s1",
        "greenhouse",
        TOKEN,
        config or {"company_name": "Example"},
        known_descriptions=known or {},
    )


def by_id(res):
    return {r["external_job_id"]: r for r in res.items}


# ---- boards that fit keep the single full request -----------------------------------------------------------------
def test_board_within_cap_uses_single_full_request():
    f = Fake(
        {FULL: {"jobs": [{**job(1, "Data Intern"), "content": "&lt;p&gt;Intern role&lt;/p&gt;"}]}}
    )
    res = GreenhouseAdapter().discover(src(), f.client(), NOW)
    assert f.calls == [FULL]
    assert res.status == "ok" and len(res.items) == 1
    assert res.meta["1"]["fetch_mode"] == "full_board" and res.meta["1"]["jd_status"] == "included"
    assert res.meta["1"]["jd_source_updated_at"] == "U1"
    assert res.items[0]["description_text"] == "Intern role"


# ---- oversized board → listing fallback --------------------------------------------------------------------------
def test_oversized_board_falls_back_and_keeps_every_valid_posting():
    listing = {
        "jobs": [
            job(1, "Data Science Intern", "Singapore"),  # tier 0, SG
            job(2, "Graduate Analyst", "London"),  # tier 1, elsewhere
            job(3, "AI Product Strategy Lead", "Singapore"),  # tier 2 (seniority marker)
            job(4, "Software Engineer", "Singapore"),  # tier 3 → listing only
            job(5, "Account Executive", None),  # tier 3, location unknown → listing only
            job(6, "Growth Marketing Associate", "Remote - APAC"),  # tier 1, regional
            {"id": 7, "title": "", "absolute_url": "https://x"},  # unmappable → invalid
        ]
    }
    routes: dict[str, object] = {FULL: oversized(), LISTING: listing}
    for i in (1, 2, 3, 6):
        routes[detail_url(i)] = detail(i)
    f = Fake(routes)
    res = GreenhouseAdapter().discover(src(), f.client(), NOW)

    # request order: full (refused by cap) → listing → details by tier, then Singapore/regional first
    assert f.calls == [FULL, LISTING, detail_url(1), detail_url(6), detail_url(2), detail_url(3)]
    items = by_id(res)
    assert set(items) == {"1", "2", "3", "4", "5", "6"}, "every valid posting is stored"
    assert len(res.invalid) == 1
    st = {k: v["jd_status"] for k, v in res.meta.items()}
    assert st == {
        "1": "fetched",
        "2": "fetched",
        "3": "fetched",
        "4": "not_fetched",
        "5": "not_fetched",
        "6": "fetched",
    }
    assert all(m["fetch_mode"] == "listing_fallback" for m in res.meta.values())
    assert items["1"]["description_text"] == "Role description. #1"
    assert items["4"]["description_text"] is None and "listing-only" in items["4"]["limitations"][0]
    assert items["5"]["location"] is None, (
        "unknown location is kept as unknown, never assumed Singapore"
    )
    assert items["4"]["internship_type"] == "unknown", (
        "a listing is not represented as an internship"
    )
    assert (
        res.meta["1"]["jd_source_updated_at"] == "U1"
        and res.meta["4"]["jd_source_updated_at"] is None
    )
    # an unmappable entry makes the run partial and the listing not authoritative for misses
    assert res.status == "partial" and res.listing_complete is False
    assert "listing fallback" in (res.error_message or "")
    for r in res.items:
        assert validate_job_record(r) == []
        assert r["source"]["status"] == "partial" and r["source"]["count"] == 6
    assert set(st.values()) <= set(JD_STATUSES)


def test_clean_fallback_run_is_ok_and_listing_complete():
    f = Fake(
        {
            FULL: oversized(),
            LISTING: {"jobs": [job(1, "Intern"), job(2, "Sales")]},
            detail_url(1): detail(1),
        }
    )
    res = GreenhouseAdapter().discover(src(), f.client(), NOW)
    assert res.status == "ok" and res.listing_complete is True
    assert res.meta["2"]["jd_status"] == "not_fetched", (
        "deprioritised titles do not make a run partial"
    )


# ---- the 50-request limit -----------------------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("configured", "expected_requests"), [(None, 50), (500, 50), (5, 5), (-3, 0), ("x", 50)]
)
def test_detail_requests_are_capped_per_board_per_run(configured, expected_requests):
    jobs = [job(i, f"Summer Intern {i}") for i in range(1, 61)]
    routes: dict[str, object] = {FULL: oversized(), LISTING: {"jobs": jobs}}
    routes.update({detail_url(i): detail(i) for i in range(1, 61)})
    f = Fake(routes)
    cfg = {"company_name": "Example"} | (
        {} if configured is None else {"max_detail_fetches": configured}
    )
    res = GreenhouseAdapter().discover(src(cfg), f.client(), NOW)
    details = [c for c in f.calls if c.startswith(LISTING + "/")]
    assert len(details) == expected_requests <= MAX_DETAIL_FETCHES
    st = [m["jd_status"] for m in res.meta.values()]
    assert st.count("fetched") == expected_requests
    assert st.count("limit_reached") == 60 - expected_requests
    assert res.status == "partial" and res.listing_complete is True
    limited = [
        r for r in res.items if res.meta[r["external_job_id"]]["jd_status"] == "limit_reached"
    ]
    assert all("request limit reached" in r["limitations"][0] for r in limited)
    assert f"detail requests {expected_requests}/" in (res.error_message or "")


# ---- freshness: do not re-fetch unchanged descriptions ------------------------------------------------------------
def test_unchanged_descriptions_are_not_refetched():
    jobs = [
        job(1, "Intern A", updated="U1"),  # stored at U1 → unchanged, no request
        job(2, "Intern B", updated="U2"),  # stored at U1 → changed → re-fetch
        job(3, "Intern C", updated="U1"),  # stored but freshness unknown → re-fetch
        job(4, "Intern D", updated=None),  # listing lacks updated_at → cannot verify → re-fetch
        job(5, "Intern E", updated="U1"),  # not stored → fetch
    ]
    routes: dict[str, object] = {FULL: oversized(), LISTING: {"jobs": jobs}}
    routes.update({detail_url(i): detail(i) for i in range(1, 6)})
    f = Fake(routes)
    known = {"1": "U1", "2": "U1", "3": None, "4": "U1"}
    res = GreenhouseAdapter().discover(src(known=known), f.client(), NOW)
    assert detail_url(1) not in f.calls
    assert [c for c in f.calls if c.startswith(LISTING + "/")] == [
        detail_url(i) for i in (2, 3, 4, 5)
    ]
    assert res.meta["1"]["jd_status"] == "unchanged" and by_id(res)["1"]["description_text"] is None
    assert "stored description is current" in by_id(res)["1"]["limitations"][0]
    assert res.status == "ok", "unchanged descriptions are complete, not partial"


# ---- failures -----------------------------------------------------------------------------------------------------
def test_single_detail_failure_is_isolated_and_marks_partial():
    routes: dict[str, object] = {
        FULL: oversized(),
        LISTING: {"jobs": [job(1, "Intern A"), job(2, "Intern B")]},
    }
    routes[detail_url(2)] = detail(2)  # detail 1 → 404 from the fake
    f = Fake(routes)
    res = GreenhouseAdapter().discover(src(), f.client(), NOW)
    assert res.meta["1"]["jd_status"] == "fetch_failed" and res.meta["2"]["jd_status"] == "fetched"
    assert by_id(res)["1"]["limitations"] == ["description fetch failed: SOURCE_UNAVAILABLE"]
    assert res.status == "partial" and res.error_code is None
    assert "1:SOURCE_UNAVAILABLE" in (res.error_message or "")


def test_detail_without_description_is_fetch_failed():
    f = Fake({FULL: oversized(), LISTING: {"jobs": [job(1, "Intern")]}, detail_url(1): {"id": 1}})
    res = GreenhouseAdapter().discover(src(), f.client(), NOW)
    assert res.meta["1"]["jd_status"] == "fetch_failed" and res.status == "partial"


def test_rate_limit_stops_further_detail_requests():
    throttle = HttpResponse(429, {"retry-after": "0"}, b"{}", detail_url(1))
    routes: dict[str, object] = {
        FULL: oversized(),
        LISTING: {"jobs": [job(1, "Intern A"), job(2, "Intern B"), job(3, "Intern C")]},
        detail_url(1): throttle,
        detail_url(2): detail(2),
        detail_url(3): detail(3),
    }
    f = Fake(routes)
    res = GreenhouseAdapter().discover(src(), f.client(), NOW)
    assert f.calls.count(detail_url(1)) == 3, "bounded retries (3) honoured"
    assert detail_url(2) not in f.calls and detail_url(3) not in f.calls
    assert [res.meta[k]["jd_status"] for k in ("1", "2", "3")] == [
        "fetch_failed",
        "fetch_deferred",
        "fetch_deferred",
    ]
    assert res.status == "partial" and res.error_code == "RATE_LIMITED"
    assert len(res.items) == 3, "listings are still stored"


def test_listing_failure_after_size_cap_reports_failed_not_zero():
    down = HttpResponse(503, {}, b"{}", LISTING)
    f = Fake({FULL: oversized(), LISTING: down})
    res = GreenhouseAdapter().discover(src(), f.client(), NOW)
    assert res.status == "failed" and res.items == [] and res.error_code == "SOURCE_UNAVAILABLE"
    assert "listing fallback" in (res.error_message or "")


def test_other_invalid_responses_do_not_trigger_fallback():
    f = Fake({FULL: b"not json"})
    res = GreenhouseAdapter().discover(src(), f.client(), NOW)
    assert f.calls == [FULL] and res.status == "failed" and res.error_code == "INVALID_RESPONSE"


def test_blocked_board_is_not_retried_as_listing():
    f = Fake({FULL: HttpResponse(403, {}, b"{}", FULL)})
    res = GreenhouseAdapter().discover(src(), f.client(), NOW)
    assert f.calls == [FULL] and res.status == "blocked"


# ---- safety: GET-only, documented read endpoints only -------------------------------------------------------------
def test_only_documented_public_read_endpoints_are_requested():
    jobs = [
        job(i, t)
        for i, t in enumerate(["Intern", "AI Engineer", "Sales", "Growth Analyst"], start=1)
    ]
    routes: dict[str, object] = {FULL: oversized(), LISTING: {"jobs": jobs}}
    routes.update({detail_url(i): detail(i) for i in range(1, 5)})
    f = Fake(routes)
    client = f.client()
    GreenhouseAdapter().discover(src(), client, NOW)
    for url in f.calls:
        parts = urlsplit(url)
        assert parts.scheme == "https" and parts.hostname == "boards-api.greenhouse.io"
        assert parts.path.startswith(f"/v1/boards/{TOKEN}/jobs")
        assert parts.query in ("", "content=true")
        assert "questions" not in url and "applications" not in url
    assert not hasattr(client, "post") and not hasattr(client, "put")


# ---- Lever: page limit is reported, never a silent truncation ----------------------------------------------------
def test_lever_reports_partial_when_page_limit_reached(monkeypatch):
    from internpilot.sources import lever

    monkeypatch.setattr(lever, "MAX_PAGES", 2)
    base = "https://api.lever.co/v0/postings/acme"

    def page(n: int) -> list[dict]:
        return [
            {
                "id": f"p{n}-{i}",
                "text": "Intern",
                "hostedUrl": f"https://jobs.lever.co/acme/{n}-{i}",
            }
            for i in range(lever.PAGE)
        ]

    f = Fake(
        {
            f"{base}?mode=json&limit=100&skip=0": page(0),
            f"{base}?mode=json&limit=100&skip=100": page(1),
        }
    )
    res = LeverAdapter().discover(SourceConfig("s2", "lever", "acme", {}), f.client(), NOW)
    assert len(res.items) == 200 and res.status == "partial"
    assert "more may exist" in (res.error_message or "")
    assert (
        res.meta["p0-0"]["fetch_mode"] == "paginated" and res.meta["p0-0"]["jd_status"] == "missing"
    )


# ---- helpers ------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("loc", "signal"),
    [
        ("Singapore", "singapore"),
        ("Singapore; London; New York", "singapore"),
        ("SG - Hybrid", "singapore"),
        ("Remote - APAC", "regional"),
        ("Asia Pacific", "regional"),
        ("Southeast Asia", "regional"),
        ("Remote", "remote_unspecified"),
        (None, "unknown"),
        ("   ", "unknown"),
        ("Seattle, WA", "elsewhere"),
        ("San Francisco, CA", "elsewhere"),
    ],
)
def test_location_signal_uses_explicit_evidence_only(loc, signal):
    assert location_signal(loc) == signal


@pytest.mark.parametrize(
    ("title", "tier"),
    [
        ("Software Engineering Intern", 0),
        ("Summer Internship 2027 - Strategy", 0),
        ("Graduate Program - Data", 1),
        ("Associate Product Manager", 1),
        ("AI Research Engineer", 1),
        ("Product Strategy Analyst", 1),
        ("Growth Marketing Associate", 1),
        ("Innovation Analyst", 1),
        ("Senior AI Engineer", 2),
        ("Head of Growth", 2),
        ("Software Engineer", 3),
        ("Account Executive", 3),
    ],
)
def test_detail_priority_keeps_relevant_non_intern_titles_reachable(title, tier):
    assert detail_priority(title) == tier


# ---- synthetic benchmark generator ---------------------------------------------------------------------------------
def test_benchmark_generator_is_synthetic_schema_valid_and_bounded():
    from internpilot.sources import FixtureAdapter
    from internpilot.sources.fixture import MAX_GENERATED

    res = FixtureAdapter().discover(
        SourceConfig("b", "fixture", "synthetic-bench", {"generate": 250}), Fake({}).client(), NOW
    )
    assert res.status == "ok" and len(res.items) == 250 and res.fetched == 250
    assert len({r["external_job_id"] for r in res.items}) == 250
    assert all(
        r["company"] == "Example Benchmark Co"
        and r["original_url"].startswith("https://example.invalid/")
        for r in res.items
    )
    assert all(validate_job_record(r) == [] for r in res.items)
    assert sum(r["internship_type"] == "internship" for r in res.items) == 25
    big = FixtureAdapter().discover(
        SourceConfig("b", "fixture", "synthetic-bench", {"generate": 99999}), Fake({}).client(), NOW
    )
    assert len(big.items) == MAX_GENERATED
