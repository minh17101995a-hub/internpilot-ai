"""The web app's copy of the transition table is generated from the state machine; this test keeps them identical."""

from __future__ import annotations

import json
from pathlib import Path

from internpilot.pipeline.state import (
    MIN_REASON,
    NON_TRANSITION_EVENTS,
    OVERRIDES,
    OWNER_ONLY_TARGETS,
    REQUIRED_PAYLOAD,
    TRANSITIONS,
    State,
)

WEB_COPY = Path(__file__).resolve().parents[3] / "apps" / "web" / "src" / "lib" / "pipeline" / "transitions.json"


def test_web_transition_table_matches_the_state_machine() -> None:
    data = json.loads(WEB_COPY.read_text(encoding="utf-8"))
    assert data["states"] == [s.value for s in State]
    got = {(t["from"], t["to"]): (t["owner_only"], t["is_override"]) for t in data["transitions"]}
    want = {(a.value, b.value): (b in OWNER_ONLY_TARGETS, (a, b) in OVERRIDES) for a, targets in TRANSITIONS.items() for b in targets}
    assert got == want and len(data["transitions"]) == len(want)
    assert data["required_payload"] == {t.value: list(k) for t, k in REQUIRED_PAYLOAD.items()}
    assert data["non_transition_events"] == sorted(NON_TRANSITION_EVENTS) and data["min_reason_length"] == MIN_REASON
