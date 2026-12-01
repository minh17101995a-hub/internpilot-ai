"""Reuse, revise or new (report 55): the pure decision for one posting's CV, with its reasons.

Fictional candidate (the synthetic registry); the owner statement is synthetic wording. A previous version's record is
built the way the package writes it (plan and bullets), so versions made before content fingerprints are covered.
"""

from __future__ import annotations

import copy
import hashlib
import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from internpilot.cv.compose import OFFICE_TAG, compose_office_blocks
from internpilot.cv.package import cv_content_sha256
from internpilot.cv.registry import (
    EvidenceRegistry,
    RegistryError,
    load_registry,
    skill_lines_sha256,
)
from internpilot.cv.render import template_sha256
from internpilot.cv.tailor import JobTarget, plan_cv
from internpilot.cv.versions import PreviousCv, cv_action

OWNER_SOURCE = {"id": "OC1", "label": "owner statement", "kind": "owner_confirmed", "dated": "2026-11-26",
                "statement": "I confirm that I am proficient in Microsoft Office; my Excel level stays intermediate."}


def _load(tmp_path: Path, data: dict[str, Any], name: str = "r.json") -> EvidenceRegistry:
    p = tmp_path / name
    p.write_text(json.dumps(data), encoding="utf-8")
    return load_registry(p)


def _with_office(raw: dict[str, Any], tmp_path: Path, *, approve: bool) -> EvidenceRegistry:
    data = copy.deepcopy(raw)
    data["sources"].append(dict(OWNER_SOURCE))
    made, _ = compose_office_blocks(_load(tmp_path, data, "base.json"), "OC1")
    for c in made:                                                    # appended after every existing block
        block = c.as_registry_entry()
        if approve:
            block["status"] = "approved"
            block["approval"] = {"owner": "owner", "approved_on": "2026-11-27", "lines_sha256": skill_lines_sha256(block["lines"])}
        data["skill_blocks"].append(block)
    return _load(tmp_path, data, "office.json")


def record_for(registry: EvidenceRegistry, target: JobTarget, level: int = 0) -> dict[str, Any]:
    """A version's private record, as the package writes it (only the fields the decision reads)."""
    plan = plan_cv(registry, target, level)
    return {"template_sha256": template_sha256(), "jd_snapshot_sha256": target.jd_snapshot_sha256,
            "plan": {"order": list(plan.order), "projects_heading": plan.projects_heading, "project_order": list(plan.project_order),
                     "layouts": {k: list(v) for k, v in plan.layouts.items()}, "skill_block_id": plan.skill_block_id,
                     "summary_id": plan.summary_id, "employer_details": dict(plan.employer_details),
                     "compact_level": plan.compact_level},
            "bullets": [{"owner": o, "statement_id": sid, "text": registry.statement(sid).text}
                        for o, ids in plan.layouts.items() for sid in ids]}


def legacy(registry: EvidenceRegistry, target: JobTarget, version: int = 1) -> PreviousCv:
    """A version made before content fingerprints (C2's): no fingerprint, a record."""
    return PreviousCv(version, "passed", None, record_for(registry, target))


def test_no_earlier_valid_cv_is_new(registry, target) -> None:
    t = target("product")
    assert cv_action(registry, t).action == "new"
    failed = PreviousCv(1, "failed", cv_content_sha256(registry, t), record_for(registry, t))
    act = cv_action(registry, t, (failed,))
    assert (act.action, act.previous_version) == ("new", None)


def test_the_same_content_is_reused_whether_fingerprinted_or_recorded(registry, target, tmp_path) -> None:
    t = target("product")
    before = sorted(tmp_path.rglob("*"))
    fp = PreviousCv(1, "passed", cv_content_sha256(registry, t))
    assert cv_action(registry, t, (fp,)).action == "reuse"
    act = cv_action(registry, t, (legacy(registry, t),))
    assert act.action == "reuse" and act.previous_version == 1
    assert sorted(tmp_path.rglob("*")) == before                         # pure: nothing written


def test_a_posting_like_6_is_reused_when_only_an_unrelated_composed_block_was_added(raw_registry, registry, target, tmp_path) -> None:
    t = target("product")                                                # the posting does not ask for Microsoft Office
    v1 = legacy(registry, t)
    for approve in (False, True):
        act = cv_action(_with_office(raw_registry, tmp_path, approve=approve), t, (v1,))
        assert (act.action, act.skill_block_id) == ("reuse", "K-PROD"), approve


def test_a_posting_like_3_stays_reused_until_the_composed_block_is_approved(raw_registry, registry, target, tmp_path) -> None:
    asks = target("product", product=3, requirements=2, testing=2, analytics=1, **{OFFICE_TAG: 1.0})
    v1 = legacy(registry, asks)
    pending = cv_action(_with_office(raw_registry, tmp_path, approve=False), asks, (v1,))
    assert (pending.action, pending.skill_block_id) == ("reuse", "K-PROD")
    approved = cv_action(_with_office(raw_registry, tmp_path, approve=True), asks, (v1,))
    assert approved.action == "revise" and approved.reasons == ("approved Office evidence",)
    assert approved.skill_block_id == "K-PROD+office" and approved.previous_version == 1


def test_the_reasons_name_what_changed(raw_registry, registry, target, tmp_path) -> None:
    t = target("product")
    v1 = legacy(registry, t)
    moved = replace(t, jd_snapshot_sha256=hashlib.sha256(b"a changed posting").hexdigest())
    assert cv_action(registry, moved, (v1,)).reasons == ("JD snapshot changed",)
    edited = copy.deepcopy(raw_registry)
    for s in edited["statements"]:
        s["text"] = s["text"].replace("Led", "Drove", 1)
    act = cv_action(_load(tmp_path, edited), t, (v1,))
    assert act.action == "revise" and act.reasons == ("statements changed",)
    growth = target("marketing_growth", growth=3, partnerships=2, acquisition=2)
    other = cv_action(registry, growth, (legacy(registry, t),))
    assert other.action == "revise" and "skills block changed" in other.reasons


def test_a_fingerprinted_version_is_compared_exactly(raw_registry, registry, target, tmp_path) -> None:
    asks = target("product", product=3, requirements=2, testing=2, analytics=1, **{OFFICE_TAG: 1.0})
    old = PreviousCv(2, "passed", cv_content_sha256(registry, asks), record_for(registry, asks))
    approved = _with_office(raw_registry, tmp_path, approve=True)
    act = cv_action(approved, asks, (PreviousCv(1, "passed", "0" * 64), old))
    assert act.action == "revise" and act.previous_version == 2 and act.reasons == ("approved Office evidence",)
    bare = cv_action(approved, asks, (PreviousCv(2, "passed", cv_content_sha256(registry, asks)),))
    assert bare.reasons == ("content changed",)                         # no record: the generic reason


def test_the_inputs_are_left_untouched(registry, target) -> None:
    t = target("product")
    prev = (legacy(registry, t),)
    snapshot = copy.deepcopy(prev[0].record)
    cv_action(registry, t, prev)
    assert prev[0].record == snapshot


def test_owner_confirmed_blocks_must_come_after_every_other_block(raw_registry, tmp_path) -> None:
    data = copy.deepcopy(raw_registry)
    data["sources"].append(dict(OWNER_SOURCE))
    made, _ = compose_office_blocks(_load(tmp_path, data, "base.json"), "OC1")
    data["skill_blocks"].insert(1, made[0].as_registry_entry())         # before K-GROW
    with pytest.raises(RegistryError, match="must come after all other skills blocks"):
        _load(tmp_path, data, "bad.json")
