"""Positioning in the daily run and in version control (report 55, section 29). Fictional candidate, synthetic postings.

The run decides each evaluated posting's positioning from its verified JD and stores it; an older state without it
still loads and plans (the role family decides). Records made before positioning (C2's and C3's) still compare:
reuse when nothing changes, revise with the reasons when something does. Nothing is rendered: a fake builder stands in.
"""

from __future__ import annotations

import copy
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from internpilot.cv.package import cv_content_sha256
from internpilot.cv.positioning import CAREERS, Positioning
from internpilot.cv.registry import load_registry
from internpilot.cv.render import template_sha256
from internpilot.cv.tailor import JobTarget, plan_cv
from internpilot.cv.versions import PreviousCv, cv_action
from internpilot.notify import DryRunSender
from internpilot.pipeline.run import DiscoveredPosting, Store, _target, run_daily

NOW = datetime(2026, 11, 19, 1, 0, tzinfo=UTC)
APP = "https://internpilot.example"
FIXTURE = Path(__file__).resolve().parents[1] / "cv" / "fixtures" / "registry_synthetic.json"
FIVE = ("product_intern_intake_unknown", "affiliate_bd_remote_first", "digital_marketing_end_after_availability",
        "previously_submitted_role", "existing_approved_cv_preserved")


def postings(cases: dict[str, Any], *ids: str) -> list[DiscoveredPosting]:
    out = []
    for i in ids:
        p = cases[i]["posting"]
        out.append(DiscoveredPosting(employer=p["employer"], title=p["title"], url=p["url"], location=p["location"],
                                     location_signal=p["location_signal"], description=p["description"]))
    return out


def fake_tailor(calls: list[Any]):  # type: ignore[no-untyped-def]
    from types import SimpleNamespace

    def tailor(registry, target, out_dir, stub, version, now, **kw):  # type: ignore[no-untyped-def]
        calls.append(target)
        qa = SimpleNamespace(status="passed", errors=(), sha256=lambda: "c" * 64)
        return SimpleNamespace(pdf_path=out_dir / f"{stub}_v{version}.pdf", docx_path=out_dir / f"{stub}_v{version}.docx",
                               cv_sha256=hashlib.sha256(f"{target.job_key}{version}".encode()).hexdigest(),
                               docx_sha256="d" * 64, qa=qa, template_id="ats-a4-v1", registry_sha256="e" * 64,
                               jd_snapshot_sha256=target.jd_snapshot_sha256, created_at=now.isoformat(), notify_allowed=True)

    return tailor


def run(posts: list[DiscoveredPosting], tmp_path: Path, v2_profile: Any, v2_registry: Any, store: Store,
        now: datetime = NOW, day: str = "2026-11-19") -> Any:
    return run_daily(posts, profile=v2_profile, registry=v2_registry, store=store, now=now, local_date=day,
                     cv_dir=tmp_path / "cv", sender=DryRunSender(tmp_path / "outbox"), owner_ref="owner-1", app_base_url=APP)


def test_the_run_records_each_postings_positioning_and_uses_it(tmp_path, v2_profile, v2_registry, v2_cases, monkeypatch) -> None:
    import internpilot.pipeline.run as run_module

    calls: list[Any] = []
    monkeypatch.setattr(run_module, "tools_ready", lambda: True)
    monkeypatch.setattr(run_module, "tailor_cv", fake_tailor(calls))
    store = Store()
    run(postings(v2_cases, *FIVE), tmp_path, v2_profile, v2_registry, store)
    evaluated = [o for o in store.opportunities.values() if o.evaluation_sha256]
    assert evaluated and all(o.cv_positioning and o.cv_positioning["career"] in CAREERS for o in evaluated)
    assert calls and all(t.positioning is not None and t.positioning.as_dict() ==
                         store.opportunities[t.job_key].cv_positioning for t in calls)
    again = Store.from_dict(store.to_dict())                             # the state file round-trips
    assert all(again.opportunities[k].cv_positioning == o.cv_positioning for k, o in store.opportunities.items())


def test_a_cv_waiting_for_review_is_reused_and_the_report_names_its_career(tmp_path, v2_profile, v2_registry, v2_cases, monkeypatch) -> None:
    import internpilot.pipeline.run as run_module

    monkeypatch.setattr(run_module, "tools_ready", lambda: True)
    monkeypatch.setattr(run_module, "tailor_cv", fake_tailor([]))
    store = Store()
    posts = postings(v2_cases, *FIVE)
    run(posts, tmp_path, v2_profile, v2_registry, store)
    made = [k for k, o in store.opportunities.items() if o.resume_versions]
    report = run(posts, tmp_path, v2_profile, v2_registry, store, now=NOW.replace(day=20), day="2026-11-20")
    assert made and report.cv_actions.get("reused") == len(made) and "new" not in report.cv_actions
    assert {d["key"] for d in report.cv_action_details} == set(made)
    assert all(d["career"] in CAREERS and d["action"] == "reuse" for d in report.cv_action_details)


def test_an_older_state_without_positioning_still_loads_and_plans(tmp_path, v2_profile, v2_registry, v2_cases, monkeypatch) -> None:
    import internpilot.pipeline.run as run_module

    monkeypatch.setattr(run_module, "tools_ready", lambda: True)
    monkeypatch.setattr(run_module, "tailor_cv", fake_tailor([]))
    store = Store()
    run(postings(v2_cases, *FIVE), tmp_path, v2_profile, v2_registry, store)
    old = store.to_dict()
    for o in old["opportunities"].values():
        o.pop("cv_positioning")                                          # as a state file written before this version
    loaded = Store.from_dict(copy.deepcopy(old))
    some = next(o for o in loaded.opportunities.values() if o.jd_sha256)
    t = _target(some)
    assert t.positioning is None and plan_cv(v2_registry, t).career in CAREERS


def _target_with(career: str, jd: dict[str, float]) -> JobTarget:
    return JobTarget("greenhouse:acme:1", "Acme Robotics", "Product Intern", "product",
                     {"product": 3.0, "requirements": 2.0, "testing": 2.0, "analytics": 1.0},
                     hashlib.sha256(b"jd").hexdigest(), positioning=Positioning(career, jd))


def _record(registry: Any, target: JobTarget, positioned: bool = True, word_target: int = 500) -> dict[str, Any]:
    """A version's private record as the package writes it; `positioned=False` is a record made before positioning."""
    plan = plan_cv(registry, target, word_target=word_target)
    rec: dict[str, Any] = {"template_sha256": None, "jd_snapshot_sha256": target.jd_snapshot_sha256,
                           "plan": {"order": list(plan.order), "projects_heading": plan.projects_heading,
                                    "project_order": list(plan.project_order),
                                    "layouts": {k: list(v) for k, v in plan.layouts.items()},
                                    "skill_block_id": plan.skill_block_id, "summary_id": plan.summary_id,
                                    "employer_details": dict(plan.employer_details), "compact_level": plan.compact_level},
                           "bullets": [{"owner": o, "statement_id": i, "text": registry.statement(i).text}
                                       for o, ids in plan.layouts.items() for i in ids]}
    rec["template_sha256"] = template_sha256()
    if positioned:
        rec["plan"]["omissions"] = [x.as_dict() for x in plan.omissions]
    return rec


def test_records_made_before_positioning_still_compare(v2_registry: Any) -> None:
    t = _target_with("product_delivery", {"requirements": 3.0, "uat": 3.0})
    legacy = PreviousCv(1, "passed", None, _record(v2_registry, t, positioned=False))   # C2's: no fingerprint, no omissions
    assert cv_action(v2_registry, t, (legacy,)).action == "reuse"
    other = _target_with("growth_marketing", {"partnerships": 3.0, "growth_marketing": 2.0})
    act = cv_action(v2_registry, other, (legacy,))
    assert act.action == "revise" and act.reasons and act.previous_version == 1
    fingerprinted = PreviousCv(2, "passed", cv_content_sha256(v2_registry, t), _record(v2_registry, t))   # C3's
    assert cv_action(v2_registry, t, (legacy, fingerprinted)).action == "reuse"


def long_registry(tmp_path: Path) -> Any:
    """The fixture plus a long personal project, so that a CV with every achievement is above the readability aim."""
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    data["projects"].append({"key": "P2", "org": "SIDE PROJECT TWO", "detail": " – Community newsletter (personal project)",
                             "dates": "Jan 2025 – Jun 2025"})
    texts = [f"Wrote and edited issue {w} of a community newsletter for local makers, covering events, interviews and "
             f"practical guides, and replied to reader questions every week" for w in
             ("one", "two", "three", "four", "five", "six", "seven", "eight")]
    data["statements"] += [{"id": f"C{i}", "owner": "P2", "text": x, "atoms": [f"c{i}"], "tags": ["content", "community"],
                            "sources": ["S1"], "status": "approved"} for i, x in enumerate(texts, 1)]
    data["layouts"]["P2"] = [[f"C{i}" for i in range(1, len(texts) + 1)]]
    path = tmp_path / "long.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return load_registry(path)


def test_a_positioning_that_leaves_bullets_out_says_so(tmp_path: Path) -> None:
    reg = long_registry(tmp_path)
    t = _target_with("ai_product", {"ai_assisted_development": 3.0, "requirements": 2.0})
    everything = plan_cv(reg, t, word_target=10**6)
    assert everything.omissions == () and everything.words > 500
    plan = plan_cv(reg, t)
    assert plan.omissions and all(x.owner == "P2" for x in plan.omissions) and plan.layouts["P2"]
    before = PreviousCv(1, "passed", None, _record(reg, t, positioned=False, word_target=10**6))   # every achievement
    act = cv_action(reg, t, (before,))
    assert act.action == "revise" and "optional achievements left out (recorded)" in act.reasons
