"""The revised QA check A7 (report 55, section 29), on content built from plans. Pure: no document tools needed.

Every role and project keeps an achievement; every core achievement and every included one appears exactly once, in
registry wording; every achievement left out is optional and recorded with its reason. Without a selection, A7 keeps
the earlier rule (every recorded achievement, exactly once). Fictional registry only.
"""

from __future__ import annotations

import copy
import hashlib
import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from internpilot.cv.positioning import Positioning
from internpilot.cv.qa import A7_RULE, A7_RULE_ALL, Selection, achievements_check, bullets_by_owner
from internpilot.cv.registry import EvidenceRegistry, load_registry
from internpilot.cv.tailor import CvPlan, JobTarget, Omission, build_content, core_atoms, plan_cv

AI = JobTarget("greenhouse:acme:1", "Acme Robotics", "AI Product Intern", "product", {"product": 3.0, "ai": 2.0},
               hashlib.sha256(b"jd").hexdigest(),
               positioning=Positioning("ai_product", {"ai_assisted_development": 3.0, "requirements": 2.0}))


@pytest.fixture
def trimmed(registry: EvidenceRegistry) -> tuple[CvPlan, dict[str, Any], Selection]:
    plan = plan_cv(registry, AI, word_target=170)
    assert plan.omissions, "the fixture must leave something out at this aim"
    return plan, build_content(registry, plan), Selection(core_atoms(registry, AI), plan.omissions)


def check(registry: EvidenceRegistry, content: dict[str, Any], selection: Selection | None) -> tuple[bool, str]:
    return achievements_check(registry, bullets_by_owner(registry, content), selection)


def test_a_plan_with_recorded_omissions_passes(registry: EvidenceRegistry, trimmed: Any) -> None:
    plan, content, selection = trimmed
    ok, detail = check(registry, content, selection)
    assert ok, detail
    assert f"{sum(len(x.atoms) for x in plan.omissions)} optional left out" in detail
    assert selection.core == plan.core                                   # QA's own recomputation agrees with the plan


def test_the_earlier_rule_still_applies_without_a_selection(registry: EvidenceRegistry, trimmed: Any) -> None:
    _, content, _ = trimmed
    assert not check(registry, content, None)[0]                         # left-out achievements fail the old rule
    full = build_content(registry, plan_cv(registry, AI))
    assert check(registry, full, None) == (True, check(registry, full, None)[1]) and check(registry, full, None)[0]
    assert "earlier" not in A7_RULE_ALL and "recorded with its reason" in A7_RULE


def _drop(content: dict[str, Any], text: str) -> dict[str, Any]:
    out = copy.deepcopy(content)
    for p in out["projects"]:
        p["bullets"] = [b for b in p["bullets"] if b != text]
    for e in out["experience"]:
        for r in e["roles"]:
            r["bullets"] = [b for b in r["bullets"] if b != text]
    return out


@pytest.fixture
def full(registry: EvidenceRegistry) -> tuple[CvPlan, dict[str, Any], Selection]:
    plan = plan_cv(registry, AI)                                         # under the aim: nothing left out
    assert plan.omissions == ()
    return plan, build_content(registry, plan), Selection(core_atoms(registry, AI))


def test_a_missing_core_achievement_fails(registry: EvidenceRegistry, full: Any) -> None:
    plan, content, selection = full
    owner = next(o for o in registry.owner_keys() if len(plan.layouts[o]) > 1)
    core_bullet = next(i for i in plan.layouts[owner] if set(registry.statement(i).atoms) & set(selection.core[owner]))
    ok, detail = check(registry, _drop(content, registry.statement(core_bullet).text), selection)
    assert not ok and "core achievement is missing" in detail


def test_a_silent_omission_fails(registry: EvidenceRegistry, full: Any) -> None:
    plan, content, selection = full
    optional = [(o, i) for o in registry.owner_keys() for i in plan.layouts[o]
                if len(plan.layouts[o]) > 1 and not set(registry.statement(i).atoms) & set(selection.core[o])]
    assert optional, "the AI posting leaves some marketing bullets optional"
    ok, detail = check(registry, _drop(content, registry.statement(optional[0][1]).text), selection)
    assert not ok and "without a recorded reason" in detail


@pytest.mark.parametrize("bad", ["no_reason", "core_recorded", "unknown_statement"])
def test_a_wrong_omission_record_fails(registry: EvidenceRegistry, trimmed: Any, bad: str) -> None:
    plan, content, selection = trimmed
    first = plan.omissions[0]
    if bad == "no_reason":
        omitted = (replace(first, reason=" "), *plan.omissions[1:])
        expect = "without its reason"
    elif bad == "core_recorded":
        owner = first.owner
        core_id = next(i for i in plan.layouts[owner] if set(registry.statement(i).atoms) & set(selection.core[owner]))
        omitted = (*plan.omissions, Omission(owner, core_id, registry.statement(core_id).atoms, "left out"))
        expect = "recorded as left out"
    else:
        omitted = (replace(first, statement_id="NOPE"), *plan.omissions[1:])
        expect = "names no statement"
    ok, detail = check(registry, content, replace(selection, omitted=omitted))
    assert not ok and expect in detail


def test_a_role_without_achievements_or_a_repeat_fails(registry: EvidenceRegistry, trimmed: Any) -> None:
    _, content, selection = trimmed
    emptied = copy.deepcopy(content)
    emptied["experience"][-1]["roles"][-1]["bullets"] = []
    assert "no achievement" in check(registry, emptied, selection)[1]
    doubled = copy.deepcopy(content)
    role = doubled["experience"][0]["roles"][0]
    role["bullets"] = role["bullets"] + role["bullets"][:1]
    assert "stated twice" in check(registry, doubled, selection)[1]


def test_a_pending_draft_statement_can_never_be_core_or_stated(raw_registry: dict[str, Any], tmp_path: Path) -> None:
    data = copy.deepcopy(raw_registry)
    data["statements"].append({"id": "X9", "owner": "P1", "text": "Drafted an AI agent roadmap for the prototype",
                               "atoms": ["x9"], "tags": ["ai"], "sources": ["S2"], "status": "pending_review"})
    data["layouts"]["P1"].append(["X1", "X2"])          # an unplaced draft adds nothing to any layout's achievements
    p = tmp_path / "r.json"
    p.write_text(json.dumps(data), encoding="utf-8")
    reg = load_registry(p)
    assert "x9" not in core_atoms(reg, AI)["P1"]
    assert "X9" not in {i for ids in plan_cv(reg, AI).layouts.values() for i in ids}
