"""The daily run end to end, in dry-run mode, with a fictional candidate and synthetic postings.

No network, no database, no real email. CV creation is exercised when node and LibreOffice are available and skipped
(with the reason recorded in the run report) when they are not.
"""

from __future__ import annotations

import email
import hashlib
import json
import socket
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from internpilot.cv.render import tools_ready
from internpilot.history import HistoryIndex, HistoryManifest
from internpilot.notify import DryRunSender
from internpilot.pipeline.policy import Policy
from internpilot.pipeline.run import DiscoveredPosting, Store, render_review_queue, run_daily

NOW = datetime(2026, 11, 19, 1, 0, tzinfo=UTC)        # 09:00 in Singapore
APP = "https://internpilot.example"
needs_tools = pytest.mark.skipif(not tools_ready(), reason="node/docx or LibreOffice not available")


def postings(cases: dict[str, Any], *ids: str) -> list[DiscoveredPosting]:
    out = []
    for i in ids:
        p = cases[i]["posting"]
        out.append(DiscoveredPosting(employer=p["employer"], title=p["title"], url=p["url"], location=p["location"],
                                     location_signal=p["location_signal"], description=p["description"]))
    return out


def run(posts, tmp_path: Path, v2_profile, v2_registry, store: Store, now: datetime = NOW, day: str = "2026-11-19", **kw: Any):
    return run_daily(posts, profile=v2_profile, registry=v2_registry, store=store, now=now, local_date=day,
                     cv_dir=tmp_path / "cv", sender=DryRunSender(tmp_path / "outbox"), owner_ref="owner-1", app_base_url=APP, **kw)


ALL = ("product_intern_intake_unknown", "affiliate_bd_remote_first", "business_management_python_essential",
       "sales_intern_partially_supported", "digital_marketing_end_after_availability", "fintech_ventures_bachelor_wording",
       "product_data_analyst_mandarin_sql", "missing_official_jd")


def test_run_routes_every_posting_and_never_touches_the_network(tmp_path, v2_profile, v2_registry, v2_cases, monkeypatch) -> None:
    def boom(*a: object, **k: object) -> None:
        raise AssertionError("network access attempted")

    monkeypatch.setattr(socket, "create_connection", boom)
    store = Store()
    rep = run(postings(v2_cases, *ALL), tmp_path, v2_profile, v2_registry, store, tailor=False)
    states = {o.title: o.state for o in store.opportunities.values()}
    assert states == {"Product Intern": "SHORTLISTED", "Affiliate Business Development Intern": "SHORTLISTED",
                      "Business Management Intern": "NEEDS_CONFIRMATION", "Sales Intern": "SHORTLISTED",
                      "Digital Marketing Intern": "NEEDS_CONFIRMATION", "Fintech and Ventures Intern": "NEEDS_CONFIRMATION",
                      "Product Data Analyst Intern": "INELIGIBLE", "Product Operations Intern": "SOURCE_LIMITED"}
    # owner policy of 26 Nov 2026: every clear posting at 50 or more is planned for a CV (Sales Intern is in the medium band)
    assert rep.seen == 8 and rep.new == 8 and rep.evaluated == 7 and rep.auto_tailor_planned == 3 and rep.packages == []
    assert sum(rep.cv_bands.values()) == 3
    assert rep.safeguards == {"applications_submitted": 0, "employer_forms_opened": 0, "employer_messages_sent": 0, "real_emails_sent": 0}
    digest = next(n for n in rep.notifications if n["kind"] == "daily_digest")
    assert digest == {"kind": "daily_digest", "status": "sent", "sent_now": True, "items": 6}      # not the ineligible or unread role
    eml = next((tmp_path / "outbox").glob("*.eml")).read_text()
    assert "Product Data Analyst" not in eml and "Product Operations Intern" not in eml and "dry-run (not sent)" in eml
    # every state change is in the append-only log, with the evidence it needed
    moves = [e for e in store.events if e["event_type"] == "state_changed"]
    assert all(e["actor"] == "system" for e in moves) and len({e["idempotency_key"] for e in store.events}) == len(store.events)
    jd = [e for e in moves if e["to_state"] == "JD_VERIFIED"]
    assert len(jd) == 7 and all(len(e["payload"]["snapshot_sha256"]) == 64 and e["payload"]["source_url"].startswith("https://") for e in jd)
    assert not any(e["to_state"] in ("OWNER_REVIEWED", "SUBMITTED_USER_CONFIRMED", "REJECTED_BY_OWNER") for e in moves)


def test_rerun_is_idempotent_no_new_events_cv_or_email(tmp_path, v2_profile, v2_registry, v2_cases) -> None:
    store, posts = Store(), postings(v2_cases, *ALL)
    run(posts, tmp_path, v2_profile, v2_registry, store, tailor=False)
    path = tmp_path / "state" / "state.json"
    store.save(path)
    before = (len(store.events), {k: o.state for k, o in store.opportunities.items()}, sorted(p.name for p in (tmp_path / "outbox").iterdir()))
    again = Store.load(path)
    rep = run(posts, tmp_path, v2_profile, v2_registry, again, now=NOW + timedelta(hours=2), tailor=False)
    assert rep.new == 0 and rep.unchanged == 8 and rep.evaluated == 0 and rep.events_added == 0
    assert (len(again.events), {k: o.state for k, o in again.opportunities.items()}, sorted(p.name for p in (tmp_path / "outbox").iterdir())) == before
    assert [n["sent_now"] for n in rep.notifications] == [False]                       # no second digest the same day
    nxt = run(posts, tmp_path, v2_profile, v2_registry, again, now=NOW + timedelta(days=1), day="2026-11-20", tailor=False)
    assert nxt.notifications == [{"kind": "daily_digest", "status": "skipped", "sent_now": False, "items": 0}]   # nothing new: no email


def test_changed_closed_and_reopened_postings(tmp_path, v2_profile, v2_registry, v2_cases) -> None:
    store = Store()
    base = postings(v2_cases, "sales_intern_partially_supported")[0]
    run([base], tmp_path, v2_profile, v2_registry, store, tailor=False)
    key = next(iter(store.opportunities))
    assert store.opportunities[key].state == "SHORTLISTED" and len(store.opportunities[key].snapshots) == 1
    changed = DiscoveredPosting(**{**base.__dict__, "description": (base.description or "") + "\n- Fluency in Mandarin is required."})
    rep = run([changed], tmp_path, v2_profile, v2_registry, store, now=NOW + timedelta(days=1), day="2026-11-20", tailor=False)
    opp = store.opportunities[key]
    assert rep.changed == 1 and rep.evaluated == 1 and opp.state == "INELIGIBLE" and opp.hard_conflict and len(opp.snapshots) == 2
    gone = DiscoveredPosting(**{**changed.__dict__, "listed": False, "description": None})
    rep = run([gone], tmp_path, v2_profile, v2_registry, store, now=NOW + timedelta(days=2), day="2026-11-21", tailor=False)
    assert rep.closed == 1 and store.opportunities[key].state == "CLOSED" and store.opportunities[key].snapshots[-1]["listed"] is False
    rep = run([base], tmp_path, v2_profile, v2_registry, store, now=NOW + timedelta(days=3), day="2026-11-22", tailor=False)
    assert store.opportunities[key].state == "SHORTLISTED" and [s["listed"] for s in store.opportunities[key].snapshots] == [True, True, False, True]


def test_unreadable_jd_is_retried_a_bounded_number_of_times(tmp_path, v2_profile, v2_registry, v2_cases) -> None:
    store, post = Store(), postings(v2_cases, "missing_official_jd")
    for day in range(5):
        run(post, tmp_path, v2_profile, v2_registry, store, now=NOW + timedelta(days=day), day=f"2026-11-{19 + day}", tailor=False)
    opp = next(iter(store.opportunities.values()))
    assert opp.state == "SOURCE_LIMITED" and "waiting for you" in opp.reasons[0] and opp.score is None
    assert opp.jd_read_attempts == 3 and "attempt 3 of 3" in opp.reasons[0]                  # counting stops at the limit
    assert not any(e["to_state"] in ("JD_VERIFIED", "EVALUATED") for e in store.events)        # never verified, never scored
    assert sum(1 for e in store.events if e["to_state"] == "SOURCE_LIMITED") == 1


def history(cases: dict[str, Any], status: str = "SUBMITTED_USER_CONFIRMED", **kw: Any) -> HistoryIndex:
    rec = {**cases["previously_submitted_role"]["history"], "group": "synthetic", "provenance": ["synthetic"], "status": status, **kw}
    if status == "SUBMITTED_USER_CONFIRMED":
        rec["owner_confirmation"] = {"reported_on": "2026-11-16", "channel": "chat"}
    return HistoryIndex.from_manifest(HistoryManifest.model_validate(
        {"schema_version": "1.0", "manifest_version": "t", "generated_on": date(2026, 11, 18), "records": [rec]}))


def test_a_submitted_role_is_never_recommended_again(tmp_path, v2_profile, v2_registry, v2_cases) -> None:
    store = Store()
    rep = run(postings(v2_cases, "previously_submitted_role"), tmp_path, v2_profile, v2_registry, store, history=history(v2_cases), tailor=False)
    opp = next(iter(store.opportunities.values()))
    assert opp.state == "DUPLICATE" and opp.history_ref == "SYN-SUB-01" and opp.score is None
    assert rep.evaluated == 0 and rep.auto_tailor_planned == 0 and rep.notifications[-1]["status"] == "skipped"
    dup = next(e for e in store.events if e["to_state"] == "DUPLICATE")
    assert dup["payload"]["duplicate_of"] == "SYN-SUB-01" and dup["payload"]["match_level"] == "exact"


def test_an_existing_package_blocks_a_new_automatic_cv(tmp_path, v2_profile, v2_registry, v2_cases) -> None:
    files = [{"path": "g/cv.pdf", "sha256": "a" * 64, "bytes": 1, "kind": "cv_pdf"}]
    idx = history(v2_cases, status="CV_PREPARED_NOT_SUBMITTED", files=files)
    store = Store()
    rep = run(postings(v2_cases, "previously_submitted_role"), tmp_path, v2_profile, v2_registry, store, history=idx, tailor=False)
    opp = next(iter(store.opportunities.values()))
    assert opp.state == "SHORTLISTED" and rep.auto_tailor_planned == 0                 # evaluated, shown, but no second package
    assert any("already on record (SYN-SUB-01)" in r for r in opp.reasons)
    msg = email.message_from_string(next((tmp_path / "outbox").glob("*.eml")).read_text())   # the digest names the earlier record
    text = next(p for p in msg.walk() if p.get_content_type() == "text/plain").get_payload(decode=True).decode()
    assert "Earlier record: SYN-SUB-01 (CV prepared, not submitted); use or update that CV" in text


@needs_tools
def test_cv_packages_are_capped_checked_and_announced_once(tmp_path, v2_profile, v2_registry, v2_cases) -> None:
    store = Store()
    posts = postings(v2_cases, "product_intern_intake_unknown", "affiliate_bd_remote_first", "previously_submitted_role")
    rep = run(posts, tmp_path, v2_profile, v2_registry, store, policy=Policy(max_cv_packages_per_run=2))
    made = [o for o in store.opportunities.values() if o.resume_versions]
    assert rep.auto_tailor_planned == 2 and len(made) == 2 and len(rep.packages) == 2            # three qualified, cap of two
    capped = next(o for o in store.opportunities.values() if not o.resume_versions)
    assert capped.state == "SHORTLISTED" and any("CV cap of 2 per run" in r for r in capped.reasons)
    for o in made:
        v = o.resume_versions[0]
        assert o.state == "READY_FOR_OWNER_REVIEW" and v["qa_status"] == "passed" and v["version"] == 1 and len(v["cv_sha256"]) == 64
        chain = [e["to_state"] for e in store.events if e["opportunity_key"] == o.key and e["event_type"] == "state_changed"]
        assert chain == ["JD_VERIFIED", "EVALUATED", "SHORTLISTED", "CV_DRAFTED", "QA_PASSED", "READY_FOR_OWNER_REVIEW"]
    pdfs = sorted((tmp_path / "cv").rglob("*.pdf"))
    assert len(pdfs) == 2 and all(p.name.startswith("Alex_Tan_") and p.name.endswith("_v1.pdf") for p in pdfs)
    for o in made:                                    # the private review record sits next to its CV and says what was used
        v = o.resume_versions[0]
        rec_path = next(p for p in pdfs if p.name == v["pdf"]).with_name(v["record"])
        rec = json.loads(rec_path.read_text())
        assert rec["opportunity_key"] == o.key and rec["cv_sha256"] == v["cv_sha256"] and rec["qa_status"] == "passed"
        assert rec["pdf_file"] == v["pdf"] and rec["posting_url"] == o.url and rec["plan"]["order"] and rec["bullets"]
        assert len(rec["qa_report_sha256"]) == 64 and rec["qa_report"] and rec["recorded_at"] == NOW.isoformat()
    alerts = [n for n in rep.notifications if n["kind"] == "cv_ready"]
    assert len(alerts) == 2 and all(n["sent_now"] for n in alerts)
    emls = [p.read_text() for p in (tmp_path / "outbox").glob("*.eml")]
    assert len(emls) == 3 and sum("CV ready for review" in e for e in emls) == 2
    assert all("Alex" not in e and "storage" not in e and "token=" not in e for e in emls)        # no CV text, no file links
    before = {p: p.read_bytes() for p in pdfs}
    rep2 = run(posts, tmp_path, v2_profile, v2_registry, store, now=NOW + timedelta(hours=1), policy=Policy(max_cv_packages_per_run=2))
    assert rep2.packages == [] and rep2.events_added == 0 and {p: p.read_bytes() for p in pdfs} == before   # same-day rerun
    assert len(list((tmp_path / "outbox").glob("*.eml"))) == 3
    rep3 = run(posts, tmp_path, v2_profile, v2_registry, store, now=NOW + timedelta(days=1), day="2026-11-20",
               policy=Policy(max_cv_packages_per_run=2))
    assert [p["key"] for p in rep3.packages] == [capped.key] and capped.state == "READY_FOR_OWNER_REVIEW"   # owed CV, next day
    assert {p: p.read_bytes() for p in pdfs} == before and len(list((tmp_path / "outbox").glob("*.eml"))) == 4
    records = sorted((tmp_path / "cv").rglob("*.record.json"))
    assert len(records) == 3                                    # one per CV, earlier ones untouched


def test_run_refuses_a_live_mode_and_a_naive_clock(tmp_path, v2_profile, v2_registry) -> None:
    with pytest.raises(ValueError, match="only dry_run"):
        run([], tmp_path, v2_profile, v2_registry, Store(), mode="live")
    with pytest.raises(ValueError, match="timezone-aware"):
        run([], tmp_path, v2_profile, v2_registry, Store(), now=datetime(2026, 11, 19, 9, 0))


def test_missing_document_tools_leave_roles_shortlisted_without_using_up_attempts(tmp_path, v2_profile, v2_registry, v2_cases, monkeypatch) -> None:
    import internpilot.pipeline.run as run_module

    monkeypatch.setattr(run_module, "tools_ready", lambda: False)
    store = Store()
    rep = run(postings(v2_cases, "product_intern_intake_unknown"), tmp_path, v2_profile, v2_registry, store)
    opp = next(iter(store.opportunities.values()))
    assert opp.state == "SHORTLISTED" and opp.document_attempts == 0 and rep.packages == []
    assert any("document tools are not available" in w for w in rep.warnings)
    assert not any(n["kind"] == "cv_ready" for n in rep.notifications)                 # no alert without a QA-passed file


def test_a_probable_match_with_a_submitted_role_waits_for_the_owner(tmp_path, v2_profile, v2_registry, v2_cases) -> None:
    # same employer and title as a submitted record, but the record has no posting link to compare
    idx = history(v2_cases, posting_url=None, requisition_id=None)
    store = Store()
    rep = run(postings(v2_cases, "previously_submitted_role"), tmp_path, v2_profile, v2_registry, store, history=idx, tailor=False)
    opp = next(iter(store.opportunities.values()))
    assert opp.state == "NEEDS_CONFIRMATION" and rep.auto_tailor_planned == 0
    assert opp.conditions[0].startswith("may be the role you already applied to (record SYN-SUB-01)")
    assert rep.notifications == [{"kind": "daily_digest", "status": "skipped", "sent_now": False, "items": 0}]   # not recommended by email


# ---- CVs owed by an earlier run: cap per day, missing tools, failed builds (document tools faked) ----------------

def fake_tailor(calls: list[str], fail: bool = False):
    from types import SimpleNamespace

    from internpilot.cv.render import RenderError

    def tailor(registry, target, out_dir, stub, version, now, **kw):  # type: ignore[no-untyped-def]
        calls.append(target.job_key)
        if fail:
            raise RenderError("PDF_FAILED", "conversion failed")
        qa = SimpleNamespace(status="passed", errors=(), sha256=lambda: "c" * 64)
        return SimpleNamespace(pdf_path=out_dir / f"{stub}_v{version}.pdf", docx_path=out_dir / f"{stub}_v{version}.docx",
                               cv_sha256=hashlib.sha256(f"{target.job_key}{version}".encode()).hexdigest(), docx_sha256="d" * 64,
                               qa=qa, template_id="ats-a4-v1", registry_sha256="e" * 64,
                               jd_snapshot_sha256=target.jd_snapshot_sha256, created_at=now.isoformat(), notify_allowed=True)

    return tailor


THREE = ("product_intern_intake_unknown", "affiliate_bd_remote_first", "previously_submitted_role")


def test_held_back_cvs_are_prepared_on_later_days_not_on_a_same_day_rerun(tmp_path, v2_profile, v2_registry, v2_cases, monkeypatch) -> None:
    import internpilot.pipeline.run as run_module

    calls: list[str] = []
    monkeypatch.setattr(run_module, "tools_ready", lambda: True)
    monkeypatch.setattr(run_module, "tailor_cv", fake_tailor(calls))
    store, posts, one = Store(), postings(v2_cases, *THREE), Policy(max_cv_packages_per_run=1)
    for day, now in ((19, NOW), (19, NOW + timedelta(hours=3)), (20, NOW + timedelta(days=1)), (21, NOW + timedelta(days=2)), (22, NOW + timedelta(days=3))):
        run(posts, tmp_path, v2_profile, v2_registry, store, now=now, day=f"2026-11-{day}", policy=one)
    scores = {o.key: o.score or 0.0 for o in store.opportunities.values()}
    assert calls == sorted(scores, key=lambda k: -scores[k]) and len(calls) == 3        # one a day, best first, none twice
    assert store.cv_made_on == {"2026-11-19": 1, "2026-11-20": 1, "2026-11-21": 1}
    assert all(o.state == "READY_FOR_OWNER_REVIEW" and not o.auto_tailor_pending for o in store.opportunities.values())


def test_missing_tools_owe_the_cv_until_a_run_that_has_them(tmp_path, v2_profile, v2_registry, v2_cases, monkeypatch) -> None:
    import internpilot.pipeline.run as run_module

    calls: list[str] = []
    monkeypatch.setattr(run_module, "tailor_cv", fake_tailor(calls))
    store, posts = Store(), postings(v2_cases, "product_intern_intake_unknown")
    monkeypatch.setattr(run_module, "tools_ready", lambda: False)
    run(posts, tmp_path, v2_profile, v2_registry, store)
    opp = next(iter(store.opportunities.values()))
    assert opp.auto_tailor_pending and opp.document_attempts == 0 and calls == []
    monkeypatch.setattr(run_module, "tools_ready", lambda: True)
    rep = run(posts, tmp_path, v2_profile, v2_registry, store, now=NOW + timedelta(days=1), day="2026-11-20")
    assert calls == [opp.key] and opp.state == "READY_FOR_OWNER_REVIEW" and [n["kind"] for n in rep.notifications] == ["cv_ready", "daily_digest"]


def test_failed_builds_are_tried_twice_then_wait_for_the_owner(tmp_path, v2_profile, v2_registry, v2_cases, monkeypatch) -> None:
    import internpilot.pipeline.run as run_module

    calls: list[str] = []
    monkeypatch.setattr(run_module, "tools_ready", lambda: True)
    monkeypatch.setattr(run_module, "tailor_cv", fake_tailor(calls, fail=True))
    store, posts = Store(), postings(v2_cases, "product_intern_intake_unknown")
    reps = [run(posts, tmp_path, v2_profile, v2_registry, store, now=NOW + timedelta(days=d), day=f"2026-11-{19 + d}") for d in range(4)]
    opp = next(iter(store.opportunities.values()))
    assert len(calls) == 2 and opp.document_attempts == 2 and not opp.auto_tailor_pending and opp.state == "SHORTLISTED"
    assert "tried again in the next run" in reps[0].warnings[0] and "waiting for you" in reps[1].warnings[0]
    assert reps[2].warnings == [] and reps[3].warnings == [] and not any(n["kind"] == "cv_ready" for r in reps for n in r.notifications)


def test_an_owed_cv_is_only_made_while_the_posting_is_listed(tmp_path, v2_profile, v2_registry, v2_cases, monkeypatch) -> None:
    import internpilot.pipeline.run as run_module

    calls: list[str] = []
    monkeypatch.setattr(run_module, "tools_ready", lambda: True)
    monkeypatch.setattr(run_module, "tailor_cv", fake_tailor(calls))
    store = Store()
    run(postings(v2_cases, *THREE[:2]), tmp_path, v2_profile, v2_registry, store, policy=Policy(max_cv_packages_per_run=1))
    owed = next(o for o in store.opportunities.values() if o.auto_tailor_pending)
    others = [i for i in THREE[:2] if v2_cases[i]["posting"]["title"] != owed.title]
    run(postings(v2_cases, *others), tmp_path, v2_profile, v2_registry, store, now=NOW + timedelta(days=1), day="2026-11-20")
    assert owed.key not in calls[1:] and owed.auto_tailor_pending and not owed.resume_versions     # not seen today: waits


def test_review_queue_lists_what_waits_for_the_owner_and_nothing_else(tmp_path, v2_profile, v2_registry, v2_cases, monkeypatch) -> None:
    import internpilot.pipeline.run as run_module

    monkeypatch.setattr(run_module, "tools_ready", lambda: True)
    monkeypatch.setattr(run_module, "tailor_cv", fake_tailor([]))
    store = Store()
    posts = postings(v2_cases, *THREE, "digital_marketing_end_after_availability", "product_data_analyst_mandarin_sql")
    run(posts, tmp_path, v2_profile, v2_registry, store, policy=Policy(max_cv_packages_per_run=2))
    q = render_review_queue(store, "2026-11-19")
    heads = [line for line in q.splitlines() if line.startswith("## ")]
    assert heads == ["## CV ready for your review (2)", "## Shortlist (no new CV in this run) (1)", "## Needs your decision (1)"]
    ready = q.split("## CV ready for your review (2)")[1].split("## Shortlist")[0]
    keys = [o.key for o in sorted(store.opportunities.values(), key=lambda o: -(o.score or 0)) if o.state == "READY_FOR_OWNER_REVIEW"]
    assert [ready.index(f"`{k}`") for k in keys] == sorted(ready.index(f"`{k}`") for k in keys)      # best score first
    assert ready.count("QA passed") == 2 and "review record" not in ready         # the stand-in packages have no record file
    assert "A CV is owed and will be prepared on a later day" in q and "TIMING CONFLICT" in q
    assert "Product Data Analyst" not in q                                       # ineligible roles are counted, not listed
    for o in store.opportunities.values():
        if o.state != "INELIGIBLE":
            assert o.url in q
    assert "not a chance of an offer" in q and "SUBMITTED" not in q and "@" not in q      # no contact line, no submission claim


def test_default_cap_is_ten_cvs_a_day_and_an_eleventh_waits_for_the_next_day(tmp_path, v2_profile, v2_registry, v2_cases, monkeypatch) -> None:
    from dataclasses import replace

    import internpilot.pipeline.run as run_module

    calls: list[str] = []
    monkeypatch.setattr(run_module, "tools_ready", lambda: True)
    monkeypatch.setattr(run_module, "tailor_cv", fake_tailor(calls))
    base = postings(v2_cases, "product_intern_intake_unknown")[0]
    assert base.url.endswith("/5001001")                                              # distinct job ids, not duplicates
    posts = [replace(base, employer=f"{base.employer} Branch{i}", url=base.url.replace("5001001", f"5001{i:03d}"))
             for i in range(2, 13)]                                                  # 11 distinct postings
    store = Store()
    rep = run(posts, tmp_path, v2_profile, v2_registry, store)                      # the default policy
    assert Policy().max_cv_packages_per_run == 10 and len(calls) == 10 and len(rep.packages) == 10
    assert sum(rep.cv_bands.values()) == 10
    waiting = [o for o in store.opportunities.values() if not o.resume_versions]
    assert len(waiting) == 1 and waiting[0].auto_tailor_pending and waiting[0].state == "SHORTLISTED"
    assert any("CV cap of 10 per run" in r for r in waiting[0].reasons)
    run(posts, tmp_path, v2_profile, v2_registry, store, now=NOW + timedelta(hours=3))      # same day: still waiting
    assert len(calls) == 10
    rep3 = run(posts, tmp_path, v2_profile, v2_registry, store, now=NOW + timedelta(days=1), day="2026-11-20")
    assert len(calls) == 11 and [p["key"] for p in rep3.packages] == [waiting[0].key]
    assert store.cv_made_on == {"2026-11-19": 10, "2026-11-20": 1} and all(o.resume_versions for o in store.opportunities.values())
