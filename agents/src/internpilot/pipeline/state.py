"""Opportunity state machine for InternPilot 2.0.

Main path: DISCOVERED -> JD_VERIFIED -> EVALUATED -> SHORTLISTED -> CV_DRAFTED -> QA_PASSED -> READY_FOR_OWNER_REVIEW
-> OWNER_REVIEWED -> SUBMITTED_USER_CONFIRMED. Side branches: INELIGIBLE, NEEDS_CONFIRMATION, SOURCE_LIMITED, ARCHIVED,
QA_FAILED, REJECTED_BY_OWNER, CLOSED, DUPLICATE.

Rules enforced in code (CLAUDE.md #8), not in prompts:
- only the owner can review, reject, override or confirm a submission;
- SUBMITTED_USER_CONFIRMED needs an explicit owner statement; opening an apply link is an event, never a transition;
- a system transition must carry the evidence that justifies it (a JD snapshot hash, a QA-passed CV hash, ...);
- an override needs a written reason and never lifts a hard eligibility failure;
- every accepted transition yields one append-only audit event; replaying the same idempotency key is a no-op.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any, Literal

Actor = Literal["owner", "worker", "system"]


class State(StrEnum):
    DISCOVERED = "DISCOVERED"
    JD_VERIFIED = "JD_VERIFIED"
    EVALUATED = "EVALUATED"
    SHORTLISTED = "SHORTLISTED"
    CV_DRAFTED = "CV_DRAFTED"
    QA_PASSED = "QA_PASSED"
    READY_FOR_OWNER_REVIEW = "READY_FOR_OWNER_REVIEW"
    OWNER_REVIEWED = "OWNER_REVIEWED"
    SUBMITTED_USER_CONFIRMED = "SUBMITTED_USER_CONFIRMED"
    INELIGIBLE = "INELIGIBLE"
    NEEDS_CONFIRMATION = "NEEDS_CONFIRMATION"
    SOURCE_LIMITED = "SOURCE_LIMITED"
    ARCHIVED = "ARCHIVED"
    QA_FAILED = "QA_FAILED"
    REJECTED_BY_OWNER = "REJECTED_BY_OWNER"
    CLOSED = "CLOSED"
    DUPLICATE = "DUPLICATE"


S = State
TERMINAL = frozenset({S.SUBMITTED_USER_CONFIRMED})

# from -> allowed targets
TRANSITIONS: dict[State, frozenset[State]] = {
    S.DISCOVERED: frozenset({S.JD_VERIFIED, S.SOURCE_LIMITED, S.CLOSED, S.DUPLICATE}),
    S.SOURCE_LIMITED: frozenset({S.JD_VERIFIED, S.CLOSED, S.REJECTED_BY_OWNER, S.DUPLICATE}),
    S.JD_VERIFIED: frozenset({S.EVALUATED, S.CLOSED, S.DUPLICATE, S.SOURCE_LIMITED}),
    S.EVALUATED: frozenset({S.SHORTLISTED, S.INELIGIBLE, S.NEEDS_CONFIRMATION, S.ARCHIVED, S.DUPLICATE, S.CLOSED}),
    S.INELIGIBLE: frozenset({S.EVALUATED, S.CLOSED}),
    S.NEEDS_CONFIRMATION: frozenset({S.EVALUATED, S.SHORTLISTED, S.REJECTED_BY_OWNER, S.CLOSED}),
    S.ARCHIVED: frozenset({S.EVALUATED, S.SHORTLISTED, S.CLOSED}),
    S.SHORTLISTED: frozenset({S.CV_DRAFTED, S.NEEDS_CONFIRMATION, S.REJECTED_BY_OWNER, S.CLOSED, S.EVALUATED}),
    S.CV_DRAFTED: frozenset({S.QA_PASSED, S.QA_FAILED, S.CLOSED}),
    S.QA_FAILED: frozenset({S.CV_DRAFTED, S.REJECTED_BY_OWNER, S.CLOSED}),
    S.QA_PASSED: frozenset({S.READY_FOR_OWNER_REVIEW, S.CLOSED}),
    S.READY_FOR_OWNER_REVIEW: frozenset({S.OWNER_REVIEWED, S.REJECTED_BY_OWNER, S.CV_DRAFTED, S.CLOSED}),
    S.OWNER_REVIEWED: frozenset({S.SUBMITTED_USER_CONFIRMED, S.REJECTED_BY_OWNER, S.CV_DRAFTED, S.CLOSED}),
    S.SUBMITTED_USER_CONFIRMED: frozenset(),
    S.REJECTED_BY_OWNER: frozenset({S.EVALUATED}),
    S.CLOSED: frozenset({S.DISCOVERED}),
    S.DUPLICATE: frozenset({S.EVALUATED}),
}

OWNER_ONLY_TARGETS = frozenset({S.OWNER_REVIEWED, S.REJECTED_BY_OWNER, S.SUBMITTED_USER_CONFIRMED})
# (from, to) pairs that are owner overrides of an automatic outcome: owner + written reason
OVERRIDES = frozenset({
    (S.NEEDS_CONFIRMATION, S.SHORTLISTED), (S.ARCHIVED, S.SHORTLISTED), (S.DUPLICATE, S.EVALUATED),
    (S.REJECTED_BY_OWNER, S.EVALUATED), (S.READY_FOR_OWNER_REVIEW, S.CV_DRAFTED), (S.OWNER_REVIEWED, S.CV_DRAFTED),
})
# evidence a transition must carry, by target state (system and owner alike)
REQUIRED_PAYLOAD: dict[State, tuple[str, ...]] = {
    S.JD_VERIFIED: ("source_url", "snapshot_sha256", "verified_at"),
    S.EVALUATED: ("evaluation_sha256",),
    S.SHORTLISTED: ("evaluation_sha256",),
    S.INELIGIBLE: ("evaluation_sha256", "reason"),
    S.NEEDS_CONFIRMATION: ("reason",),
    S.SOURCE_LIMITED: ("reason",),
    S.ARCHIVED: ("evaluation_sha256",),
    S.CV_DRAFTED: ("resume_version",),
    S.QA_PASSED: ("resume_version", "cv_sha256", "qa_report_sha256"),
    S.QA_FAILED: ("resume_version", "reason"),
    S.READY_FOR_OWNER_REVIEW: ("resume_version", "cv_sha256"),
    S.OWNER_REVIEWED: ("resume_version", "cv_sha256"),
    S.REJECTED_BY_OWNER: ("reason",),
    S.SUBMITTED_USER_CONFIRMED: ("owner_statement", "confirmed_at"),
    S.CLOSED: ("reason",),
    S.DUPLICATE: ("duplicate_of",),
}
MIN_REASON = 10
# Things that happen to an opportunity without changing its state. Opening the employer's page is one of them.
NON_TRANSITION_EVENTS = frozenset({"apply_link_opened", "cv_downloaded", "cv_previewed", "notification_sent", "jd_rechecked"})


class TransitionError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(f"{code}: {message}")
        self.code = code


@dataclass(frozen=True)
class AuditEvent:
    """Append-only record of one accepted transition (or one non-transition event)."""

    opportunity_key: str
    event_type: str
    from_state: str | None
    to_state: str | None
    actor: Actor
    occurred_at: str
    idempotency_key: str
    payload: dict[str, Any]

    def as_dict(self) -> dict[str, Any]:
        return {"opportunity_key": self.opportunity_key, "event_type": self.event_type, "from_state": self.from_state,
                "to_state": self.to_state, "actor": self.actor, "occurred_at": self.occurred_at,
                "idempotency_key": self.idempotency_key, "payload": dict(sorted(self.payload.items()))}


def _digest(*parts: object) -> str:
    return hashlib.sha256(json.dumps(parts, sort_keys=True, default=str, ensure_ascii=False).encode()).hexdigest()


def _has_text(v: object, n: int = MIN_REASON) -> bool:
    return isinstance(v, str) and len(v.strip()) >= n


def transition(opportunity_key: str, current: State, target: State, actor: Actor, payload: Mapping[str, Any],
               now: datetime, hard_ineligible: bool = False, seen_keys: frozenset[str] = frozenset()) -> AuditEvent | None:
    """Validate one transition and return its audit event, or ``None`` when the same event was already applied.

    ``hard_ineligible`` is True when the latest evaluation carries a mandatory conflict (a language, period or other
    hard gate failed). No override can shortlist such an opportunity: the record has to change and be re-evaluated.
    """
    if now.tzinfo is None:
        raise TransitionError("NAIVE_TIME", "pass a timezone-aware time")
    key = _digest(opportunity_key, current.value, target.value, actor, dict(sorted(payload.items())))
    if key in seen_keys:
        return None
    if current in TERMINAL:
        raise TransitionError("TERMINAL_STATE", f"{current.value} is final")
    if target not in TRANSITIONS[current]:
        raise TransitionError("INVALID_TRANSITION", f"{current.value} -> {target.value}")
    if target in OWNER_ONLY_TARGETS and actor != "owner":
        raise TransitionError("OWNER_REQUIRED", f"only the owner can move an opportunity to {target.value}")
    if (current, target) in OVERRIDES:
        if actor != "owner":
            raise TransitionError("OWNER_REQUIRED", "an override is an owner decision")
        if not _has_text(payload.get("reason")):
            raise TransitionError("REASON_REQUIRED", f"an override needs a written reason of {MIN_REASON}+ characters")
    if target == S.SHORTLISTED and hard_ineligible:
        raise TransitionError("HARD_ELIGIBILITY_CONFLICT", "a mandatory eligibility conflict cannot be overridden; "
                              "change the record and re-evaluate")
    missing = [k for k in REQUIRED_PAYLOAD.get(target, ()) if payload.get(k) in (None, "", [], {})]
    if missing:
        raise TransitionError("EVIDENCE_REQUIRED", f"{target.value} needs: {', '.join(missing)}")
    if "reason" in REQUIRED_PAYLOAD.get(target, ()) and not _has_text(payload.get("reason")):
        raise TransitionError("REASON_REQUIRED", f"{target.value} needs a written reason of {MIN_REASON}+ characters")
    if target == S.SUBMITTED_USER_CONFIRMED:
        if payload.get("trigger") in NON_TRANSITION_EVENTS or payload.get("inferred") is True:
            raise TransitionError("SUBMISSION_NOT_CONFIRMED", "a submission is recorded only on the owner's explicit statement")
        if not _has_text(payload.get("owner_statement")):
            raise TransitionError("SUBMISSION_NOT_CONFIRMED", f"the owner's statement needs {MIN_REASON}+ characters")
    return AuditEvent(opportunity_key, "state_changed", current.value, target.value, actor, now.isoformat(), key,
                      dict(payload))


def record_event(opportunity_key: str, event_type: str, state: State, actor: Actor, payload: Mapping[str, Any],
                 now: datetime) -> AuditEvent:
    """A non-transition event (apply link opened, CV downloaded, ...). It can never change the state."""
    if event_type not in NON_TRANSITION_EVENTS:
        raise TransitionError("UNKNOWN_EVENT", event_type)
    key = _digest(opportunity_key, event_type, now.isoformat(), dict(sorted(payload.items())))
    return AuditEvent(opportunity_key, event_type, state.value, state.value, actor, now.isoformat(), key, dict(payload))


# How the 2.0 states sit on the existing tables (docs/v2/03_DATA_MODEL_AND_MIGRATION_PLAN.md). `applications.state`
# values are those of migration 001; `submitted_user_confirmed` is added by proposal 007.
APPLICATION_STATE: dict[State, str | None] = {
    S.DISCOVERED: None, S.JD_VERIFIED: None, S.EVALUATED: None, S.INELIGIBLE: None, S.NEEDS_CONFIRMATION: None,
    S.SOURCE_LIMITED: None, S.ARCHIVED: None, S.DUPLICATE: None, S.CLOSED: None,
    S.SHORTLISTED: "qualified", S.CV_DRAFTED: "qualified", S.QA_FAILED: "qualified", S.QA_PASSED: "cv_ready",
    S.READY_FOR_OWNER_REVIEW: "awaiting_approval", S.OWNER_REVIEWED: "manual_handoff",
    S.SUBMITTED_USER_CONFIRMED: "submitted_user_confirmed", S.REJECTED_BY_OWNER: "rejected",
}
