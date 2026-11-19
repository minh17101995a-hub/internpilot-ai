"""Greenhouse boards on the EU viewer domain (P4.1): one documented API host, same identity, same safeguards.

Fictional board "acmeeu" with jobs on job-boards.eu.greenhouse.io. No network: a fake transport records every request.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime

import pytest

from internpilot.net import HttpResponse, SafeHttpClient
from internpilot.pipeline.identity import job_identity
from internpilot.sources import GreenhouseAdapter, SourceConfig, validate_job_record
from internpilot.sources.greenhouse import BoardRefError, parse_board_ref

NOW = datetime(2026, 11, 19, 1, 0, tzinfo=UTC)
EU = "https://job-boards.eu.greenhouse.io/acmeeu/jobs/"
BOARD = {"jobs": [
    {"id": 5100000101, "title": "Growth Operations Intern", "updated_at": "2026-11-10T09:00:00Z", "location": {"name": "Singapore"},
     "absolute_url": EU + "5100000101",
     "content": "&lt;p&gt;Support VIP client operations &amp;amp; reporting.&lt;/p&gt;&lt;h3&gt;What we&amp;rsquo;re looking for&lt;/h3&gt;"
                "&lt;ul&gt;&lt;li&gt;Spreadsheets&lt;/li&gt;&lt;/ul&gt;"},
    {"id": 5100000102, "title": "Sales Intern", "updated_at": "2026-11-11T09:00:00Z", "location": {"name": "Singapore"},
     "absolute_url": EU + "5100000102", "content": "&lt;p&gt;Lead generation.&lt;/p&gt;"},
    {"id": 5100000103, "title": "Analyst", "location": {"name": "Remote"},
     "absolute_url": "https://job-boards.eu.greenhouse.io/otherboard/jobs/5100000103", "content": "&lt;p&gt;x&lt;/p&gt;"},
], "meta": {"total": 3}}


def client(responses: dict[str, list[tuple[int, object]]], seen: list[str], sleeps: list[float] | None = None) -> SafeHttpClient:
    def transport(url, headers, timeout):
        seen.append(url)
        status, body = responses[url].pop(0) if len(responses[url]) > 1 else responses[url][0]
        return HttpResponse(status, {}, json.dumps(body).encode(), url)

    return SafeHttpClient(allowlist=frozenset({"boards-api.greenhouse.io"}), transport=transport, resolver=lambda h: ["8.8.8.8"],
                          sleep=(sleeps.append if sleeps is not None else (lambda s: None)), min_interval=0)


FULL = "https://boards-api.greenhouse.io/v1/boards/acmeeu/jobs?content=true"


@pytest.mark.parametrize(("ref", "expected"), [
    ("acmeeu", ("acmeeu", None)),
    ("https://job-boards.eu.greenhouse.io/acmeeu", ("acmeeu", "eu")),
    ("https://job-boards.eu.greenhouse.io/acmeeu/jobs/5100000101?gh_src=x", ("acmeeu", "eu")),
    ("https://job-boards.greenhouse.io/acme", ("acme", "us")),
    ("https://boards.greenhouse.io/embed/job_board?for=acme", ("acme", "us")),
])
def test_board_references_on_the_us_and_eu_viewer_domains(ref, expected) -> None:
    assert parse_board_ref(ref) == expected


@pytest.mark.parametrize("ref", ["http://job-boards.eu.greenhouse.io/acmeeu", "https://job-boards.eu.greenhouse.io.evil.test/acmeeu",
                                 "https://evil.test/acmeeu", "https://user:pw@job-boards.eu.greenhouse.io/acmeeu",
                                 "https://job-boards.eu.greenhouse.io/", "Acme EU!", ""])
def test_anything_else_is_refused(ref) -> None:
    with pytest.raises(BoardRefError):
        parse_board_ref(ref)


def test_an_eu_board_is_read_from_the_documented_api_host_with_the_same_identity() -> None:
    seen: list[str] = []
    token, region = parse_board_ref("https://job-boards.eu.greenhouse.io/acmeeu")
    src = SourceConfig("s-eu", "greenhouse", token, {"company_name": "Acme EU", "region": region})
    res = GreenhouseAdapter().discover(src, client({FULL: [(200, BOARD)]}, seen), NOW)
    assert seen == [FULL]                                               # one GET, documented host, no EU API host
    assert res.status == "ok" and [r["canonical_key"] for r in res.items] == [
        "greenhouse:acmeeu:5100000101", "greenhouse:acmeeu:5100000102", "greenhouse:acmeeu:5100000103"]
    assert all(not validate_job_record(r) for r in res.items)
    first = res.items[0]
    assert first["original_url"] == EU + "5100000101" and res.meta["5100000101"]["viewer_region"] == "eu"
    assert first["description_text"].startswith("Support VIP client operations & reporting.")      # entities decoded
    assert "What we’re looking for" in first["description_text"] and "Spreadsheets" in first["description_text"]
    # the job entered by its EU viewer URL (with a tracking parameter) has the same identity as the adapter's record
    assert job_identity("Acme EU", None, "Singapore", EU + "5100000101?gh_src=newsletter").canonical_key == first["canonical_key"]
    other = res.items[2]
    assert other["limitations"] == ["absolute_url names another board (otherboard)"]               # recorded, not re-assigned


def test_transient_errors_are_retried_a_bounded_number_of_times() -> None:
    seen: list[str] = []
    sleeps: list[float] = []
    flaky = {FULL: [(503, {}), (503, {}), (200, BOARD)]}
    res = GreenhouseAdapter().discover(SourceConfig("s", "greenhouse", "acmeeu"), client(flaky, seen, sleeps), NOW)
    assert res.status == "ok" and len(seen) == 3 and len(sleeps) == 2                    # two retries, then success
    seen2: list[str] = []
    down = GreenhouseAdapter().discover(SourceConfig("s", "greenhouse", "acmeeu"), client({FULL: [(503, {})]}, seen2), NOW)
    assert down.status == "failed" and down.items == [] and 1 < len(seen2) <= 4             # gives up; nothing stored
    limited = GreenhouseAdapter().discover(SourceConfig("s", "greenhouse", "acmeeu"), client({FULL: [(429, {})]}, []), NOW)
    assert limited.status == "blocked" and limited.error_code == "RATE_LIMITED"
    missing = GreenhouseAdapter().discover(SourceConfig("s", "greenhouse", "acmeeu"), client({FULL: [(404, {})]}, []), NOW)
    assert missing.status == "failed" and missing.items == [] and missing.http_status == 404
