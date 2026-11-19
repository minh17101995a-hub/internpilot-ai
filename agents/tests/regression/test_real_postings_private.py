"""Real-posting regression (P4.1). Runs only where the owner's private fixtures exist; skipped everywhere else.

The fixture file `private/internpilot2/validation/real_postings.json` (git-ignored) holds official posting text captured
read-only, its page hash and the expected screening outcome. The screening profile, evidence registry and history
manifest are read from the same private folder. Nothing private is in this file or in git.
Override the location with INTERNPILOT_PRIVATE_DIR (the folder that contains `internpilot2/`).
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from internpilot.cv.registry import load_registry
from internpilot.history import HistoryIndex, load_manifest
from internpilot.pipeline.policy import decide
from internpilot.screening.decision import Posting, screen
from internpilot.screening.profile import load_profile
from internpilot.text import classify_internship, location_signal

REPO = Path(__file__).resolve().parents[3]
PRIVATE = Path(os.environ.get("INTERNPILOT_PRIVATE_DIR", REPO / "private")) / "internpilot2"
DATA = PRIVATE / "validation" / "real_postings.json"
POSTINGS: list[dict[str, Any]] = json.loads(DATA.read_text(encoding="utf-8"))["postings"] if DATA.is_file() else []
NOW = datetime(2026, 11, 18, 7, 30, tzinfo=UTC)

pytestmark = [pytest.mark.private,
              pytest.mark.skipif(not DATA.is_file(), reason="private real-posting fixtures not present (owner machine only)")]


@pytest.fixture(scope="module")
def private_inputs():
    profile = load_profile(PRIVATE / "screening_profile.json")
    registry = load_registry(PRIVATE / "evidence_registry.json")
    index = HistoryIndex.from_manifest(load_manifest(PRIVATE / "history_manifest.json"))
    return profile, profile.evidence(registry), index


@pytest.mark.parametrize("p", POSTINGS, ids=[p["vid"] for p in POSTINGS])
def test_real_posting_screens_as_expected(p: dict[str, Any], private_inputs) -> None:
    profile, evidence, index = private_inputs
    text = p["description"]
    assert hashlib.sha256(re.sub(r"\s+", " ", text).strip().encode()).hexdigest() == p["sha256_page_norm"]   # capture intact
    posting = Posting(key=p["vid"], employer=p["employer"], title=p["title"], description=text, location=p["location"],
                      location_signal=location_signal(p["location"]), internship_type=classify_internship(p["title"]),
                      status="open", jd_verified=True, jd_snapshot_sha256=hashlib.sha256(text.encode()).hexdigest(), source_url=p["url"])
    s = screen(posting, profile, evidence, NOW)
    want = p["expect"]
    assert s.eligibility == want["eligibility"], (s.hard_conflicts, s.blocking)
    assert decide(s.to_candidate()).auto_tailor is want["auto_tailor_by_policy"]
    score = s.relevance.score
    if "min_score" in want:
        assert score is not None and score >= want["min_score"]
    if "max_score" in want:
        assert score is not None and score <= want["max_score"]
    for key, items in (("hard_contain", s.hard_conflicts), ("blocking_contain", s.blocking), ("conditions_contain", s.conditions)):
        for needle in want.get(key, []):
            assert any(needle in x for x in items), (key, needle, items)
    for needle in want.get("not_conditions_contain", []):
        assert not any(needle in x for x in s.conditions)
    if "history_blocks_new_cv" in want:
        m = index.match(employer=p["employer"], title=p["title"], url=p["url"])
        assert m is not None and m.blocks_new_cv is want["history_blocks_new_cv"]
    assert any(c.id == "R-AUTH" and c.outcome == "unknown" for c in s.checks)      # never answered by the system
