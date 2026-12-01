"""Evidence registry validation and deterministic planning (no rendering). Fixture: a fictional candidate."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest

from internpilot.cv.registry import EvidenceRegistry, RegistryError, load_registry
from internpilot.cv.tailor import JobTarget, PlanOverrides, build_content, paragraphs, plan_cv


def _load(tmp_path: Path, data: dict[str, Any]) -> EvidenceRegistry:
    p = tmp_path / "r.json"
    p.write_text(json.dumps(data), encoding="utf-8")
    return load_registry(p)


def test_registry_loads_and_has_a_stable_fingerprint(registry: EvidenceRegistry, raw_registry: dict[str, Any], tmp_path: Path) -> None:
    assert len(registry.sha256()) == 64 and registry.sha256() == _load(tmp_path, raw_registry).sha256()
    changed = copy.deepcopy(raw_registry)
    changed["statements"][0]["text"] += " in 2025"
    assert _load(tmp_path, changed).sha256() != registry.sha256()
    assert {"120K+", "300+", "5+", "3.4/4.0", "2027"} <= set(registry.numeric_tokens())


@pytest.mark.parametrize(("mutate", "expect"), [
    (lambda d: d["statements"][0].update(status="approved", sources=["S2"]), "appears only in prepared CVs"),
    (lambda d: d["layouts"]["R1"].append(["G1", "G2a"]), "do not state the same achievements"),
    (lambda d: d["layouts"]["R1"].append(["G1", "G2", "G2a"]), "stated twice"),
    (lambda d: d["statements"][1].update(sources=["NOPE"]), "unknown source"),
    (lambda d: d["layouts"].update(R3=[["M1"]]), "not owned by it"),
    (lambda d: d["layouts"].pop("P1"), "no layout"),
    (lambda d: d["constraints"].update(forbidden_patterns=["("]), "forbidden pattern"),
    (lambda d: d["skill_blocks"][0]["lines"].pop(), "last line must be the Languages line"),
    (lambda d: [s.update(status="pending_review", sources=["S2"]) for s in d["summaries"]], "no approved summary"),
    (lambda d: d["statements"].append(dict(d["statements"][0])), "duplicate statement id"),
    (lambda d: d.update(unexpected=1), "Extra inputs are not permitted"),
])
def test_inconsistent_registry_is_refused(raw_registry: dict[str, Any], tmp_path: Path, mutate: Any, expect: str) -> None:
    mutate(raw_registry)
    with pytest.raises(RegistryError) as e:
        _load(tmp_path, raw_registry)
    assert expect in str(e.value)
    assert "Orbital" not in str(e.value) and "alex.tan" not in str(e.value)  # never echoes registry content


def test_missing_or_broken_file(tmp_path: Path) -> None:
    with pytest.raises(RegistryError, match="not found"):
        load_registry(tmp_path / "none.json")
    (tmp_path / "bad.json").write_text("{", encoding="utf-8")
    with pytest.raises(RegistryError, match="not valid JSON"):
        load_registry(tmp_path / "bad.json")


def test_plan_is_deterministic_and_uses_only_approved_entries(registry: EvidenceRegistry, target: Any) -> None:
    a, b = plan_cv(registry, target()), plan_cv(registry, target())
    assert a == b and a.pending_items == ()
    used = {i for ids in a.layouts.values() for i in ids}
    assert "M2p" not in used and a.summary_id == "S-PROD" and a.skill_block_id == "K-PROD"
    assert a.order == ("projects", "experience") and a.projects_heading == "SELECTED PRODUCT PROJECTS"
    g = plan_cv(registry, target("bd_partnerships", partnerships=3, outreach=2))
    assert g.summary_id == "S-GROW" and g.skill_block_id == "K-GROW" and g.order == ("experience", "projects")
    assert g.layouts["R2"][0] in ("M2a", "M2")  # the partnerships bullet leads its role


def test_pending_entries_need_an_explicit_owner_choice(registry: EvidenceRegistry, target: Any) -> None:
    t = target("sales", partnerships=3, outreach=5)
    assert plan_cv(registry, t).summary_id != "S-DRAFT"
    with pytest.raises(ValueError, match="pending review"):
        plan_cv(registry, t, overrides=PlanOverrides(summary_id="S-DRAFT"))
    with pytest.raises(ValueError, match="pending review"):
        plan_cv(registry, t, overrides=PlanOverrides(layouts={"R2": ("M1", "M2p", "M2b")}))
    p = plan_cv(registry, t, overrides=PlanOverrides(summary_id="S-DRAFT", skill_block_id="K-DRAFT", layouts={"R2": ("M2p", "M1", "M2b")}), include_pending=True)
    assert p.pending_items == ("M2p", "skills:K-DRAFT", "summary:S-DRAFT") and p.layouts["R2"] == ("M2p", "M1", "M2b")


def test_compaction_shortens_the_least_relevant_role_first(registry: EvidenceRegistry, target: Any) -> None:
    t = target()
    p0 = plan_cv(registry, t)
    counts = [sum(len(v) for v in plan_cv(registry, t, lvl).layouts.values()) for lvl in range(p0.max_compact_level + 1)]
    assert counts == sorted(counts, reverse=True) and counts[0] > counts[-1] and p0.max_compact_level == 3
    # level 1 switches the least relevant role or project that has a shorter layout, and nothing else
    shorter = [o for o in registry.owner_keys() if len({len(a) for a in registry.layouts[o]}) > 1]
    least = min(shorter, key=lambda o: (p0.owner_relevance[o], -registry.owner_keys().index(o)))
    p1 = plan_cv(registry, t, 1)
    assert len(p1.layouts[least]) < len(p0.layouts[least])
    assert all(p1.layouts[o] == p0.layouts[o] for o in registry.owner_keys() if o != least)
    with pytest.raises(ValueError, match="compact_level"):
        plan_cv(registry, t, p0.max_compact_level + 1)
    for lvl in range(p0.max_compact_level + 1):  # every level still states every achievement exactly once
        for owner, ids in plan_cv(registry, t, lvl).layouts.items():
            atoms = [a for i in ids for a in registry.statement(i).atoms]
            assert sorted(atoms) == sorted({a for i in registry.layouts[owner][0] for a in registry.statement(i).atoms})


def test_overrides_are_validated(registry: EvidenceRegistry, target: Any) -> None:
    for bad in (PlanOverrides(layouts={"R1": ("G1",)}), PlanOverrides(layouts={"ZZ": ("G1",)}), PlanOverrides(projects_heading="MY PROJECTS"),
                PlanOverrides(order=("experience", "experience")), PlanOverrides(employer_details={"ORB": " – Unicorn"}), PlanOverrides(skill_block_id="nope")):
        with pytest.raises(ValueError):
            plan_cv(registry, target(), overrides=bad)


def test_avoid_terms_pick_the_approved_alternative_wording(registry: EvidenceRegistry, target: Any) -> None:
    t = JobTarget("k", "Acme", "Intern", "product", {"product": 1}, "a" * 64, avoid_terms=("payments",))
    p = plan_cv(registry, t)
    assert p.employer_details["ORB"] == " – Software company, Testville"
    assert plan_cv(registry, target()).employer_details["ORB"] == " – Payments platform, Testville"


def test_a_cv_needs_a_verified_jd_and_a_known_family() -> None:
    with pytest.raises(ValueError, match="JD snapshot"):
        JobTarget("k", "Acme", "Intern", "product", {}, "")
    with pytest.raises(ValueError, match="family"):
        JobTarget("k", "Acme", "Intern", "wizardry", {}, "a" * 64)


def test_content_contains_only_registry_strings(registry: EvidenceRegistry, target: Any) -> None:
    content = build_content(registry, plan_cv(registry, target()))
    paras = paragraphs(content)
    known = {s.text for s in registry.statements} | {m.text for m in registry.summaries}
    known |= {f"{label}: {text}" for b in registry.skill_blocks for label, text in b.lines}
    bullets = [b for p in content["projects"] for b in p["bullets"]] + [b for e in content["experience"] for r in e["roles"] for b in r["bullets"]]
    assert all(b in known for b in bullets) and content["summary"] in known
    assert paras[:3] == [registry.header.name, registry.header.contact, registry.header.availability]
    assert paras.index("SELECTED PRODUCT PROJECTS") < paras.index("EXPERIENCE") < paras.index("SKILLS")
