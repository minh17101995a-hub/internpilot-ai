"""Career families and JD-specific tags (report 55, section 29). Synthetic postings from fictional employers only.

Each posting below is an archetype of one family, written for this test: no real posting text, employer or person.
"""

from __future__ import annotations

import pytest

from internpilot.cv.positioning import (
    CAREERS,
    SPECIFIC_TAGS,
    Positioning,
    classify_career,
    core_tags,
    entry_tags,
    fallback_positioning,
    jd_tags,
    positioning_for,
)
from internpilot.screening.relevance import classify_family, classify_industry


def jd(*lines: str) -> str:
    return "\n".join(lines)


ARCHETYPES = {
    "ai_product": ("Opal Labs", "AI Product Intern", jd(
        "Prototype AI-assisted features with the engineers, using large language models.",
        "Write requirements and user stories for new AI tools.",
        "Test the prototypes with users and improve workflows through automation.")),
    "financial_products": ("Lumen Exchange", "Product Intern", jd(
        "Lumen Exchange is a digital asset trading platform serving retail investors.",
        "Support the product team on new trading features and product adoption.",
        "Analyse customer data and the commercial performance of our investment products.",
        "Track revenue and user growth for each launch.")),
    "financial_products_lending": ("Harbour Pay", "Product Management Intern, Lending", jd(
        "Support the delivery of lending and liquidity products.",
        "Analyse customer needs and segmentation for new loan features.",
        "Prepare weekly reports in Excel.")),
    "product_delivery": ("Quanta Capital", "Product Analyst Intern", jd(
        "Gather business requirements and write user stories.",
        "Coordinate user acceptance testing (UAT) with stakeholders.",
        "Define KPIs and maintain dashboards in Power BI.",
        "Work in an agile, cross-functional team.",
        "Proficiency in Microsoft Excel and PowerPoint.")),
    "product_delivery_at_a_bank": ("Strait Pay", "Product Analyst Intern", jd(
        "Strait Pay is a digital bank for small businesses.",
        "Gather business requirements and write user stories.",
        "Coordinate user acceptance testing (UAT) with stakeholders.",
        "Define KPIs and maintain dashboards.")),
    "ai_product_innovation": ("Northgate Advisory", "Digital Innovation Intern", jd(
        "Find process improvement opportunities and streamline workflows.",
        "Use AI-powered tools for business analysis and workflow automation.",
        "Support digital transformation projects across the firm.")),
    "growth_marketing": ("Maison Belle", "Growth Marketing Intern", jd(
        "Plan campaigns across social media and content.",
        "Manage partnerships with affiliates and influencers.",
        "Run A/B tests and report conversion every week.")),
}


def position(name: str) -> Positioning:
    employer, title, desc = ARCHETYPES[name]
    industry, _ = classify_industry(employer, title, desc)
    return positioning_for(title, desc, employer=employer, family=classify_family(title, desc), industry=industry)


@pytest.mark.parametrize(("name", "career"), [
    ("ai_product", "ai_product"), ("financial_products", "financial_products"),
    ("financial_products_lending", "financial_products"), ("product_delivery", "product_delivery"),
    ("product_delivery_at_a_bank", "product_delivery"),     # the employer's industry does not outweigh the work asked
    ("ai_product_innovation", "ai_product"), ("growth_marketing", "growth_marketing"),
])
def test_each_archetype_gets_its_family(name: str, career: str) -> None:
    p = position(name)
    assert p.career == career, p.basis
    assert p.basis[0].startswith(f"career {career}") and any(line.startswith("points ") for line in p.basis)
    assert position(name) == p                                             # deterministic


def test_the_jd_tags_are_specific_to_the_posting() -> None:
    assert {"uat", "kpi_governance", "dashboards", "requirements", "office"} <= set(position("product_delivery").jd_tags)
    assert {"lending_liquidity", "customer_analysis", "office"} <= set(position("financial_products_lending").jd_tags)
    top = position("product_delivery").top_tags
    assert 0 < len(top) <= 4 and all(position("product_delivery").jd_tags[t] >= 1 for t in top)


def test_company_boilerplate_and_credit_wording_do_not_make_tags() -> None:
    blurb = "Harbour Pay is a leading payments company with millions of wallet users."
    assert "financial_products" not in jd_tags("Intern", blurb, "Harbour Pay")      # who the employer is is not the job
    assert "lending_liquidity" not in jd_tags("Intern", "This must be a credit-bearing internship.\nWrite reports.")
    assert jd_tags("Lending Intern", None) == {"lending_liquidity": 2.0}             # the title counts 2
    preferred = jd_tags("Intern", "Nice to have: experience with dashboards.")
    assert preferred.get("dashboards", 0) <= 1.0


def test_a_title_alone_still_gets_one_of_the_four() -> None:
    for title in ("Intern", "Summer Analyst", "Operations Intern"):
        career, basis = classify_career(title, jd_tags(title, None))
        assert career in CAREERS and basis


def test_entry_tags_read_the_text_and_the_stored_tags() -> None:
    assert entry_tags("Built weekly dashboards for the sales team", ()) >= {"dashboards"}
    assert entry_tags("Introduced a quarterly review", ("kpi", "governance")) == {"kpi_governance"}
    assert "office" in entry_tags("Microsoft Office; Microsoft Excel (Intermediate)", ())


def test_the_fallback_uses_the_role_family_and_the_planning_terms() -> None:
    p = fallback_positioning("Product Intern", "bd_partnerships", {"partnerships": 3, "outreach": 2, "governance": 6})
    assert p.career == "growth_marketing" and p.jd_tags["partnerships"] == 1.5      # scaled against the strongest term
    assert "governance" not in p.jd_tags                                             # coarse terms carry no specific tag
    assert fallback_positioning("Product Intern", "general").career == "product_delivery"


def test_positioning_round_trips_and_refuses_unknown_values() -> None:
    p = position("ai_product")
    assert Positioning.from_dict(p.as_dict()) == p
    with pytest.raises(ValueError, match="career family"):
        Positioning("wizardry", {})
    with pytest.raises(ValueError, match="JD-specific tags"):
        Positioning("ai_product", {"astrology": 1.0})


def test_every_family_has_core_tags_from_the_vocabulary() -> None:
    for c in CAREERS:
        assert core_tags(c) and core_tags(c) <= set(SPECIFIC_TAGS)
