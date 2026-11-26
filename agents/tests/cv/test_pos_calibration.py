"""Calibration after the P4.4 session's review of the real preview (report 55, section 30): one test per rule (a) to (g).

Generic phrases and fictional postings only: the rules are not tuned on any real posting's or registry's text.
Relevance scores stay as they were (`agents/tests/screening/test_pos_relevance_unchanged.py`).
"""

from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from internpilot.cv.compose import OFFICE_TAG, compose_office_blocks
from internpilot.cv.positioning import (
    Positioning,
    classify_career,
    jd_tags,
    positioning_for,
    tags_in,
)
from internpilot.cv.registry import EvidenceRegistry, load_registry, skill_lines_sha256
from internpilot.cv.tailor import JobTarget, plan_cv


def jd(*lines: str) -> str:
    return "\n".join(lines)


# ---- (a) partnerships needs business-development context ---------------------------------------------------------
@pytest.mark.parametrize(("text", "tagged"), [
    ("Met suppliers and logistics partners every week", False),
    ("Our partners include leading banks", False),
    ("Built a partner programme with 40 resellers", True),
    ("Scaled a partner referral program to 300+ partners", True),
    ("Led business development and strategic alliances in two markets", True),
    ("Managed partnerships with affiliates", True),
])
def test_a_partners_alone_is_not_partnerships(text: str, tagged: bool) -> None:
    assert ("partnerships" in tags_in(text)) is tagged


# ---- (b) improvements of a process or workflow are process improvement --------------------------------------------
@pytest.mark.parametrize(("text", "tagged"), [
    ("Turned the survey insights into a short list of checkout improvements", True),
    ("Improved the month-end reporting workflow for the operations team", True),
    ("Made improvements to the onboarding process", True),
    ("Streamlined the approval steps", True),
    ("Improved user satisfaction scores", False),
    ("Improved the landing page copy", False),
])
def test_b_process_and_workflow_improvements(text: str, tagged: bool) -> None:
    assert ("process_improvement" in tags_in(text)) is tagged


# ---- (c) user growth, volumes and money figures are commercial impact ---------------------------------------------
@pytest.mark.parametrize(("text", "tagged"), [
    ("Shipped a referral flow, helping the app reach 58K+ new users", True),
    ("Grew monthly trading volume by 30%", True),
    ("Cut vendor costs, saving S$40,000 a year", True),
    ("Onboarded 1,200 merchants in the first quarter", True),
    ("Led a team of 5 people", False),
    ("Wrote 12 user stories for the checkout flow", False),
])
def test_c_user_growth_volume_and_money_figures(text: str, tagged: bool) -> None:
    assert ("commercial_impact" in tags_in(text)) is tagged


# ---- (d) finance words in a title count toward financial products --------------------------------------------------
def test_d_finance_in_the_title_counts_and_a_finance_team_does_not() -> None:
    title = "Product Analyst Intern, Supply Chain Finance"
    assert "financial_products" in jd_tags(title, None)
    career, basis = classify_career(title, jd_tags(title, None), family="product")
    assert career == "financial_products" and "title intent" in basis[0]
    assert "financial_products" not in tags_in("Work with the finance team on budgets and forecasts")
    assert "financial_products" in tags_in("Support the trade finance and consumer banking products")


# ---- (e) a title naming AI or finance decides, unless the body clearly outweighs it ---------------------------------
MIXED_BODY = jd("Write requirements and user stories with stakeholders.",
                "Coordinate user acceptance testing for each release.",
                "Prototype AI-assisted features with the engineers.",
                "Track KPIs on the team dashboard.")
DELIVERY_BODY = jd("Write requirements and user stories with stakeholders.",
                   "Coordinate user acceptance testing (UAT) for each release.",
                   "Define KPIs and maintain dashboards for the steering group.",
                   "Run sprint reviews with the cross-functional team.",
                   "Keep the backlog and the acceptance criteria up to date.")


def test_e_an_ai_title_decides_unless_the_body_clearly_outweighs_it() -> None:
    mixed = positioning_for("GenAI Product Intern", MIXED_BODY, family="product")
    assert mixed.career == "ai_product" and "title intent" in mixed.basis[0]
    delivery = positioning_for("Machine Learning Product Intern", DELIVERY_BODY, family="product")
    assert delivery.career == "product_delivery" and "clearly outweighs" in delivery.basis[0]


def test_e_a_finance_title_decides_the_same_way() -> None:
    assert positioning_for("Payments Product Intern", MIXED_BODY, family="product").career == "financial_products"
    assert positioning_for("Payments Product Intern", DELIVERY_BODY, family="product").career == "product_delivery"
    assert positioning_for("Fraud Investigation Intern", None).career != "financial_products"   # not "invest"


# ---- (f) breadth: only tags the posting does not value are penalised -----------------------------------------------
def _load(tmp_path: Path, data: dict[str, Any], name: str = "r.json") -> EvidenceRegistry:
    p = tmp_path / name
    p.write_text(json.dumps(data), encoding="utf-8")
    return load_registry(p)


def _summary(sid: str, text: str) -> dict[str, Any]:
    return {"id": sid, "tags": ["product"], "sources": ["S1"], "status": "approved", "text": text}


def _delivery_target(jd_tags_: dict[str, float] | None = None, terms: dict[str, float] | None = None) -> JobTarget:
    return JobTarget("greenhouse:acme:1", "Acme Robotics", "Product Analyst Intern", "product", terms or {"product": 3.0},
                     hashlib.sha256(b"jd").hexdigest(),
                     positioning=Positioning("product_delivery", jd_tags_ or {"requirements": 3.0, "uat": 3.0, "kpi_governance": 2.0}))


def test_f_relevant_richness_is_not_penalised_unrelated_breadth_is(raw_registry: dict[str, Any], tmp_path: Path) -> None:
    data = copy.deepcopy(raw_registry)
    data["summaries"] = [
        _summary("S-BROAD", "Candidate with requirements and user acceptance testing experience, who also ran influencer "
                            "campaigns, social media content, brand partnerships and a crypto trading community."),
        _summary("S-NARROW", "Candidate who writes requirements and coordinates user acceptance testing for each release."),
        _summary("S-RICH", "Candidate who writes requirements, coordinates user acceptance testing with stakeholders, "
                           "tracks KPIs on dashboards and plans regression testing for every release."),
    ]
    reg = _load(tmp_path, data)
    assert plan_cv(reg, _delivery_target()).summary_id == "S-RICH"            # more of what the posting asks wins
    data["summaries"] = data["summaries"][:2]
    assert plan_cv(_load(tmp_path, data, "b.json"), _delivery_target()).summary_id == "S-NARROW"   # broad loses


# ---- (g) the approved Office variant when the posting asks for Office tools ----------------------------------------
OWNER_SOURCE = {"id": "OC1", "label": "owner statement", "kind": "owner_confirmed", "dated": "2026-11-26",
                "statement": "I confirm that I am proficient in Microsoft Office; my Excel level stays intermediate."}


def _with_office(raw: dict[str, Any], tmp_path: Path) -> EvidenceRegistry:
    data = copy.deepcopy(raw)
    data["sources"].append(dict(OWNER_SOURCE))
    made, _ = compose_office_blocks(_load(tmp_path, data, "base.json"), "OC1")
    for c in made:
        block = c.as_registry_entry()
        block["status"] = "approved"
        block["approval"] = {"owner": "owner", "approved_on": "2026-11-27", "lines_sha256": skill_lines_sha256(block["lines"])}
        data["skill_blocks"].append(block)
    return _load(tmp_path, data, "office.json")


def test_g_the_office_variant_is_preferred_only_when_the_posting_asks(raw_registry: dict[str, Any], tmp_path: Path) -> None:
    reg = _with_office(raw_registry, tmp_path)
    plain = plan_cv(reg, _delivery_target())
    assert plain.skill_block_id == "K-PROD"                                    # no Office signal: the original block
    asked = plan_cv(reg, _delivery_target({"requirements": 3.0, "uat": 3.0, "office": 1.0}))
    assert asked.skill_block_id == "K-PROD+office" and any("Office variant" in x for x in asked.trace)
    by_need = plan_cv(reg, _delivery_target(terms={"product": 3.0, OFFICE_TAG: 1.0}))
    assert by_need.skill_block_id == "K-PROD+office"                          # screening found the tool among its needs


def test_g_a_variant_that_is_not_approved_is_never_used(raw_registry: dict[str, Any], tmp_path: Path) -> None:
    data = copy.deepcopy(raw_registry)
    data["sources"].append(dict(OWNER_SOURCE))
    made, _ = compose_office_blocks(_load(tmp_path, data, "base.json"), "OC1")
    data["skill_blocks"] += [c.as_registry_entry() for c in made]             # pending: no approval of its lines
    reg = _load(tmp_path, data, "pending.json")
    assert plan_cv(reg, _delivery_target({"requirements": 3.0, "office": 1.0})).skill_block_id == "K-PROD"
