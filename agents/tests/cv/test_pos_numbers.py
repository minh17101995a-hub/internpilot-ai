"""QA check A8 counts numbers from approved entries only (the P4.4 session's finding; report 55, section 29).

A pending draft's figures must never make a number acceptable: `numeric_tokens()` reads approved statements,
summaries and skills blocks, unless a build was explicitly allowed to use pending entries. Fictional registry only.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

from internpilot.cv.registry import EvidenceRegistry, load_registry


def _load(tmp_path: Path, data: dict[str, Any]) -> EvidenceRegistry:
    p = tmp_path / "r.json"
    p.write_text(json.dumps(data), encoding="utf-8")
    return load_registry(p)


def _with_pending_figures(raw: dict[str, Any]) -> dict[str, Any]:
    data = copy.deepcopy(raw)
    data["statements"].append({"id": "G9", "owner": "R1", "text": "Drafted a pricing memo that lifted signups by 37%",
                               "atoms": ["g9"], "tags": ["growth"], "sources": ["S2"], "status": "pending_review"})
    data["summaries"].append({"id": "S-PEND", "tags": ["product"], "sources": ["S2"], "status": "pending_review",
                              "text": "Product candidate with 8+ years in growth roles, drafted for the owner's review only."})
    data["skill_blocks"].append({"id": "K-PEND", "tags": ["product"], "sources": ["S2"], "status": "pending_review",
                                 "lines": [["Analytics", "Built 14 dashboards in two weeks."], ["Languages", "English."]]})
    return data


def test_pending_entries_add_no_acceptable_number(raw_registry: dict[str, Any], tmp_path: Path) -> None:
    reg = _load(tmp_path, _with_pending_figures(raw_registry))
    approved = reg.numeric_tokens()
    assert not {"37%", "8+", "14"} & approved
    assert {"120K+", "300+", "5+", "3.4/4.0", "2027"} <= approved        # approved content still counts


def test_an_owner_allowed_pending_build_may_use_them(raw_registry: dict[str, Any], tmp_path: Path) -> None:
    reg = _load(tmp_path, _with_pending_figures(raw_registry))
    assert {"37%", "8+", "14"} <= reg.numeric_tokens(include_pending=True)


def test_the_fixture_registry_numbers_are_unchanged_for_approved_content(registry: EvidenceRegistry) -> None:
    # the fixture's pending entries carry no figure of their own, so the approved set equals the old all-entries set
    assert registry.numeric_tokens() == registry.numeric_tokens(include_pending=True)
