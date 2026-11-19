"""Regression suite for the ten historical cases named in the InternPilot 2.0 brief (18 Nov 2026).

Each case in `cases.json` is a synthetic posting from a fictional employer that reproduces the decisive condition of
one historical case; the candidate is fictional too. No real posting text, employer, candidate data or application is
used, and nothing is submitted anywhere. The real records are checked separately by the private regression, whose
inputs never enter git (docs/v2/05_REGRESSION_TEST_REPORT.md).
"""

from __future__ import annotations

import hashlib
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from internpilot.cv.package import tailor_cv
from internpilot.cv.render import RenderError, tools_ready
from internpilot.cv.tailor import JobTarget
from internpilot.history import HistoryIndex, HistoryManifest
from internpilot.notify import DryRunSender
from internpilot.pipeline.policy import decide
from internpilot.pipeline.run import DiscoveredPosting, Store, run_daily
from internpilot.pipeline.state import State, TransitionError, transition
from internpilot.screening.decision import Posting, screen
from internpilot.screening.relevance import terms_for_cv

NOW = datetime(2026, 11, 19, 1, 0, tzinfo=UTC)
POSTING_CASES = ["product_intern_intake_unknown", "affiliate_bd_remote_first", "business_management_python_essential",
                 "sales_intern_partially_supported", "digital_marketing_end_after_availability",
                 "fintech_ventures_bachelor_wording", "product_data_analyst_mandarin_sql", "missing_official_jd"]
FICTIONAL_EMPLOYERS = {"Harbour Pay", "Lumen Exchange", "Quanta Capital", "Strait Pay", "Maison Belle", "Northgate Advisory", "Opal Labs"}
needs_tools = pytest.mark.skipif(not tools_ready(), reason="node/docx or LibreOffice not available")


def as_posting(case: dict[str, Any]) -> Posting:
    p = case["posting"]
    d = p["description"]
    return Posting(key=case["id"], employer=p["employer"], title=p["title"], description=d, location=p["location"],
                   location_signal=p["location_signal"], status="open", jd_verified=d is not None,
                   jd_snapshot_sha256=hashlib.sha256(d.encode()).hexdigest() if d else None, source_url=p["url"])


def test_the_fixture_file_covers_the_ten_cases_and_is_synthetic(v2_cases) -> None:
    assert sorted(c["case"] for c in v2_cases.values()) == list(range(1, 11))
    text = (Path(__file__).parent / "cases.json").read_text(encoding="utf-8")
    assert "Synthetic postings and fictional employers" in text
    # every employer is one of the invented names below; a real employer or person never enters this file
    assert {c["posting"]["employer"] for c in v2_cases.values()} == FICTIONAL_EMPLOYERS
    assert all(c["posting"]["url"].startswith("https://") for c in v2_cases.values())


@pytest.mark.parametrize("case_id", POSTING_CASES)
def test_cases_1_to_7_and_9_screen_as_recorded(case_id: str, v2_cases, v2_profile, v2_evidence) -> None:
    case = v2_cases[case_id]
    want = case["expect"]
    s = screen(as_posting(case), v2_profile, v2_evidence, NOW)
    d = decide(s.to_candidate())
    assert s.eligibility == want["eligibility"]
    assert d.state.value == want["state"] and d.auto_tailor is want["auto_tailor"]
    score = s.relevance.score
    if "min_score" in want:
        assert score is not None and score >= want["min_score"]
    if "max_score" in want:
        assert score is not None and score <= want["max_score"]
    for needle in want.get("hard_contains", []):
        assert any(needle in h for h in s.hard_conflicts), (needle, s.hard_conflicts)
    for needle in want.get("blocking_contains", []):
        assert any(needle in b for b in s.blocking), (needle, s.blocking)
    for needle in want.get("condition_contains", []):
        assert any(needle in c for c in s.conditions), (needle, s.conditions)
    # standing rules: the system never treats work authorisation as answered, and a blocked role is never auto-tailored
    assert any(c.id == "R-AUTH" and c.outcome == "unknown" for c in s.checks)
    if s.eligibility != "clear":
        assert d.auto_tailor is False


def test_case_7_mandatory_mandarin_can_never_be_shortlisted(v2_cases, v2_profile, v2_evidence) -> None:
    s = screen(as_posting(v2_cases["product_data_analyst_mandarin_sql"]), v2_profile, v2_evidence, NOW)
    assert s.language.result == "fail" and s.language.unmet_mandatory == ("chinese",)
    for actor in ("system", "owner"):
        with pytest.raises(TransitionError) as e:                           # no override reaches the shortlist
            transition("k", State.NEEDS_CONFIRMATION, State.SHORTLISTED, actor,  # type: ignore[arg-type]
                       {"evaluation_sha256": s.sha256(), "reason": "the owner would like to try anyway"}, NOW, hard_ineligible=True)
        assert e.value.code in ("HARD_ELIGIBILITY_CONFLICT", "OWNER_REQUIRED")


def _run(posts: list[DiscoveredPosting], tmp_path: Path, profile, registry, store: Store, **kw: Any):
    return run_daily(posts, profile=profile, registry=registry, store=store, now=kw.pop("now", NOW),
                     local_date=kw.pop("day", "2026-11-19"), cv_dir=tmp_path / "cv", sender=DryRunSender(tmp_path / "outbox"),
                     owner_ref="owner-1", app_base_url="https://internpilot.example", **kw)


def _discovered(case: dict[str, Any], description: str | None = None) -> DiscoveredPosting:
    p = case["posting"]
    return DiscoveredPosting(employer=p["employer"], title=p["title"], url=p["url"], location=p["location"],
                             location_signal=p["location_signal"], description=description or p["description"])


def test_case_8_previously_submitted_roles_are_not_recommended_again(tmp_path, v2_cases, v2_profile, v2_registry) -> None:
    case = v2_cases["previously_submitted_role"]
    rec = {**case["history"], "group": "synthetic_baseline", "provenance": ["synthetic"],
           "owner_confirmation": {"reported_on": "2026-11-16", "channel": "chat"}}
    idx = HistoryIndex.from_manifest(HistoryManifest.model_validate(
        {"schema_version": "1.0", "manifest_version": "t", "generated_on": date(2026, 11, 18), "records": [rec]}))
    store = Store()
    rep = _run([_discovered(case)], tmp_path, v2_profile, v2_registry, store, history=idx)
    opp = next(iter(store.opportunities.values()))
    assert opp.state == case["expect"]["state"] and not opp.resume_versions and rep.packages == []
    assert rep.notifications == [{"kind": "daily_digest", "status": "skipped", "sent_now": False, "items": 0}]
    assert not list((tmp_path / "cv").rglob("*")) and not list((tmp_path / "outbox").glob("*.eml"))
    # the tracking parameters on the discovered link do not hide the match
    assert "gh_src" in case["posting"]["url"] and "gh_src" not in opp.url


def test_case_9_a_missing_official_jd_is_never_verified(tmp_path, v2_cases, v2_profile, v2_registry) -> None:
    case = v2_cases["missing_official_jd"]
    store = Store()
    post = DiscoveredPosting(employer=case["posting"]["employer"], title=case["posting"]["title"], url=case["posting"]["url"],
                             location="Singapore", location_signal="singapore", description=None)
    _run([post], tmp_path, v2_profile, v2_registry, store)
    opp = next(iter(store.opportunities.values()))
    assert opp.state == "SOURCE_LIMITED" and not opp.resume_versions and opp.evaluation_sha256 is None
    with pytest.raises(TransitionError) as e:                               # no snapshot, no verification
        transition(opp.key, State.SOURCE_LIMITED, State.JD_VERIFIED, "system", {"source_url": opp.url, "verified_at": NOW.isoformat()}, NOW)
    assert e.value.code == "EVIDENCE_REQUIRED"
    with pytest.raises(ValueError, match="verified JD snapshot hash is required"):
        JobTarget(job_key=opp.key, employer=opp.employer, title=opp.title, family="product", terms={}, jd_snapshot_sha256="")


@needs_tools
def test_case_10_an_existing_cv_is_preserved_and_a_change_makes_a_new_version(tmp_path, v2_cases, v2_profile, v2_registry, v2_evidence) -> None:
    case = v2_cases["product_intern_intake_unknown"]
    store = Store()
    _run([_discovered(case)], tmp_path, v2_profile, v2_registry, store)
    opp = next(iter(store.opportunities.values()))
    assert opp.state == "READY_FOR_OWNER_REVIEW" and len(opp.resume_versions) == 1
    v1 = sorted(p for p in (tmp_path / "cv").rglob("*_v1.*") if p.suffix in (".pdf", ".docx"))
    record = next((tmp_path / "cv").rglob("*_v1.record.json"))                # the private review record beside them
    original = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in v1}
    assert len(v1) == 2 and original[next(p for p in v1 if p.suffix == ".pdf")] == opp.resume_versions[0]["cv_sha256"]

    # the posting changes after the CV exists: the owner is told, the files are untouched, no version appears by itself
    changed = _discovered(case, case["posting"]["description"] + "\n- Support quarterly planning.")
    rep = _run([changed], tmp_path, v2_profile, v2_registry, store, now=NOW + timedelta(days=1), day="2026-11-20")
    assert opp.jd_changed_since_cv and opp.state == "READY_FOR_OWNER_REVIEW" and len(opp.resume_versions) == 1 and rep.packages == []
    assert any(e["event_type"] == "jd_rechecked" for e in store.events)
    assert {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in v1} == original

    # writing version 1 again is refused; version 2 is a new pair of files beside the original
    s = screen(as_posting(case), v2_profile, v2_evidence, NOW)
    target = JobTarget(job_key=opp.key, employer=opp.employer, title=opp.title, family="product", terms=terms_for_cv(s.relevance),
                       jd_snapshot_sha256=s.jd_snapshot_sha256 or "")
    folder, stub = v1[0].parent, v1[0].name.rsplit("_v1", 1)[0]
    with pytest.raises(RenderError) as e:
        tailor_cv(v2_registry, target, folder, stub, 1, NOW)
    assert e.value.code == "WOULD_OVERWRITE"
    pkg = tailor_cv(v2_registry, target, folder, stub, case_10_version := 2, NOW + timedelta(days=1))
    assert case_10_version == v2_cases["existing_approved_cv_preserved"]["expect"]["new_version"]
    assert pkg.pdf_path.name.endswith("_v2.pdf") and pkg.qa.status == "passed"
    assert {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in v1} == original and record.exists()
    assert sorted(p.suffix for p in folder.glob("*")) == [".docx", ".docx", ".json", ".pdf", ".pdf"]   # v1 pair + record, v2 pair
