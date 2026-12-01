"""Owner resolutions and CV versions (report 55, findings 5 and 2): explicit, persistent, append-only owner decisions
that apply only to the exact posting snapshot; new CV versions only when the content would change.

Fictional candidate and synthetic postings (the shared v2 fixtures); a fake tailor stands in for document rendering.
"""

from __future__ import annotations

import copy
import hashlib
import json
import stat
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

import internpilot.pipeline.run as run_module
from internpilot.cli.owner_resolve import main as resolve_main
from internpilot.cv.registry import EvidenceRegistry
from internpilot.history import HistoryIndex, HistoryManifest
from internpilot.notify import DryRunSender
from internpilot.pipeline.resolutions import ResolutionError, ResolutionSet, apply_resolutions
from internpilot.pipeline.run import DiscoveredPosting, Store, run_daily
from internpilot.screening.requirements import Check

NOW = datetime(2026, 11, 26, 1, 0, tzinfo=UTC)
HELD_DEGREE = "fintech_ventures_bachelor_wording"            # held on the degree wording (resolvable)
HELD_SKILL = "business_management_python_essential"           # held on a mandatory skill (never resolvable)
CLEAR = "product_intern_intake_unknown"                      # clear: gets a CV
INELIGIBLE = "product_data_analyst_mandarin_sql"              # a hard failure


def postings(cases: dict[str, Any], *ids: str) -> list[DiscoveredPosting]:
    out = []
    for i in ids:
        p = cases[i]["posting"]
        out.append(DiscoveredPosting(employer=p["employer"], title=p["title"], url=p["url"], location=p["location"],
                                     location_signal=p["location_signal"], description=p["description"]))
    return out


def fake_tailor(calls: list[str]):
    from types import SimpleNamespace

    def tailor(registry, target, out_dir, stub, version, now, **kw):  # type: ignore[no-untyped-def]
        calls.append(f"{target.job_key}:v{version}")
        qa = SimpleNamespace(status="passed", errors=(), sha256=lambda: "c" * 64)
        return SimpleNamespace(pdf_path=out_dir / f"{stub}_v{version}.pdf", docx_path=out_dir / f"{stub}_v{version}.docx",
                               cv_sha256=hashlib.sha256(f"{target.job_key}{version}".encode()).hexdigest(), docx_sha256="d" * 64,
                               qa=qa, template_id="ats-a4-v1", registry_sha256="e" * 64,
                               jd_snapshot_sha256=target.jd_snapshot_sha256, created_at=now.isoformat(), notify_allowed=True)

    return tailor


@pytest.fixture
def calls(monkeypatch) -> list[str]:
    made: list[str] = []
    monkeypatch.setattr(run_module, "tools_ready", lambda: True)
    monkeypatch.setattr(run_module, "tailor_cv", fake_tailor(made))
    return made


def run(posts, folder: Path, profile, registry, store: Store, day: int = 0, **kw: Any):
    now = NOW + timedelta(days=day)
    return run_daily(posts, profile=profile, registry=registry, store=store, now=now,
                     local_date=(date(2026, 11, 26) + timedelta(days=day)).isoformat(), cv_dir=folder / "cv",
                     sender=DryRunSender(folder / "outbox"), owner_ref="owner-1", app_base_url="https://internpilot.example", **kw)


def opp_for(store: Store, cases: dict[str, Any], case_id: str):
    title = cases[case_id]["posting"]["title"]
    return next(o for o in store.opportunities.values() if o.title == title)


def resolve(store: Store, cases, case_id: str, rs: ResolutionSet | None = None, **kw: Any) -> ResolutionSet:
    o = opp_for(store, cases, case_id)
    fields = {"kind": "resolve", "posting_key": o.key, "snapshot_sha256": o.jd_sha256, "check_ids": tuple(o.blocking_checks),
              "basis": "employer_confirmation", "reason": "The employer confirmed in writing that this is fine.",
              "owner": "owner", "decided_on": "2026-11-27", **kw}
    return (rs or ResolutionSet()).appended(**fields)[0]


def test_a_resolution_settles_the_named_checks_and_the_role_gets_a_cv(tmp_path, v2_profile, v2_registry, v2_cases, calls) -> None:
    store = Store()
    run(postings(v2_cases, HELD_DEGREE), tmp_path / "a", v2_profile, v2_registry, store)
    held = opp_for(store, v2_cases, HELD_DEGREE)
    assert held.state == "NEEDS_CONFIRMATION" and held.blocking_checks == ["R-DEGREE"] and not calls
    rs = resolve(store, v2_cases, HELD_DEGREE)
    rep = run(postings(v2_cases, HELD_DEGREE), tmp_path / "b", v2_profile, v2_registry, store, day=1, resolutions=rs)
    assert held.state == "READY_FOR_OWNER_REVIEW" and len(calls) == 1 and rep.resolutions_applied == ["res-0001"]
    assert any(c.startswith("resolved by you on 2026-11-27 (res-0001; the employer confirmed)") for c in held.conditions)
    assert held.blocking_checks == [] and (held.score or 0) >= 50
    moves = [(e["from_state"], e["to_state"], e["actor"]) for e in store.events if e["opportunity_key"] == held.key]
    assert ("NEEDS_CONFIRMATION", "EVALUATED", "system") in moves and ("EVALUATED", "SHORTLISTED", "system") in moves


def test_resolutions_persist_across_run_folders_and_never_duplicate_a_cv(tmp_path, v2_profile, v2_registry, v2_cases, calls) -> None:
    store = Store()
    run(postings(v2_cases, HELD_DEGREE), tmp_path / "a", v2_profile, v2_registry, store)
    rs = resolve(store, v2_cases, HELD_DEGREE)
    run(postings(v2_cases, HELD_DEGREE), tmp_path / "b", v2_profile, v2_registry, store, day=1, resolutions=rs)
    store.save(tmp_path / "b" / "state.json")
    again = Store.load(tmp_path / "b" / "state.json")                     # a new run folder seeded from the last state
    rep = run(postings(v2_cases, HELD_DEGREE), tmp_path / "c", v2_profile, v2_registry, again, day=2, resolutions=rs)
    assert opp_for(again, v2_cases, HELD_DEGREE).state == "READY_FOR_OWNER_REVIEW"
    assert len(calls) == 1 and rep.packages == []                          # no second CV for the same content


def test_a_changed_posting_no_longer_matches_and_is_assessed_again(tmp_path, v2_profile, v2_registry, v2_cases, calls) -> None:
    store = Store()
    run(postings(v2_cases, HELD_DEGREE), tmp_path / "a", v2_profile, v2_registry, store)
    rs = resolve(store, v2_cases, HELD_DEGREE)
    changed = [replace(p, description=(p.description or "") + "\nApplications close on 15 December.")
               for p in postings(v2_cases, HELD_DEGREE)]
    rep = run(changed, tmp_path / "b", v2_profile, v2_registry, store, day=1, resolutions=rs)
    held = opp_for(store, v2_cases, HELD_DEGREE)
    assert held.state == "NEEDS_CONFIRMATION" and rep.resolutions_applied == [] and not calls
    assert held.blocking_checks == ["R-DEGREE"]


@pytest.mark.parametrize(("checks", "basis"), [(("R-SKILL",), "owner_accepts_gap"), (("R-EXPERIENCE",), "owner_fact"),
                                               (("R-LOCATION",), "owner_fact"), (("R-DEGREE",), "owner_accepts_gap"),
                                               (("R-COHORT",), "owner_accepts_gap"),
                                               (("R-LANGUAGE",), "owner_fact"), ((), "owner_fact")])
def test_mandatory_skill_gaps_and_unlisted_checks_are_never_resolvable(checks, basis) -> None:
    with pytest.raises(ResolutionError):
        ResolutionSet().appended(kind="resolve", posting_key="greenhouse:x:1", snapshot_sha256="a" * 64, check_ids=checks,
                                 basis=basis, reason="A reason long enough.", owner="owner", decided_on="2026-11-27")


def test_r_cohort_takes_an_employer_confirmation_or_an_owner_fact_but_never_an_accepted_gap() -> None:
    fields = {"kind": "resolve", "posting_key": "greenhouse:x:1", "snapshot_sha256": "a" * 64, "check_ids": ("R-COHORT",),
              "reason": "A reason long enough.", "owner": "owner", "decided_on": "2026-11-27"}
    with pytest.raises(ResolutionError, match="cannot be resolved on the basis owner_accepts_gap"):
        ResolutionSet().appended(**fields, basis="owner_accepts_gap")
    for basis in ("employer_confirmation", "owner_fact"):
        assert ResolutionSet().appended(**fields, basis=basis)[1].check_ids == ("R-COHORT",)
    # R-PERIOD keeps it: the availability is the owner's own
    assert ResolutionSet().appended(**{**fields, "check_ids": ("R-PERIOD",)}, basis="owner_accepts_gap")[1].basis == "owner_accepts_gap"


def test_a_resolution_never_touches_a_failed_passing_or_non_blocking_check() -> None:
    rs = ResolutionSet().appended(kind="resolve", posting_key="k:1", snapshot_sha256="a" * 64, check_ids=("R-PERIOD", "R-ROLE"),
                                  basis="employer_confirmation", reason="The employer confirmed it.", owner="owner",
                                  decided_on="2026-11-27")[0]
    checks = (Check("R-PERIOD", "Internship period", "fail", True, "no overlap"),
              Check("R-ROLE", "Role type", "pass", False, "an internship"),
              Check("R-DEGREE", "Degree level", "unknown", True, "wording names another level"))
    out, applied = apply_resolutions(checks, rs.entries)
    assert out == checks and applied == ()


def test_high_scoring_ineligible_and_previously_submitted_roles_stay_out(tmp_path, v2_profile, v2_registry, v2_cases, calls) -> None:
    store = Store()
    run(postings(v2_cases, INELIGIBLE), tmp_path / "a", v2_profile, v2_registry, store)
    bad = opp_for(store, v2_cases, INELIGIBLE)
    assert bad.state == "INELIGIBLE"
    rs = ResolutionSet().appended(kind="resolve", posting_key=bad.key, snapshot_sha256=bad.jd_sha256, check_ids=("R-ROLE",),
                                  basis="owner_fact", reason="Trying to clear a failure.", owner="owner", decided_on="2026-11-27")[0]
    run(postings(v2_cases, INELIGIBLE), tmp_path / "b", v2_profile, v2_registry, store, day=1, resolutions=rs)
    assert bad.state == "INELIGIBLE" and not calls
    # a possible repeat of a submitted application stays held whatever is resolved
    rec = {**v2_cases["previously_submitted_role"]["history"], "group": "synthetic", "provenance": ["synthetic"],
           "status": "SUBMITTED_USER_CONFIRMED", "posting_url": None, "requisition_id": None,
           "owner_confirmation": {"reported_on": "2026-11-16", "channel": "chat"}}
    idx = HistoryIndex.from_manifest(HistoryManifest.model_validate(
        {"schema_version": "1.0", "manifest_version": "t", "generated_on": date(2026, 11, 18), "records": [rec]}))
    store2 = Store()
    run(postings(v2_cases, "previously_submitted_role"), tmp_path / "c", v2_profile, v2_registry, store2, history=idx)
    rep = opp_for(store2, v2_cases, "previously_submitted_role")
    assert rep.state == "NEEDS_CONFIRMATION" and rep.blocking_checks == []
    rs2 = ResolutionSet().appended(kind="resolve", posting_key=rep.key, snapshot_sha256=rep.jd_sha256, check_ids=("R-PERIOD",),
                                   basis="employer_confirmation", reason="Not the same role, I think.", owner="owner",
                                   decided_on="2026-11-27")[0]
    run(postings(v2_cases, "previously_submitted_role"), tmp_path / "d", v2_profile, v2_registry, store2, day=1, history=idx,
        resolutions=rs2)
    assert rep.state == "NEEDS_CONFIRMATION" and not calls
    assert rep.conditions[0].startswith("may be the role you already applied to")


def test_a_reject_moves_the_role_to_rejected_by_owner_once(tmp_path, v2_profile, v2_registry, v2_cases, calls) -> None:
    store = Store()
    run(postings(v2_cases, HELD_DEGREE), tmp_path / "a", v2_profile, v2_registry, store)
    o = opp_for(store, v2_cases, HELD_DEGREE)
    rs = ResolutionSet().appended(kind="reject", posting_key=o.key, snapshot_sha256=o.jd_sha256,
                                  reason="Not a fit for my goals this round.", owner="owner", decided_on="2026-11-27")[0]
    rep = run(postings(v2_cases, HELD_DEGREE), tmp_path / "b", v2_profile, v2_registry, store, day=1, resolutions=rs)
    assert o.state == "REJECTED_BY_OWNER" and rep.owner_decisions == [{"id": "res-0001", "kind": "reject", "outcome": "applied"}]
    ev = next(e for e in store.events if e["to_state"] == "REJECTED_BY_OWNER")
    assert ev["actor"] == "owner" and ev["payload"]["owner_decision"] == "res-0001"
    n = len(store.events)
    run(postings(v2_cases, HELD_DEGREE), tmp_path / "c", v2_profile, v2_registry, store, day=2, resolutions=rs)
    assert o.state == "REJECTED_BY_OWNER" and len(store.events) == n


def _changed_registry(raw: dict[str, Any], tmp_path: Path) -> EvidenceRegistry:
    from internpilot.cv.registry import load_registry
    data = copy.deepcopy(raw)
    for s in data["statements"]:
        s["text"] = s["text"].replace("Led", "Drove", 1)
    p = tmp_path / "changed_registry.json"
    p.write_text(json.dumps(data), encoding="utf-8")
    return load_registry(p)


def test_a_redraft_is_made_only_when_the_cv_content_would_change(tmp_path, v2_profile, v2_registry, v2_cases, calls) -> None:
    store = Store()
    run(postings(v2_cases, CLEAR), tmp_path / "a", v2_profile, v2_registry, store)
    o = opp_for(store, v2_cases, CLEAR)
    assert o.state == "READY_FOR_OWNER_REVIEW" and len(o.resume_versions) == 1 and len(o.resume_versions[0]["content_sha256"]) == 64
    ask = ResolutionSet().appended(kind="redraft_cv", posting_key=o.key, snapshot_sha256=o.jd_sha256,
                                   reason="Please redo it with the new approved evidence.", owner="owner",
                                   decided_on="2026-11-27")[0]
    rep = run(postings(v2_cases, CLEAR), tmp_path / "b", v2_profile, v2_registry, store, day=1, resolutions=ask)
    assert len(o.resume_versions) == 1 and len(calls) == 1                  # same registry: the content would not change
    assert rep.owner_decisions == [{"id": "res-0001", "kind": "redraft_cv",
                                    "outcome": "not applied: the CV is reused (its content would not change)"}]
    assert rep.cv_actions == {"reused": 1} and rep.cv_action_details[0]["action"] == "reuse"
    raw = json.loads((Path(__file__).resolve().parents[1] / "cv" / "fixtures" / "registry_synthetic.json").read_text(encoding="utf-8"))
    changed = _changed_registry(raw, tmp_path)
    ask2 = ask.appended(kind="redraft_cv", posting_key=o.key, snapshot_sha256=o.jd_sha256,
                        reason="Please redo it now that a statement changed.", owner="owner", decided_on="2026-11-28")[0]
    rep = run(postings(v2_cases, CLEAR), tmp_path / "c", v2_profile, changed, store, day=2, resolutions=ask2)
    assert [v["version"] for v in o.resume_versions] == [1, 2] and o.state == "READY_FOR_OWNER_REVIEW"
    assert o.resume_versions[0]["content_sha256"] != o.resume_versions[1]["content_sha256"]
    # the fake tailor writes no record, so the reason is the generic one (records give specific reasons: test_c3_cv_versions)
    assert {"id": "res-0002", "kind": "redraft_cv", "outcome": "version 2 made (content changed)"} in rep.owner_decisions
    assert o.resume_versions[1]["revision_reasons"] == ["content changed"] and rep.cv_actions == {"revised": 1}
    assert o.resume_versions[0]["version"] == 1 and o.resume_versions[0]["pdf"] != o.resume_versions[1]["pdf"]   # v1 kept
    drafted = [e for e in store.events if e["to_state"] == "CV_DRAFTED"]
    assert drafted[-1]["actor"] == "owner" and drafted[-1]["payload"]["owner_decision"] == "res-0002"
    assert drafted[0]["actor"] == "system"


def test_a_cv_made_before_content_fingerprints_is_redrafted_on_request(tmp_path, v2_profile, v2_registry, v2_cases, calls) -> None:
    store = Store()
    run(postings(v2_cases, CLEAR), tmp_path / "a", v2_profile, v2_registry, store)
    o = opp_for(store, v2_cases, CLEAR)
    o.resume_versions[0].pop("content_sha256")                              # as in a state written before this version
    ask = ResolutionSet().appended(kind="redraft_cv", posting_key=o.key, snapshot_sha256=o.jd_sha256,
                                   reason="Please redo it with the new approved evidence.", owner="owner",
                                   decided_on="2026-11-27")[0]
    run(postings(v2_cases, CLEAR), tmp_path / "b", v2_profile, v2_registry, store, day=1, resolutions=ask)
    assert [v["version"] for v in o.resume_versions] == [1, 2]


def test_without_a_redraft_request_a_cv_is_never_made_again(tmp_path, v2_profile, v2_registry, v2_cases, calls) -> None:
    store = Store()
    run(postings(v2_cases, CLEAR), tmp_path / "a", v2_profile, v2_registry, store)
    raw = json.loads((Path(__file__).resolve().parents[1] / "cv" / "fixtures" / "registry_synthetic.json").read_text(encoding="utf-8"))
    run(postings(v2_cases, CLEAR), tmp_path / "b", v2_profile, _changed_registry(raw, tmp_path), store, day=1)
    assert len(calls) == 1 and len(opp_for(store, v2_cases, CLEAR).resume_versions) == 1


def test_the_file_is_append_only_and_tamper_evident(tmp_path) -> None:
    rs = ResolutionSet()
    for n in range(3):
        rs = rs.appended(kind="reject", posting_key=f"k:{n}", snapshot_sha256="b" * 64, reason="Not for me this round.",
                         owner="owner", decided_on="2026-11-27")[0]
    path = tmp_path / "owner_resolutions.json"
    rs.save(path)
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert [e.id for e in ResolutionSet.load(path).entries] == ["res-0001", "res-0002", "res-0003"]
    data = json.loads(path.read_text(encoding="utf-8"))
    edited = copy.deepcopy(data)
    edited["entries"][1]["reason"] = "Changed my mind afterwards."
    removed = copy.deepcopy(data)
    del removed["entries"][1]
    removed["file_version"] = 2
    swapped = copy.deepcopy(data)
    swapped["entries"][0], swapped["entries"][1] = swapped["entries"][1], swapped["entries"][0]
    for bad in (edited, removed, swapped):
        with pytest.raises(ResolutionError):
            ResolutionSet.from_dict(bad)


def _state(tmp_path: Path, store: Store) -> Path:
    path = tmp_path / "private" / "internpilot2" / "run" / "state.json"
    store.save(path)
    return path


def _cli(tmp_path: Path, state: Path, key: str, *extra: str) -> list[str]:
    return ["--state", str(state), "--resolutions", str(tmp_path / "private" / "internpilot2" / "owner_resolutions.json"),
            "--key", key, "--reason", "The employer confirmed this in writing.", "--decided-on", "2026-11-27", *extra]


def test_the_cli_records_a_valid_decision_only_with_write(tmp_path, v2_profile, v2_registry, v2_cases, calls, capsys) -> None:
    store = Store()
    run(postings(v2_cases, HELD_DEGREE, CLEAR), tmp_path / "a", v2_profile, v2_registry, store)
    state = _state(tmp_path, store)
    held, clear = opp_for(store, v2_cases, HELD_DEGREE), opp_for(store, v2_cases, CLEAR)
    target = tmp_path / "private" / "internpilot2" / "owner_resolutions.json"
    args = _cli(tmp_path, state, held.key, "--kind", "resolve", "--checks", "R-DEGREE", "--basis", "employer_confirmation")
    assert resolve_main(args, root=tmp_path) == 0 and not target.exists()
    assert json.loads(capsys.readouterr().out.split("\nnot written")[0])["written"] is False
    assert resolve_main([*args, "--write"], root=tmp_path) == 0 and stat.S_IMODE(target.stat().st_mode) == 0o600
    assert resolve_main([*_cli(tmp_path, state, clear.key, "--kind", "redraft_cv"), "--write"], root=tmp_path) == 0
    rs = ResolutionSet.load(target)
    assert [(e.id, e.kind) for e in rs.entries] == [("res-0001", "resolve"), ("res-0002", "redraft_cv")]
    assert rs.entries[0].snapshot_sha256 == held.jd_sha256 and rs.entries[1].prev_sha256 == rs.entries[0].entry_sha256


def test_the_cli_refuses_decisions_the_latest_evaluation_does_not_support(tmp_path, v2_profile, v2_registry, v2_cases, calls,
                                                                          capsys) -> None:
    store = Store()
    run(postings(v2_cases, HELD_DEGREE, HELD_SKILL, INELIGIBLE, CLEAR), tmp_path / "a", v2_profile, v2_registry, store)
    state = _state(tmp_path, store)
    held, skill, bad, clear = (opp_for(store, v2_cases, c) for c in (HELD_DEGREE, HELD_SKILL, INELIGIBLE, CLEAR))
    assert "R-SKILL" in skill.blocking_checks
    cases = [
        (_cli(tmp_path, state, "greenhouse:nobody:1", "--kind", "reject"), "not in the latest state"),
        (_cli(tmp_path, state, bad.key, "--kind", "resolve", "--checks", "R-ROLE", "--basis", "owner_fact"), "hard eligibility failure"),
        (_cli(tmp_path, state, skill.key, "--kind", "resolve", "--checks", "R-PERIOD", "--basis", "owner_fact"), "cannot be resolved by the owner"),
        (_cli(tmp_path, state, held.key, "--kind", "resolve", "--checks", "R-PERIOD", "--basis", "employer_confirmation"), "not named: R-DEGREE"),
        (_cli(tmp_path, state, held.key, "--kind", "resolve", "--checks", "R-DEGREE", "--basis", "owner_accepts_gap"), "cannot be resolved on the basis"),
        (_cli(tmp_path, state, clear.key, "--kind", "resolve", "--checks", "R-DEGREE", "--basis", "owner_fact"), "for a held role"),
        (_cli(tmp_path, state, held.key, "--kind", "redraft_cv"), "a redraft is for a CV waiting for your review"),
    ]
    for args, words in cases:
        assert resolve_main([*args, "--write"], root=tmp_path) == 2, words
        assert words in capsys.readouterr().out, words
    stale = copy.deepcopy(store)
    stale.opportunities[held.key].snapshots[-1]["description_sha256"] = "f" * 64
    s2 = _state(tmp_path, stale)
    assert resolve_main([*_cli(tmp_path, s2, held.key, "--kind", "reject"), "--write"], root=tmp_path) == 2
    assert "changed after its last evaluation" in capsys.readouterr().out
    old = copy.deepcopy(store)
    old.opportunities[held.key].blocking_checks = []                          # a state written before this version
    s3 = _state(tmp_path, old)
    assert resolve_main(_cli(tmp_path, s3, held.key, "--kind", "resolve", "--checks", "R-DEGREE", "--basis", "owner_fact"),
                        root=tmp_path) == 2
    assert "records no blocking check ids" in capsys.readouterr().out
    assert not (tmp_path / "private" / "internpilot2" / "owner_resolutions.json").exists()


def test_the_cli_takes_the_repository_from_root_when_run_from_an_export(tmp_path, v2_profile, v2_registry, v2_cases, calls,
                                                                          capsys, monkeypatch) -> None:
    store = Store()
    run(postings(v2_cases, HELD_DEGREE), tmp_path / "a", v2_profile, v2_registry, store)
    state = _state(tmp_path, store)
    held = opp_for(store, v2_cases, HELD_DEGREE)
    elsewhere = tmp_path / "export_like"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    args = [*_cli(tmp_path, state, held.key, "--kind", "resolve", "--checks", "R-DEGREE", "--basis", "employer_confirmation"), "--write"]
    assert resolve_main(args) == 2                                     # the default repository is not the one holding private/
    assert "must be inside the repository's private/" in capsys.readouterr().out
    assert resolve_main([*args, "--root", str(tmp_path)]) == 0
    assert ResolutionSet.load(tmp_path / "private" / "internpilot2" / "owner_resolutions.json").entries[0].check_ids == ("R-DEGREE",)
