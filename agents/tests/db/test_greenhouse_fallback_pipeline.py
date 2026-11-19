"""Greenhouse fallback through the real persistence path (local PostgreSQL harness, rolled back per test).

Covers: listing-only records stored with provenance, unchanged descriptions not re-fetched, stored descriptions never
erased by listing-only rescans, changed postings re-fetched, partial reasons recorded, misses counted only for complete
listings, no duplicates, and no application side effects. Network is faked; nothing talks to Greenhouse or Lever.
"""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime, timedelta

from internpilot.config import Settings
from internpilot.net import HttpResponse, SafeHttpClient
from internpilot.scan import run_scan

A = uuid.UUID("dddddddd-dddd-4ddd-8ddd-ddddddddddd4")
NOW = datetime(2026, 10, 25, 0, 0, tzinfo=UTC)
TOKEN = "examplecorp"
FULL = f"https://boards-api.greenhouse.io/v1/boards/{TOKEN}/jobs?content=true"
LISTING = f"https://boards-api.greenhouse.io/v1/boards/{TOKEN}/jobs"
CAP = 64 * 1024
LIVE = Settings(ENABLE_REAL_JOB_FETCH=True, WORKER_MODE="live_readonly")       # both switches: the one live-read rule


def detail_url(i: int) -> str:
    return f"{LISTING}/{i}"


def job(i: int, title: str, loc: str | None, updated: str = "U1") -> dict:
    j = {
        "id": i,
        "title": title,
        "absolute_url": f"https://boards.greenhouse.io/{TOKEN}/jobs/{i}",
        "updated_at": updated,
    }
    if loc is not None:
        j["location"] = {"name": loc}
    return j


def detail(i: int, text: str = "Description") -> dict:
    return {"id": i, "content": f"&lt;p&gt;{text} {i}&lt;/p&gt;"}


OVERSIZED = json.dumps({"jobs": [{"id": 0, "content": "x" * (CAP + 10)}]}).encode()


class Fake:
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
        body = r if isinstance(r, bytes) else json.dumps(r).encode()
        return HttpResponse(200, {}, body, url)

    def client(self) -> SafeHttpClient:
        return SafeHttpClient(
            allowlist=frozenset({"boards-api.greenhouse.io", "api.lever.co"}),
            transport=self.transport,
            resolver=lambda h: ["8.8.8.8"],
            sleep=lambda s: None,
            min_interval=0,
            max_bytes=CAP,
        )

    def details(self) -> list[str]:
        return [c for c in self.calls if c.startswith(LISTING + "/")]


def seed(conn, provider="greenhouse", token=TOKEN, config=None):
    conn.execute(
        "insert into auth.users(id,email) values (%s,'d@example.test') on conflict do nothing", (A,)
    )
    conn.execute("insert into public.app_owner(owner_id) values (%s) on conflict do nothing", (A,))
    return conn.execute(
        "insert into public.job_sources(owner_id, provider, site_token, enabled, config) values (%s,%s,%s,true,%s::jsonb) returning id",
        (A, provider, token, json.dumps(config or {"company_name": "Example"})),
    ).fetchone()[0]


def rows(conn):
    return {
        r[0]: {
            "desc": r[1],
            "meta": r[2],
            "misses": r[3],
            "status": r[4],
            "type": r[5],
            "loc": r[6],
        }
        for r in conn.execute(
            "select external_job_id, description_text, raw_metadata, consecutive_misses, status, internship_type, location "
            "from public.jobs where owner_id=%s",
            (A,),
        ).fetchall()
    }


LISTING_4 = {
    "jobs": [
        job(1, "Data Science Intern", "Singapore"),
        job(2, "AI Engineer", "Remote - APAC"),
        job(3, "Account Executive", None),
        job(4, "Graduate Analyst", "London"),
    ]
}


def routes_4(**extra):
    r: dict[str, object] = {FULL: OVERSIZED, LISTING: LISTING_4}
    r.update({detail_url(i): detail(i) for i in (1, 2, 4)})
    r.update(extra)
    return r


def test_fallback_persists_listing_only_records_with_provenance(db):
    sid = seed(db)
    f = Fake(routes_4())
    s = run_scan(db, LIVE, A, "scan_manual", "g1", client=f.client(), now=NOW)
    assert s.status == "success" and s.sources[0].inserted == 4
    assert f.details() == [detail_url(1), detail_url(2), detail_url(4)], (
        "tier 3 (Account Executive) not fetched"
    )
    r = rows(db)
    assert set(r) == {"1", "2", "3", "4"}
    assert r["1"]["desc"] == "Description 1" and r["3"]["desc"] is None
    assert {k: v["meta"]["jd_status"] for k, v in r.items()} == {
        "1": "fetched",
        "2": "fetched",
        "3": "not_fetched",
        "4": "fetched",
    }
    assert {k: v["meta"]["location_signal"] for k, v in r.items()} == {
        "1": "singapore",
        "2": "regional",
        "3": "unknown",
        "4": "elsewhere",
    }
    assert r["3"]["loc"] is None, "unknown location stays unknown"
    assert r["3"]["type"] == "unknown" and r["2"]["type"] == "unknown", (
        "listings are not labelled internships"
    )
    assert all(
        v["meta"]["fetch_mode"] == "listing_fallback" and v["meta"]["provider"] == "greenhouse"
        for v in r.values()
    )
    assert r["1"]["meta"]["jd_source_updated_at"] == "U1"
    assert all(v["meta"]["synthetic"] is False for v in r.values()), (
        "real-board records are not synthetic"
    )
    src = db.execute(
        "select last_status, last_error from public.job_sources where id=%s", (sid,)
    ).fetchone()
    assert src[0] == "ok" and src[1] is None
    note = db.execute(
        "select metadata->>'note' from public.audit_events where owner_id=%s and event_type='source_scanned'",
        (A,),
    ).fetchone()[0]
    assert "listing fallback" in note and "not_fetched 1" in note


def test_rescan_skips_unchanged_and_never_erases_stored_descriptions(db):
    seed(db)
    run_scan(db, LIVE, A, "scan_manual", "g1", client=Fake(routes_4()).client(), now=NOW)
    # second run: same updated_at everywhere; any detail request would now 404
    f2 = Fake({FULL: OVERSIZED, LISTING: LISTING_4})
    s2 = run_scan(
        db, LIVE, A, "scan_manual", "g2", client=f2.client(), now=NOW + timedelta(hours=1)
    )
    assert f2.details() == [], "unchanged descriptions are not re-fetched"
    assert s2.status == "success" and s2.sources[0].inserted == 0
    r = rows(db)
    assert r["1"]["desc"] == "Description 1" and r["2"]["desc"] == "Description 2", (
        "stored descriptions kept"
    )
    assert r["1"]["meta"]["jd_status"] == "unchanged" and r["1"]["meta"]["jd_preserved"] is True
    assert r["1"]["meta"]["jd_source_updated_at"] == "U1", (
        "freshness marker survives a listing-only rescan"
    )
    assert "kept from an earlier scan" in r["1"]["meta"]["limitations"][0]
    assert len(r) == 4


def test_listing_only_record_does_not_erase_description_even_when_not_selected(db):
    """Description stored earlier; later the per-run limit is 0 and updated_at changed: kept, marked limit_reached."""
    sid = seed(db)
    run_scan(db, LIVE, A, "scan_manual", "g1", client=Fake(routes_4()).client(), now=NOW)
    db.execute(
        "update public.job_sources set config='{\"max_detail_fetches\": 0}'::jsonb where id=%s",
        (sid,),
    )
    changed = {"jobs": [job(1, "Data Science Intern", "Singapore", updated="U2")]}
    run_scan(
        db,
        LIVE,
        A,
        "scan_manual",
        "g2",
        client=Fake({FULL: OVERSIZED, LISTING: changed}).client(),
        now=NOW,
    )
    r = rows(db)
    assert r["1"]["desc"] == "Description 1"
    assert r["1"]["meta"]["jd_status"] == "limit_reached" and r["1"]["meta"]["jd_preserved"] is True


def test_changed_posting_is_refetched_and_updated(db):
    seed(db)
    run_scan(db, LIVE, A, "scan_manual", "g1", client=Fake(routes_4()).client(), now=NOW)
    changed = {
        "jobs": [job(1, "Data Science Intern", "Singapore", updated="U2")] + LISTING_4["jobs"][1:]
    }
    f2 = Fake({FULL: OVERSIZED, LISTING: changed, detail_url(1): detail(1, "Revised")})
    run_scan(db, LIVE, A, "scan_manual", "g2", client=f2.client(), now=NOW + timedelta(hours=1))
    assert f2.details() == [detail_url(1)]
    r = rows(db)
    assert r["1"]["desc"] == "Revised 1" and r["1"]["meta"]["jd_source_updated_at"] == "U2"
    assert r["1"]["meta"].get("jd_preserved") is None


def test_limit_reached_run_is_partial_with_reason_and_still_counts_misses(db):
    sid = seed(db, config={"company_name": "Example", "max_detail_fetches": 1})
    first = {
        "jobs": [
            job(1, "Intern A", "Singapore"),
            job(2, "Intern B", "Singapore"),
            job(3, "Sales", None),
        ]
    }
    f = Fake({FULL: OVERSIZED, LISTING: first, detail_url(1): detail(1), detail_url(2): detail(2)})
    s = run_scan(db, LIVE, A, "scan_manual", "g1", client=f.client(), now=NOW)
    assert s.status == "partial" and len(f.details()) == 1
    st, err = db.execute(
        "select last_status, last_error from public.job_sources where id=%s", (sid,)
    ).fetchone()
    assert st == "partial" and "limit_reached 1" in err and "detail requests 1/1" in err
    assert rows(db)["2"]["meta"]["jd_status"] == "limit_reached"
    # posting 3 disappears from a complete listing; the run is partial (descriptions) but the listing is complete
    # (intern 2 and new intern 4 both need a description, the limit is 1 → this run is partial again)
    second = {
        "jobs": [
            job(1, "Intern A", "Singapore"),
            job(2, "Intern B", "Singapore"),
            job(4, "Intern C", "Singapore"),
        ]
    }
    s2 = run_scan(
        db,
        LIVE,
        A,
        "scan_manual",
        "g2",
        client=Fake(
            {FULL: OVERSIZED, LISTING: second, detail_url(2): detail(2), detail_url(4): detail(4)}
        ).client(),
        now=NOW,
    )
    assert s2.status == "partial", "precondition: descriptions incomplete in this run"
    assert rows(db)["3"]["misses"] == 1, "complete listing: the absent posting counts as a miss"


def test_incomplete_listing_never_counts_misses(db):
    """Lever mid-pagination failure: partial listing → absent postings are not counted as missing."""
    seed(db, provider="lever", token="acme", config={})
    base = "https://api.lever.co/v0/postings/acme"
    page0 = [
        {"id": f"p{i}", "text": "Intern", "hostedUrl": f"https://jobs.lever.co/acme/{i}"}
        for i in range(100)
    ]
    page1 = [{"id": "q1", "text": "Intern", "hostedUrl": "https://jobs.lever.co/acme/q1"}]
    ok = Fake(
        {f"{base}?mode=json&limit=100&skip=0": page0, f"{base}?mode=json&limit=100&skip=100": page1}
    )
    run_scan(db, LIVE, A, "scan_manual", "l1", client=ok.client(), now=NOW)
    down = HttpResponse(503, {}, b"{}", "")
    broken = Fake(
        {f"{base}?mode=json&limit=100&skip=0": page0, f"{base}?mode=json&limit=100&skip=100": down}
    )
    s = run_scan(db, LIVE, A, "scan_manual", "l2", client=broken.client(), now=NOW)
    assert s.status == "partial"
    assert rows(db)["q1"]["misses"] == 0, "a partial listing must not count q1 as missing"


def test_repeated_fallback_scans_create_no_duplicates_and_no_applications(db):
    seed(db)
    for i in range(5):
        run_scan(
            db,
            LIVE,
            A,
            "scan_manual",
            f"g{i}",
            client=Fake(routes_4()).client(),
            now=NOW + timedelta(hours=i),
        )
    assert db.execute("select count(*) from public.jobs where owner_id=%s", (A,)).fetchone()[0] == 4
    dupes = db.execute(
        "select count(*) from (select source_id, external_job_id from public.jobs group by 1,2 having count(*)>1) d"
    ).fetchone()[0]
    assert dupes == 0
    for table in ("applications", "application_packages", "approvals"):
        assert (
            db.execute(f"select count(*) from public.{table} where owner_id=%s", (A,)).fetchone()[0]
            == 0
        )
    assert (
        db.execute(
            "select count(*) from public.work_items where kind='execute_application'"
        ).fetchone()[0]
        == 0
    )


def test_live_greenhouse_still_blocked_without_real_fetch_flag(db):
    seed(db)
    f = Fake(routes_4())
    s = run_scan(db, Settings(), A, "scan_manual", "g0", client=f.client(), now=NOW)
    assert f.calls == [] and s.sources[0].status == "blocked"
