"""Read-only P2 data breakdown (scripts/p2_hosted_validate.py --phase breakdown) against the migrated local schema.

Covers: intersection counts (Singapore AND internship), JD presence, missing-JD reasons, real/synthetic/manual split,
manual rows never counted as synthetic, synthetic-flag mismatch detection, and that nothing is written.
"""

from __future__ import annotations

import importlib.util
import json
import sys
import uuid
from pathlib import Path

import psycopg
import pytest

REPO = Path(__file__).resolve().parents[3]
O = uuid.UUID("cdcdcdcd-cdcd-4dcd-8dcd-cdcdcdcdcdcd")


@pytest.fixture()
def v():
    spec = importlib.util.spec_from_file_location("p2_validate_breakdown", REPO / "scripts" / "p2_hosted_validate.py")
    assert spec and spec.loader
    m = importlib.util.module_from_spec(spec)
    sys.modules["p2_validate_breakdown"] = m
    spec.loader.exec_module(m)
    m.RESULTS.clear()
    m.LINES.clear()
    return m


def _job(c, src, ext, *, title, loc_sig, it, desc, jd_status=None, synthetic=False, provider="greenhouse"):
    meta = {"provider": provider, "synthetic": synthetic, "location_signal": loc_sig}
    if jd_status:
        meta["jd_status"] = jd_status
        meta["fetch_mode"] = "listing_fallback"
    c.execute(
        "insert into public.jobs(owner_id, source_id, external_job_id, canonical_key, employer, title, location, original_url,"
        " description_text, status, internship_type, raw_metadata) values (%s,%s,%s,%s,'Acme',%s,'x','https://example.test/j',%s,'open',%s,%s)",
        (O, src, ext, f"k-{src}-{ext}", title, desc, it, json.dumps(meta)),
    )


@pytest.fixture()
def seeded(pg_dsn):
    with psycopg.connect(pg_dsn, autocommit=True) as c:
        c.execute("insert into auth.users(id,email) values (%s,'o@example.test') on conflict do nothing", (O,))
        c.execute("delete from public.app_owner")
        c.execute("insert into public.app_owner(owner_id) values (%s)", (O,))
        ids = {}
        for prov, tok in [("greenhouse", "acme"), ("fixture", "synthetic-board"), ("manual", "owner-added")]:
            ids[prov] = c.execute("insert into public.job_sources(owner_id, provider, site_token) values (%s,%s,%s) returning id", (O, prov, tok)).fetchone()[0]
        g, f, mn = ids["greenhouse"], ids["fixture"], ids["manual"]
        _job(c, g, "1", title="Data Intern", loc_sig="singapore", it="internship", desc="full JD " * 60)
        _job(c, g, "2", title="Strategy Intern", loc_sig="singapore", it="internship", desc=None, jd_status="limit_reached")
        _job(c, g, "3", title="Engineer", loc_sig="singapore", it="unknown", desc=None, jd_status="not_fetched")
        _job(c, g, "4", title="AI Intern", loc_sig="elsewhere", it="internship", desc="short JD")
        for i in range(12):  # the original 12-row synthetic board
            _job(c, f, f"5-{i}", title="Synthetic Intern", loc_sig="singapore", it="internship", desc="synthetic JD", synthetic=True, provider="fixture")
        _job(c, mn, "6", title="Manual Intern", loc_sig="singapore", it="internship", desc=None, provider="manual")
    yield
    with psycopg.connect(pg_dsn, autocommit=True) as c:
        c.execute("delete from public.jobs where owner_id=%s", (O,))
        c.execute("delete from public.job_sources where owner_id=%s", (O,))
        c.execute("delete from public.app_owner where owner_id=%s", (O,))


def _snapshot(dsn):
    with psycopg.connect(dsn, autocommit=True) as c:
        return c.execute("select count(*), md5(string_agg(j::text, '' order by j.id)) from public.jobs j").fetchone()


def test_breakdown_reports_intersection_jd_reasons_and_classes_read_only(pg_dsn, seeded, v):
    before = _snapshot(pg_dsn)
    with v.connect(pg_dsn) as conn:
        v.phase_breakdown(conn, expect_real=4)
        assert conn.info.transaction_status.name == "IDLE"
    assert _snapshot(pg_dsn) == before
    failed = [n for n, ok, _ in v.RESULTS if not ok]
    assert failed == [], failed
    out = "\n".join(v.LINES)
    # classes: manual is reported separately, never folded into synthetic
    assert "real (public ATS): 4" in out and "synthetic: 12" in out and "manual (unverified): 1" in out
    # intersection Singapore AND internship: real = greenhouse 1,2 + manual 6 (manual is not synthetic) ; synthetic = 5
    assert "TOTAL real=3 synthetic=12" in out
    # Singapore with JD: real SG rows = 1,2,3,6 → 4 rows, 1 with JD, 0 short
    assert "synthetic=False: 4 / 1 / 0" in out
    # missing-JD reasons are the recorded jd_status values; manual row has none recorded
    assert "jd_status=limit_reached fetch_mode=listing_fallback: 1 / 1" in out
    assert "jd_status=not_fetched fetch_mode=listing_fallback: 1 / 1" in out
    assert "jd_status=(not recorded) fetch_mode=(not recorded): 1 / 1" in out
    assert "no eligibility or fit inference" in out


def test_breakdown_flags_synthetic_flag_mismatch(pg_dsn, seeded, v):
    with psycopg.connect(pg_dsn, autocommit=True) as c:
        c.execute("update public.jobs set raw_metadata = raw_metadata || '{\"synthetic\": false}' where owner_id=%s and external_job_id='5-0'", (O,))
    with v.connect(pg_dsn) as conn:
        v.phase_breakdown(conn)
    assert [n for n, ok, _ in v.RESULTS if not ok] == ["stored synthetic flag agrees with source provider (fixture <=> synthetic=true)"]


def test_breakdown_queries_are_select_only(v):
    for name, sql in v.BREAKDOWN_QUERIES.items():
        assert not v._WRITE_WORDS.search(sql), name
        assert sql.lstrip().lower().startswith("with b as"), name
