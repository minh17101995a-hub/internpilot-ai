"""The planner with career positioning (report 55, section 29). Fictional registry; synthetic positionings.

Summaries and skills blocks follow the family and the JD, not registry order; a real tie falls to registry order and
the trace says so. Sections follow the family; bullets follow relevance; optional bullets are left out only toward the
readability aim, never a core one or a role's last, and each omission is recorded with its reason.
"""

from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from internpilot.cv.positioning import Positioning
from internpilot.cv.registry import EvidenceRegistry, load_registry
from internpilot.cv.tailor import JobTarget, PlanOverrides, build_content, core_atoms, plan_cv

LANG = ["Languages", "English (professional); Malay (conversational)."]
GENERIC_TERMS = {"product": 3.0, "governance": 4.0, "coordination": 3.0, "ai": 2.0, "safeguards": 2.0}
JD = {
    "ai_product": {"ai_assisted_development": 3.0, "prototyping": 2.0, "requirements": 2.0, "testing": 2.0},
    "financial_products": {"financial_products": 3.0, "product_adoption": 2.0, "customer_analysis": 2.0},
    "product_delivery": {"requirements": 3.0, "uat": 3.0, "kpi_governance": 2.0, "dashboards": 1.0},
    "growth_marketing": {"partnerships": 3.0, "growth_marketing": 2.0, "experimentation": 1.0},
}


def _load(tmp_path: Path, data: dict[str, Any], name: str = "r.json") -> EvidenceRegistry:
    p = tmp_path / name
    p.write_text(json.dumps(data), encoding="utf-8")
    return load_registry(p)


def positioned(raw: dict[str, Any]) -> dict[str, Any]:
    """The fixture plus summaries and skills blocks that tie with the first entries on generic tags."""
    data = copy.deepcopy(raw)
    data["summaries"] += [
        {"id": "S-AI", "tags": ["product"], "sources": ["S1"], "status": "approved",
         "text": "Product candidate who builds AI-assisted workflow prototypes, writes requirements and acceptance "
                 "criteria, and tests each release with users before it ships."},
        {"id": "S-FIN", "tags": ["product"], "sources": ["S1"], "status": "approved",
         "text": "Product candidate from a payments platform who drove product adoption and onboarding, and turned "
                 "customer segmentation into features for new markets."},
        {"id": "S-DEL", "tags": ["product"], "sources": ["S1"], "status": "approved",
         "text": "Product candidate who runs quarterly KPI reviews and dashboards, coordinates user acceptance testing "
                 "with stakeholders, and keeps requirements traceable from backlog to release."},
        {"id": "S-AI2", "tags": ["product"], "sources": ["S2"], "status": "pending_review",
         "text": "AI product builder: AI-assisted development, prompt design, workflow automation, rapid prototyping, "
                 "requirements, regression testing and user acceptance testing."},
    ]
    data["skill_blocks"][2:2] = [
        {"id": "K-AI", "tags": ["product"], "sources": ["S1"], "status": "approved",
         "lines": [["AI & Prototyping", "AI-assisted development; prompt design; workflow automation; rapid prototyping."],
                   ["Product", "Requirements and acceptance criteria; regression testing."], LANG]},
        {"id": "K-FIN", "tags": ["product"], "sources": ["S1"], "status": "approved",
         "lines": [["Financial Products", "Payments and wallet products; product adoption and onboarding analysis."],
                   ["Analytics", "Customer segmentation; dashboards; Excel (Intermediate)."], LANG]},
    ]
    data["constraints"]["project_headings"]["analytics_ai"] = "SELECTED AI PROJECTS"
    return data


# the role family and planning terms screening would give such a posting (the generic tags are deliberately heavy)
FAMILY = {"ai_product": "product", "financial_products": "product", "product_delivery": "product",
          "growth_marketing": "marketing_growth"}
TERMS = {"growth_marketing": {"growth": 3.0, "governance": 3.0, "coordination": 2.0, "partnerships": 2.0}}


def target_for(career: str, family: str | None = None, terms: dict[str, float] | None = None,
               jd: dict[str, float] | None = None) -> JobTarget:
    return JobTarget("greenhouse:acme:1", "Acme Robotics", "Product Intern", family or FAMILY[career],
                     terms or TERMS.get(career, GENERIC_TERMS), hashlib.sha256(b"jd").hexdigest(),
                     positioning=Positioning(career, JD[career] if jd is None else jd))


@pytest.fixture
def reg(raw_registry: dict[str, Any], tmp_path: Path) -> EvidenceRegistry:
    return _load(tmp_path, positioned(raw_registry))


@pytest.mark.parametrize(("career", "summary", "skills"), [
    ("ai_product", "S-AI", "K-AI"), ("financial_products", "S-FIN", "K-FIN"),
    ("product_delivery", "S-DEL", "K-PROD"), ("growth_marketing", "S-GROW", "K-GROW"),
])
def test_summary_and_skills_follow_the_family_and_the_jd(reg: EvidenceRegistry, career: str, summary: str, skills: str) -> None:
    p = plan_cv(reg, target_for(career))
    assert (p.career, p.summary_id, p.skill_block_id) == (career, summary, skills), p.trace
    assert not any("registry order" in line for line in p.trace)        # chosen on substance, not on position


def test_the_broad_first_summary_wins_no_family(reg: EvidenceRegistry) -> None:
    # S-PROD comes first and mentions a little of everything; it is never the best fit for a positioned posting
    assert all(plan_cv(reg, target_for(c)).summary_id != "S-PROD" for c in JD)


def test_generic_ties_do_not_default_to_the_first_entry(raw_registry: dict[str, Any], tmp_path: Path) -> None:
    data = copy.deepcopy(raw_registry)
    data["summaries"] = [
        {"id": "S-G1", "tags": ["product"], "sources": ["S1"], "status": "approved",
         "text": "Product candidate with broad experience across teams, now completing a master's degree in analytics."},
        {"id": "S-G2", "tags": ["product"], "sources": ["S1"], "status": "approved",
         "text": "Product candidate who writes requirements and runs user acceptance testing with stakeholders."},
    ]
    p = plan_cv(_load(tmp_path, data), target_for("product_delivery"))
    assert p.summary_id == "S-G2" and not any("registry order" in line for line in p.trace)


def test_a_real_tie_falls_to_registry_order_and_the_trace_says_so(raw_registry: dict[str, Any], tmp_path: Path) -> None:
    data = copy.deepcopy(raw_registry)
    first = "Product candidate with dashboards and requirements experience across two teams in a payments firm."
    second = "Product candidate with requirements and dashboards experience across two teams in a payments firm."
    data["summaries"] = [{"id": "S-T1", "tags": ["product"], "sources": ["S1"], "status": "approved", "text": first},
                         {"id": "S-T2", "tags": ["product"], "sources": ["S1"], "status": "approved", "text": second}]
    p = plan_cv(_load(tmp_path, data), target_for("product_delivery"))
    assert p.summary_id == "S-T1" and any("tie with S-T2 broken by registry order" in x for x in p.trace)
    data["summaries"].reverse()
    assert plan_cv(_load(tmp_path, data, "b.json"), target_for("product_delivery")).summary_id == "S-T2"


def test_pending_entries_are_never_chosen_however_relevant(reg: EvidenceRegistry) -> None:
    p = plan_cv(reg, target_for("ai_product"))
    assert p.summary_id == "S-AI" and p.pending_items == ()             # S-AI2 is more on topic but pending


def test_sections_and_heading_follow_the_family(reg: EvidenceRegistry, raw_registry: dict[str, Any], tmp_path: Path) -> None:
    orders = {c: plan_cv(reg, target_for(c)).order for c in JD}
    assert orders["ai_product"] == orders["product_delivery"] == ("projects", "experience")
    assert orders["financial_products"] == orders["growth_marketing"] == ("experience", "projects")
    assert plan_cv(reg, target_for("ai_product")).projects_heading == "SELECTED AI PROJECTS"
    assert plan_cv(reg, target_for("product_delivery")).projects_heading == "SELECTED PRODUCT PROJECTS"
    data = positioned(raw_registry)
    data["constraints"]["projects_first_families"] = ["financial_products"]   # a registry may decide by career id
    named = _load(tmp_path, data, "named.json")
    assert plan_cv(named, target_for("financial_products")).order == ("projects", "experience")
    assert plan_cv(named, target_for("ai_product")).order == ("experience", "projects")


def test_bullets_follow_relevance_and_roles_stay_in_order(reg: EvidenceRegistry) -> None:
    growth = plan_cv(reg, target_for("growth_marketing", family="bd_partnerships", terms={"partnerships": 3.0},
                                     jd={"partnerships": 3.0}))
    assert growth.layouts["R2"][0] in ("M2", "M2a")                      # the partnerships bullet leads its role
    ai = plan_cv(reg, target_for("ai_product"))
    assert ai.layouts["P1"][0] == "X1"                                   # AI-assisted requirements before testing
    content = build_content(reg, ai)
    assert [x["org"] for x in content["experience"]] == [e.org for e in reg.employers]


def _atoms(reg: EvidenceRegistry, ids: tuple[str, ...]) -> list[str]:
    return [a for i in ids for a in reg.statement(i).atoms]


def test_optional_bullets_are_left_out_toward_the_aim_never_core_or_last(reg: EvidenceRegistry) -> None:
    t = target_for("ai_product")
    assert plan_cv(reg, t).omissions == ()                               # the fixture is well under 500 words
    p = plan_cv(reg, t, word_target=170)
    assert p.omissions and p.words <= plan_cv(reg, t).words and p == plan_cv(reg, t, word_target=170)
    for o in reg.owner_keys():
        stated, left = _atoms(reg, p.layouts[o]), [a for x in p.omissions if x.owner == o for a in x.atoms]
        full = {a for i in reg.layouts[o][0] for a in reg.statement(i).atoms}
        assert p.layouts[o] and set(p.core[o]) <= set(stated)            # a bullet kept; every core one stated
        assert not set(left) & set(p.core[o]) and set(stated) | set(left) == full and not set(stated) & set(left)
    assert all("optional" in x.reason and "words" in x.reason for x in p.omissions)
    assert any(line.startswith("words: ") for line in p.trace)


def test_an_owner_specified_layout_is_never_trimmed(reg: EvidenceRegistry) -> None:
    ov = PlanOverrides(layouts={"R2": ("M1", "M2a", "M2b")})
    p = plan_cv(reg, target_for("ai_product"), overrides=ov, word_target=150)
    assert p.layouts["R2"] == ("M1", "M2a", "M2b") and not any(x.owner == "R2" for x in p.omissions)


def test_core_depends_on_the_family_and_the_jd(reg: EvidenceRegistry) -> None:
    growth = core_atoms(reg, target_for("growth_marketing"))
    ai = core_atoms(reg, target_for("ai_product"))
    assert {"m1", "m2"} <= set(growth["R2"])                             # marketing achievements are core for growth
    assert "x1" in ai["P1"] and ai["R2"]                                 # every role keeps its most relevant one
    assert set(ai["R2"]) < set(growth["R2"]) or set(ai["R2"]) != set(growth["R2"])


def test_the_trace_records_the_positioning_and_the_choices(reg: EvidenceRegistry) -> None:
    trace = plan_cv(reg, target_for("financial_products")).trace
    assert trace[0].startswith("positioning: financial_products (Financial Products & Digital Platforms)")
    assert any(x.startswith("skills: K-FIN (relevance") for x in trace) and any(x.startswith("summary: S-FIN (") for x in trace)
