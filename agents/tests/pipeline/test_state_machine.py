"""2.0 opportunity state machine: owner-only decisions, evidence on every step, no inferred submission."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from internpilot.pipeline.state import (
    APPLICATION_STATE,
    TRANSITIONS,
    State,
    TransitionError,
    record_event,
    transition,
)

NOW = datetime(2026, 11, 18, 1, 0, tzinfo=UTC)
S = State
CV = {"resume_version": 1, "cv_sha256": "a" * 64, "qa_report_sha256": "b" * 64}
HAPPY = [
    (S.DISCOVERED, S.JD_VERIFIED, "worker", {"source_url": "https://example.com/j/1", "snapshot_sha256": "c" * 64, "verified_at": NOW.isoformat()}),
    (S.JD_VERIFIED, S.EVALUATED, "worker", {"evaluation_sha256": "d" * 64}),
    (S.EVALUATED, S.SHORTLISTED, "worker", {"evaluation_sha256": "d" * 64}),
    (S.SHORTLISTED, S.CV_DRAFTED, "worker", {"resume_version": 1}),
    (S.CV_DRAFTED, S.QA_PASSED, "worker", CV),
    (S.QA_PASSED, S.READY_FOR_OWNER_REVIEW, "worker", CV),
    (S.READY_FOR_OWNER_REVIEW, S.OWNER_REVIEWED, "owner", CV),
    (S.OWNER_REVIEWED, S.SUBMITTED_USER_CONFIRMED, "owner", {"owner_statement": "I submitted this on the employer's portal", "confirmed_at": NOW.isoformat()}),
]


def code(fn) -> str:  # type: ignore[no-untyped-def]
    with pytest.raises(TransitionError) as e:
        fn()
    return e.value.code


def test_happy_path_emits_one_event_per_step() -> None:
    for cur, to, actor, payload in HAPPY:
        ev = transition("job-1", cur, to, actor, payload, NOW)  # type: ignore[arg-type]
        assert ev is not None and (ev.from_state, ev.to_state, ev.actor) == (cur.value, to.value, actor)
        assert len(ev.idempotency_key) == 64 and ev.as_dict()["payload"] == dict(sorted(payload.items()))


def test_every_state_is_reachable_and_table_is_closed() -> None:
    assert set(TRANSITIONS) == set(State) == set(APPLICATION_STATE)
    reachable = {t for targets in TRANSITIONS.values() for t in targets} | {S.DISCOVERED}
    assert reachable == set(State)


def test_skipping_a_step_is_refused() -> None:
    assert code(lambda: transition("j", S.DISCOVERED, S.SHORTLISTED, "worker", {"evaluation_sha256": "d" * 64}, NOW)) == "INVALID_TRANSITION"
    assert code(lambda: transition("j", S.SHORTLISTED, S.QA_PASSED, "worker", CV, NOW)) == "INVALID_TRANSITION"
    assert code(lambda: transition("j", S.CV_DRAFTED, S.READY_FOR_OWNER_REVIEW, "worker", CV, NOW)) == "INVALID_TRANSITION"


def test_submission_needs_the_owner_and_an_explicit_statement() -> None:
    ok = {"owner_statement": "Submitted on the employer portal today", "confirmed_at": NOW.isoformat()}
    assert code(lambda: transition("j", S.OWNER_REVIEWED, S.SUBMITTED_USER_CONFIRMED, "worker", ok, NOW)) == "OWNER_REQUIRED"
    assert code(lambda: transition("j", S.OWNER_REVIEWED, S.SUBMITTED_USER_CONFIRMED, "system", ok, NOW)) == "OWNER_REQUIRED"
    assert code(lambda: transition("j", S.OWNER_REVIEWED, S.SUBMITTED_USER_CONFIRMED, "owner", {"confirmed_at": NOW.isoformat()}, NOW)) == "EVIDENCE_REQUIRED"
    assert code(lambda: transition("j", S.OWNER_REVIEWED, S.SUBMITTED_USER_CONFIRMED, "owner", {**ok, "owner_statement": "yes"}, NOW)) == "SUBMISSION_NOT_CONFIRMED"
    assert code(lambda: transition("j", S.OWNER_REVIEWED, S.SUBMITTED_USER_CONFIRMED, "owner", {**ok, "trigger": "apply_link_opened"}, NOW)) == "SUBMISSION_NOT_CONFIRMED"
    assert code(lambda: transition("j", S.OWNER_REVIEWED, S.SUBMITTED_USER_CONFIRMED, "owner", {**ok, "inferred": True}, NOW)) == "SUBMISSION_NOT_CONFIRMED"
    # a CV existing or passing QA never leads straight to a submission
    for cur in (S.CV_DRAFTED, S.QA_PASSED, S.READY_FOR_OWNER_REVIEW, S.SHORTLISTED):
        assert code(lambda cur=cur: transition("j", cur, S.SUBMITTED_USER_CONFIRMED, "owner", ok, NOW)) == "INVALID_TRANSITION"


def test_opening_the_apply_link_is_an_event_not_a_transition() -> None:
    ev = record_event("j", "apply_link_opened", S.OWNER_REVIEWED, "owner", {"url": "https://example.com/apply"}, NOW)
    assert ev.from_state == ev.to_state == "OWNER_REVIEWED" and ev.event_type == "apply_link_opened"
    assert code(lambda: record_event("j", "submitted", S.OWNER_REVIEWED, "owner", {}, NOW)) == "UNKNOWN_EVENT"


def test_owner_decisions_are_owner_only() -> None:
    assert code(lambda: transition("j", S.READY_FOR_OWNER_REVIEW, S.OWNER_REVIEWED, "worker", CV, NOW)) == "OWNER_REQUIRED"
    assert code(lambda: transition("j", S.READY_FOR_OWNER_REVIEW, S.REJECTED_BY_OWNER, "worker", {"reason": "not a fit for me"}, NOW)) == "OWNER_REQUIRED"


def test_override_needs_owner_and_reason_and_never_lifts_a_hard_conflict() -> None:
    p = {"evaluation_sha256": "d" * 64}
    assert code(lambda: transition("j", S.ARCHIVED, S.SHORTLISTED, "worker", {**p, "reason": "looks relevant after all"}, NOW)) == "OWNER_REQUIRED"
    assert code(lambda: transition("j", S.ARCHIVED, S.SHORTLISTED, "owner", {**p, "reason": "ok"}, NOW)) == "REASON_REQUIRED"
    assert transition("j", S.ARCHIVED, S.SHORTLISTED, "owner", {**p, "reason": "team does product analytics work"}, NOW) is not None
    assert code(lambda: transition("j", S.NEEDS_CONFIRMATION, S.SHORTLISTED, "owner", {**p, "reason": "I want to apply anyway"}, NOW, hard_ineligible=True)) == "HARD_ELIGIBILITY_CONFLICT"
    assert code(lambda: transition("j", S.INELIGIBLE, S.SHORTLISTED, "owner", {**p, "reason": "I want to apply anyway"}, NOW)) == "INVALID_TRANSITION"


def test_system_steps_need_their_evidence() -> None:
    assert code(lambda: transition("j", S.DISCOVERED, S.JD_VERIFIED, "worker", {"source_url": "https://example.com/j/1"}, NOW)) == "EVIDENCE_REQUIRED"
    assert code(lambda: transition("j", S.CV_DRAFTED, S.QA_PASSED, "worker", {"resume_version": 1}, NOW)) == "EVIDENCE_REQUIRED"
    assert code(lambda: transition("j", S.EVALUATED, S.INELIGIBLE, "worker", {"evaluation_sha256": "d" * 64, "reason": "no"}, NOW)) == "REASON_REQUIRED"


def test_replay_with_the_same_key_is_a_no_op_and_final_state_is_final() -> None:
    cur, to, actor, payload = HAPPY[0]
    ev = transition("j", cur, to, actor, payload, NOW)  # type: ignore[arg-type]
    assert ev is not None
    assert transition("j", cur, to, actor, payload, NOW, seen_keys=frozenset({ev.idempotency_key})) is None  # type: ignore[arg-type]
    assert code(lambda: transition("j", S.SUBMITTED_USER_CONFIRMED, S.CLOSED, "worker", {"reason": "posting removed"}, NOW)) == "TERMINAL_STATE"
    assert code(lambda: transition("j", S.DISCOVERED, S.CLOSED, "worker", {"reason": "posting removed"}, datetime(2026, 11, 18))) == "NAIVE_TIME"


def test_mapping_to_application_states_keeps_approval_before_handoff() -> None:
    assert APPLICATION_STATE[S.READY_FOR_OWNER_REVIEW] == "awaiting_approval"
    assert APPLICATION_STATE[S.OWNER_REVIEWED] == "manual_handoff"
    assert APPLICATION_STATE[S.SUBMITTED_USER_CONFIRMED] == "submitted_user_confirmed"
    assert "applied" not in APPLICATION_STATE.values()  # `applied` stays reserved for a verified receipt
