"""Positioning changes CV planning only: relevance scores stay exactly as they were (report 55, section 29).

Pinned before the change, on the synthetic regression cases (fictional employers, fictional candidate): each case's
score, role family, industry and a digest of its CV planning terms (`terms_for_cv`).
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from typing import Any

import pytest

from internpilot.screening.decision import Posting, screen
from internpilot.screening.relevance import WEIGHTS, terms_for_cv

NOW = datetime(2026, 11, 19, 1, 0, tzinfo=UTC)
PINNED = {   # case: (score, family, industry, first 16 hex of the SHA-256 of the terms as canonical JSON)
    "affiliate_bd_remote_first": (88.5, "bd_partnerships", "digital assets", "278ab906b3f536f0"),
    "business_management_python_essential": (85.8, "strategy_ops", "digital assets", "75a367d662ccf339"),
    "digital_marketing_end_after_availability": (82.5, "marketing_growth", "consumer brands", "eff2d278426657a6"),
    "existing_approved_cv_preserved": (82.7, "product", None, "44136fa355b3678a"),
    "fintech_ventures_bachelor_wording": (82.5, "consulting", "fintech and payments", "0d48879caf50cab7"),
    "missing_official_jd": (60.0, "product", None, "7302202f31a40a4a"),
    "previously_submitted_role": (93.8, "marketing_growth", "fintech and payments", "2e6a170c8290fcdb"),
    "product_data_analyst_mandarin_sql": (66.0, "analytics_ai", "digital assets", "8479a260e5f31883"),
    "product_intern_intake_unknown": (86.1, "product", "fintech and payments", "0b33062a2298f137"),
    "sales_intern_partially_supported": (70.6, "sales", "fintech and payments", "c797eb29109a2e53"),
}


def as_posting(case: dict[str, Any]) -> Posting:
    p = case["posting"]
    d = p["description"]
    return Posting(key=case["id"], employer=p["employer"], title=p["title"], description=d, location=p["location"],
                   location_signal=p["location_signal"], status="open", jd_verified=d is not None,
                   jd_snapshot_sha256=hashlib.sha256(d.encode()).hexdigest() if d else None, source_url=p["url"])


def test_the_weights_are_unchanged() -> None:
    assert WEIGHTS == {"evidence_match": 35, "career_alignment": 25, "industry_advantage": 15, "skill_readiness": 15,
                       "seniority_scope": 10}


@pytest.mark.parametrize("case_id", sorted(PINNED))
def test_relevance_and_planning_terms_are_unchanged(case_id: str, v2_cases, v2_profile, v2_evidence) -> None:
    s = screen(as_posting(v2_cases[case_id]), v2_profile, v2_evidence, NOW)
    terms = json.dumps(terms_for_cv(s.relevance), sort_keys=True, separators=(",", ":"))
    got = (s.relevance.score, s.relevance.family, s.relevance.industry, hashlib.sha256(terms.encode()).hexdigest()[:16])
    assert got == PINNED[case_id]
