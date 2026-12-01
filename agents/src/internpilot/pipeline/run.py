"""The daily run: discovered postings in, reviewed-by-rule decisions, QA-checked CV packages (at most the policy's
per-run cap, ten by default) and owner notifications out. Nothing here applies to a job, opens an employer form or sends a real email.

    discover -> identity and snapshot -> duplicate check -> JD verification -> screening -> policy -> CV and QA
    -> notifications -> run report

The run is idempotent. Re-running it with the same postings, profile and registry changes nothing: no new events, no
new CV version and no second notification. State lives in a `Store` the caller persists (a private JSON file in dry
runs; the database tables of docs/v2/03_DATA_MODEL_AND_MIGRATION_PLAN.md once migration 007 is applied).
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

from internpilot.cv.package import cv_content_sha256, tailor_cv
from internpilot.cv.positioning import Positioning, positioning_for
from internpilot.cv.registry import EvidenceRegistry
from internpilot.cv.render import RenderError, tools_ready
from internpilot.cv.tailor import JobTarget
from internpilot.cv.versions import PreviousCv, cv_action
from internpilot.history.manifest import HistoryIndex, HistoryMatch
from internpilot.notify.messages import (
    CvReadyInput,
    DigestInput,
    NotifyBlocked,
    OpportunityItem,
    cv_ready_message,
    digest_message,
)
from internpilot.notify.outbox import InMemoryOutbox, Sender, deliver
from internpilot.pipeline.cap import CapUnavailable, DailyCap
from internpilot.pipeline.identity import Snapshot, detect_change, job_identity
from internpilot.pipeline.policy import (
    DEFAULT_POLICY,
    Candidate,
    Policy,
    decide,
    may_retry,
    plan_run,
)
from internpilot.pipeline.resolutions import Resolution, ResolutionSet
from internpilot.pipeline.state import AuditEvent, State, TransitionError, record_event, transition
from internpilot.screening.decision import Posting, Screening, screen
from internpilot.screening.profile import ScreeningProfile
from internpilot.screening.relevance import FAMILIES as SCREEN_FAMILIES
from internpilot.screening.relevance import terms_for_cv

RUN_VERSION = "pipeline-2.0.0"
Mode = Literal["dry_run"]          # the only mode in this build; a live mode is a later, owner-reviewed decision
_AFTER_CV = frozenset({State.CV_DRAFTED, State.QA_PASSED, State.QA_FAILED, State.READY_FOR_OWNER_REVIEW, State.OWNER_REVIEWED,
                       State.SUBMITTED_USER_CONFIRMED})


@dataclass(frozen=True)
class DiscoveredPosting:
    """One posting as a read-only source returned it. `description` is None when the official text was not read."""

    employer: str
    title: str
    url: str
    location: str | None = None
    location_signal: str = "unknown"
    requisition_id: str | None = None
    description: str | None = None
    listed: bool = True
    internship_type: str = "unknown"
    source: str = "fixture"


@dataclass
class Opportunity:
    key: str
    employer: str
    title: str
    url: str
    state: str
    first_seen: str
    last_seen: str
    snapshots: list[dict[str, Any]] = field(default_factory=list)
    inputs_sha256: str | None = None          # posting content + profile + registry the last evaluation used
    evaluation_sha256: str | None = None
    score: float | None = None
    eligibility: str | None = None
    hard_conflict: bool = False
    conditions: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)
    fit: str = ""
    history_ref: str | None = None
    jd_read_attempts: int = 0
    document_attempts: int = 0
    resume_versions: list[dict[str, Any]] = field(default_factory=list)
    jd_changed_since_cv: bool = False
    # set when the policy wants a CV but the run could not make it yet (per-run cap, document tools missing, a failed
    # build with attempts left); a later run prepares it while the posting is still listed
    auto_tailor_pending: bool = False
    cv_family: str | None = None              # what the CV planner needs, recorded at evaluation time
    cv_terms: dict[str, float] = field(default_factory=dict)
    jd_sha256: str | None = None
    blocking_checks: list[str] = field(default_factory=list)   # check ids that held the role at its last evaluation
    owner_decisions: list[str] = field(default_factory=list)   # owner resolution ids this run has handled for the role
    # the career family and JD-specific tags decided from the verified JD (report 55, section 29); None in older states
    cv_positioning: dict[str, Any] | None = None


class Store:
    """Opportunities, the append-only event log and the notification outbox. Private: it names employers and roles."""

    def __init__(self) -> None:
        self.opportunities: dict[str, Opportunity] = {}
        self.events: list[dict[str, Any]] = []
        self.outbox = InMemoryOutbox()
        self.cv_made_on: dict[str, int] = {}      # local date -> CV packages created: the cap holds across same-day reruns

    @property
    def seen_keys(self) -> frozenset[str]:
        return frozenset(e["idempotency_key"] for e in self.events)

    def append(self, event: AuditEvent | None) -> bool:
        if event is None or event.idempotency_key in self.seen_keys:
            return False
        self.events.append(event.as_dict())
        return True

    def to_dict(self) -> dict[str, Any]:
        return {"store_version": "1.0", "opportunities": {k: asdict(v) for k, v in sorted(self.opportunities.items())},
                "events": self.events, "outbox": self.outbox.to_dict(), "cv_made_on": dict(sorted(self.cv_made_on.items()))}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Store:
        s = cls()
        s.opportunities = {k: Opportunity(**v) for k, v in data.get("opportunities", {}).items()}
        s.events = list(data.get("events", []))
        s.outbox = InMemoryOutbox.from_dict(data.get("outbox", {}))
        s.cv_made_on = {str(k): int(v) for k, v in data.get("cv_made_on", {}).items()}
        return s

    @classmethod
    def load(cls, path: Path) -> Store:
        return cls.from_dict(json.loads(path.read_text(encoding="utf-8"))) if path.is_file() else cls()

    def save(self, path: Path) -> None:
        """Atomic write, so an interrupted run never leaves a half-written state file."""
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".state_", suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(self.to_dict(), f, indent=1, sort_keys=True, ensure_ascii=False)
        os.replace(tmp, path)


@dataclass
class RunReport:
    run_key: str
    mode: str
    started_at: str
    seen: int = 0
    new: int = 0
    changed: int = 0
    unchanged: int = 0
    closed: int = 0
    evaluated: int = 0
    by_state: dict[str, int] = field(default_factory=dict)
    auto_tailor_planned: int = 0
    cv_bands: dict[str, int] = field(default_factory=dict)       # planned CVs by priority band (high, medium, exploratory)
    packages: list[dict[str, Any]] = field(default_factory=list)
    notifications: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    resolutions_applied: list[str] = field(default_factory=list)      # owner resolutions that settled checks this run
    owner_decisions: list[dict[str, Any]] = field(default_factory=list)   # reject / redraft decisions and their outcome
    # reuse / revise / new (report 55): counts, and per posting the action and its reasons (private: it names job keys)
    cv_actions: dict[str, int] = field(default_factory=dict)
    cv_action_details: list[dict[str, Any]] = field(default_factory=list)
    events_added: int = 0
    safeguards: dict[str, Any] = field(default_factory=lambda: {
        "applications_submitted": 0, "employer_forms_opened": 0, "employer_messages_sent": 0, "real_emails_sent": 0})

    def as_dict(self) -> dict[str, Any]:
        return {"run_version": RUN_VERSION, **asdict(self)}


def _stub(*parts: str) -> str:
    text = "_".join(re.sub(r"[^A-Za-z0-9]+", "_", p).strip("_") for p in parts if p)
    return re.sub(r"_+", "_", text)[:90].strip("_")


def _title_part(employer: str, title: str) -> str:
    """The title for file names, without the employer repeated at its start ("Acme Graduate Program" -> "Graduate Program")."""
    m = re.match(re.escape(employer.strip()) + r"[\s:\-–|]+(?=\w)", title.strip(), re.IGNORECASE)
    return title.strip()[m.end():] if m else title


_HISTORY_WORDS = {"CV_PREPARED_NOT_SUBMITTED": "CV prepared, not submitted", "SUBMITTED_USER_CONFIRMED": "submitted, as you reported",
                  "RESEARCHED": "researched, no CV", "EXCLUDED": "excluded earlier", "NOT_PURSUED": "not pursued"}


def _earlier(match: HistoryMatch | None) -> str:
    """One line about the owner's earlier record for a role, for the digest. Empty when there is none."""
    if match is None:
        return ""
    words = _HISTORY_WORDS.get(match.status, match.status.replace("_", " ").lower())
    tail = "; use or update that CV, no new one is made automatically" if match.blocks_new_cv else ""
    return f"{match.record_id} ({words}{', possible match' if match.level != 'exact' else ''}){tail}"


def _sha(*parts: str) -> str:
    return hashlib.sha256("\x1f".join(parts).encode()).hexdigest()


def _tool_terms(needs: tuple[Any, ...]) -> dict[str, float]:
    """Tools the posting asks for (mandatory or expected) that are on the verified record, as tags for the CV planner.
    They let it prefer an approved skills block that shows such a tool (report 55, finding 2); no content is created."""
    return dict(sorted({f"tool:{n.skill}": 1.0 for n in needs if n.met and n.strength in ("mandatory", "expected")}.items()))


def _count(report: RunReport, action: str) -> None:
    report.cv_actions[action] = report.cv_actions.get(action, 0) + 1


def _previous(opp: Opportunity, cv_dir: Path) -> tuple[PreviousCv, ...]:
    """The posting's earlier versions, with each version's private record when it is in this run's folder (read only)."""
    folder = cv_dir / _stub(opp.employer, _title_part(opp.employer, opp.title))
    out = []
    for v in opp.resume_versions:
        record = None
        path = folder / str(v.get("record") or "")
        if v.get("record") and path.is_file():
            record = json.loads(path.read_text(encoding="utf-8"))
        out.append(PreviousCv(int(v["version"]), str(v.get("qa_status")), v.get("content_sha256"), record))
    return tuple(out)


def _positioning(opp: Opportunity) -> Positioning | None:
    """The recorded positioning, or None (an older state): the planner then falls back to the role family."""
    try:
        return Positioning.from_dict(opp.cv_positioning) if opp.cv_positioning else None
    except (KeyError, TypeError, ValueError):
        return None


def _positioning_of(posting: Posting, s: Screening) -> Positioning:
    return positioning_for(posting.title, posting.description, employer=posting.employer, family=s.relevance.family,
                           industry=s.relevance.industry)


def _target(opp: Opportunity) -> JobTarget:
    return JobTarget(job_key=opp.key, employer=opp.employer, title=opp.title, family=opp.cv_family or "general",
                     terms=dict(opp.cv_terms), jd_snapshot_sha256=opp.jd_sha256 or "", positioning=_positioning(opp))


def _apply_reject(run: _Run, opp: Opportunity, entries: tuple[Resolution, ...]) -> bool:
    """The owner's rejection of this posting (exact JD snapshot), applied once. True when the posting is now rejected."""
    for e in entries:
        if e.id in opp.owner_decisions:
            continue
        opp.owner_decisions.append(e.id)
        if run.owner_move(opp, State.REJECTED_BY_OWNER, {"reason": e.reason, "owner_decision": e.id}):
            run.report.owner_decisions.append({"id": e.id, "kind": "reject", "outcome": "applied"})
            return True
        run.report.owner_decisions.append({"id": e.id, "kind": "reject", "outcome": f"not applicable in state {opp.state}"})
    return False


def _write_package_record(pkg: Any, opp: Opportunity, now: datetime) -> str | None:
    """Private review record next to the CV: QA checks, the statements used with their evidence ids, and the template,
    registry and JD snapshot hashes. Never overwritten. Returns the file name, or None for a package without files."""
    as_dict = getattr(pkg, "as_dict", None)
    if as_dict is None:
        return None
    path = Path(pkg.pdf_path).with_suffix(".record.json")
    if path.exists():
        return path.name
    body = {**as_dict(), "opportunity_key": opp.key, "employer": opp.employer, "title": opp.title, "posting_url": opp.url,
            "recorded_at": now.isoformat()}
    path.write_text(json.dumps(body, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    return path.name


REVIEW_STATES = ("READY_FOR_OWNER_REVIEW", "OWNER_REVIEWED", "QA_PASSED", "QA_FAILED", "SHORTLISTED", "NEEDS_CONFIRMATION",
                 "SOURCE_LIMITED")


def render_review_queue(store: Store, local_date: str) -> str:
    """The owner's review queue as a private Markdown file, for dry runs before the web pages have their tables.
    It lists roles waiting for the owner; nothing in it has been sent to an employer."""
    groups: dict[str, list[Opportunity]] = {}
    for o in store.opportunities.values():
        groups.setdefault(o.state, []).append(o)
    titles = {"READY_FOR_OWNER_REVIEW": "CV ready for your review", "OWNER_REVIEWED": "Reviewed by you", "QA_PASSED": "CV passed QA",
              "QA_FAILED": "CV failed QA (not announced)", "SHORTLISTED": "Shortlist (no new CV in this run)",
              "NEEDS_CONFIRMATION": "Needs your decision", "SOURCE_LIMITED": "Posting not readable"}
    lines = [f"# Review queue, {local_date} (dry run)", "",
             "Private. Nothing here has been sent to an employer. You apply yourself on the employer's site, and only you",
             "can record a submission.", "",
             "Counts: " + ", ".join(f"{k} {len(v)}" for k, v in sorted(groups.items())), ""]
    for state in REVIEW_STATES:
        items = sorted(groups.get(state, []), key=lambda o: (-(o.score or 0.0), o.key))
        if not items:
            continue
        lines += [f"## {titles[state]} ({len(items)})", ""]
        for o in items:
            lines.append(f"### {o.employer}: {o.title}")
            lines.append(f"- Score: {o.score if o.score is not None else 'not scored'} (ranks work to review; not a chance of an offer)")
            if o.fit:
                lines.append(f"- Fit: {o.fit}")
            lines.append(f"- Official posting: {o.url}")
            lines.append(f"- Job key: `{o.key}`" + (f"; earlier record: {o.history_ref}" if o.history_ref else ""))
            for v in o.resume_versions:
                lines.append(f"- CV v{v['version']}: `{v['pdf']}`, `{v['docx']}`; QA {v['qa_status']}; PDF fingerprint {v['cv_sha256'][:12]}"
                             + (f"; review record `{v['record']}`" if v.get("record") else ""))
            if o.jd_changed_since_cv:
                lines.append("- The posting changed after the CV was made; read it again before applying.")
            if o.auto_tailor_pending and not o.resume_versions:
                lines.append("- A CV is owed and will be prepared on a later day while the posting is listed.")
            lines += [f"- Open point: {c}" for c in o.conditions] + [f"- Why here: {r}" for r in o.reasons] + [""]
    return "\n".join(lines).rstrip() + "\n"


class _Run:
    def __init__(self, store: Store, now: datetime, report: RunReport):
        self.store, self.now, self.report = store, now, report

    def created(self, opp: Opportunity) -> None:
        key = _sha("discovered", opp.key)
        ev = AuditEvent(opp.key, "discovered", None, State.DISCOVERED.value, "system", self.now.isoformat(), key,
                        {"source_url": opp.url})
        self.report.events_added += self.store.append(ev)

    def move(self, opp: Opportunity, target: State, payload: dict[str, Any]) -> bool:
        """Apply one system transition. An invalid one is reported and leaves the opportunity where it was."""
        try:
            ev = transition(opp.key, State(opp.state), target, "system", payload, self.now,
                            hard_ineligible=opp.hard_conflict, seen_keys=self.store.seen_keys)
        except TransitionError as e:
            self.report.warnings.append(f"{opp.key}: transition to {target.value} refused ({e.code})")
            return False
        self.report.events_added += self.store.append(ev)
        opp.state = target.value
        return True

    def owner_move(self, opp: Opportunity, target: State, payload: dict[str, Any]) -> bool:
        """Apply one state change the owner decided (from the owner-resolutions file), with the owner as the actor."""
        try:
            ev = transition(opp.key, State(opp.state), target, "owner", payload, self.now,
                            hard_ineligible=opp.hard_conflict, seen_keys=self.store.seen_keys)
        except TransitionError as e:
            self.report.warnings.append(f"{opp.key}: owner decision to {target.value} refused ({e.code})")
            return False
        self.report.events_added += self.store.append(ev)
        opp.state = target.value
        return True

    def note(self, opp: Opportunity, event_type: str, payload: dict[str, Any]) -> None:
        self.report.events_added += self.store.append(record_event(opp.key, event_type, State(opp.state), "system", payload, self.now))


def run_daily(postings: list[DiscoveredPosting], *, profile: ScreeningProfile, registry: EvidenceRegistry, store: Store,
              now: datetime, local_date: str, cv_dir: Path, sender: Sender, owner_ref: str, app_base_url: str,
              history: HistoryIndex | None = None, policy: Policy = DEFAULT_POLICY, mode: Mode = "dry_run",
              tailor: bool = True, resolutions: ResolutionSet | None = None, cap: DailyCap | None = None) -> RunReport:
    """One run. `now` and `local_date` are passed in, never read from the clock, so a run can be reproduced.
    `resolutions` are the owner's recorded decisions (report 55, finding 5); each applies only to its posting's exact
    JD snapshot. `cap` is database mode for the daily CV cap (proposal 010): the run plans against the larger of the
    state file's and the database's count for the day, reserves a slot before each CV, and makes no CV at all when the
    database cannot be reached (fail closed). Without it the state file's count is the cap, as before."""
    if now.tzinfo is None:
        raise ValueError("pass a timezone-aware time")
    if mode != "dry_run":
        raise ValueError("only dry_run is available in this build")
    report = RunReport(run_key=f"daily:{owner_ref}:{local_date}", mode=mode, started_at=now.isoformat())
    run = _Run(store, now, report)
    evidence = profile.evidence(registry)
    profile_sha, registry_sha = profile.sha256(), registry.sha256()
    screened: dict[str, Screening] = {}
    matches: dict[str, HistoryMatch] = {}
    fresh: set[str] = set()

    in_this_run: set[str] = set()
    with_cv: dict[str, tuple[Resolution | None, Posting]] = {}     # CVs waiting for review, in this run's input
    for p in postings:
        report.seen += 1
        try:
            ident = job_identity(p.employer, p.requisition_id, p.location, p.url)
        except ValueError:
            report.warnings.append("a posting without a usable https address or employer was skipped")
            continue
        key = ident.canonical_key
        if key in in_this_run:
            report.warnings.append(f"{key}: listed twice in this run's input; the second entry was skipped")
            continue
        in_this_run.add(key)
        desc = p.description if (p.description or "").strip() else None
        desc_sha = hashlib.sha256(desc.encode()).hexdigest() if desc else None
        snap = Snapshot(key, now.isoformat(), ident.url, p.listed, p.title, p.location or "", desc_sha)
        opp = store.opportunities.get(key)
        prev = Snapshot(**opp.snapshots[-1]) if opp and opp.snapshots else None
        change = detect_change(prev, snap)
        if opp is None:
            if not p.listed:
                continue
            opp = Opportunity(key, p.employer, p.title, ident.url, State.DISCOVERED.value, now.isoformat(), now.isoformat())
            store.opportunities[key] = opp
            run.created(opp)
            report.new += 1
        opp.last_seen = now.isoformat()
        if change.kind != "unchanged" or not opp.snapshots:
            opp.snapshots.append(asdict(snap))
        if change.kind == "closed":
            report.closed += 1
            if State(opp.state) != State.SUBMITTED_USER_CONFIRMED and State(opp.state) != State.CLOSED:
                run.move(opp, State.CLOSED, {"reason": "the posting is no longer listed by its source"})
            continue
        if change.kind == "reopened" and State(opp.state) == State.CLOSED:
            run.move(opp, State.DISCOVERED, {"reason": "the posting is listed again"})
        if change.kind == "changed":
            report.changed += 1
        elif change.kind == "unchanged":
            report.unchanged += 1

        state = State(opp.state)
        match = history.match(employer=p.employer, title=p.title, requisition_id=p.requisition_id, url=p.url,
                              location=p.location) if history else None
        if match:
            matches[key], opp.history_ref = match, match.record_id
        if state == State.DISCOVERED and match and match.blocks_recommendation:
            run.move(opp, State.DUPLICATE, {"duplicate_of": match.record_id, "match_level": match.level,
                                            "basis": "already on record as submitted by the owner"})
            continue
        if state in (State.DUPLICATE, State.REJECTED_BY_OWNER, State.SUBMITTED_USER_CONFIRMED):
            continue  # owner decisions and submissions are never reopened by the system
        if resolutions is not None and _apply_reject(run, opp, resolutions.matching(key, desc_sha, "reject")):
            continue
        mine = resolutions.for_key(key) if resolutions is not None else ()
        inputs = _sha(snap.content_sha256, profile_sha, registry_sha, *([resolutions.sha_for_key(key)] if mine and resolutions else []))
        posting = Posting(key=key, employer=p.employer, title=p.title, description=desc, location=p.location,
                          location_signal=p.location_signal, internship_type=p.internship_type, status="open",
                          jd_verified=True, jd_snapshot_sha256=desc_sha, source_url=ident.url, first_seen=opp.first_seen)
        if state in _AFTER_CV:
            if change.kind == "changed" and "description" in change.fields:
                opp.jd_changed_since_cv = True
                run.note(opp, "jd_rechecked", {"changed_fields": list(change.fields), "snapshot_sha256": desc_sha})
            elif desc_sha is not None and desc_sha == opp.jd_sha256 \
                    and state in (State.READY_FOR_OWNER_REVIEW, State.OWNER_REVIEWED) and opp.resume_versions:
                asks = resolutions.matching(key, desc_sha, "redraft_cv") if resolutions is not None else ()
                with_cv[key] = (next((e for e in asks if e.id not in opp.owner_decisions), None), posting)
            continue
        unrouted = (State.DISCOVERED, State.SOURCE_LIMITED, State.JD_VERIFIED, State.EVALUATED)
        if opp.inputs_sha256 == inputs and state not in unrouted:
            continue  # nothing changed since the last evaluation

        if state in (State.DISCOVERED, State.SOURCE_LIMITED):
            if desc is None or desc_sha is None:
                if opp.jd_read_attempts >= policy.max_jd_read_attempts:
                    continue  # attempts used up: it waits for the owner; nothing more is counted (a readable posting still proceeds)
                opp.jd_read_attempts += 1
                more = may_retry("jd_read", opp.jd_read_attempts, policy)
                reason = (f"the official job description could not be read (attempt {opp.jd_read_attempts} of "
                          f"{policy.max_jd_read_attempts}; " + ("it will be tried again)" if more else "waiting for you)"))
                if state == State.DISCOVERED:
                    run.move(opp, State.SOURCE_LIMITED, {"reason": reason})
                opp.reasons = [reason]
                continue
            if not run.move(opp, State.JD_VERIFIED, {"source_url": ident.url, "snapshot_sha256": desc_sha,
                                                    "verified_at": now.isoformat(), "source": p.source}):
                continue
        elif desc is None:
            continue  # keep the last evaluation; an unreadable re-check never upgrades or downgrades a role
        s = screen(posting, profile, evidence, now, resolutions.matching(key, desc_sha, "resolve") if resolutions else ())
        # a role left at EVALUATED by an interrupted run is routed again without a second transition
        if State(opp.state) != State.EVALUATED and not run.move(
                opp, State.EVALUATED, {"evaluation_sha256": s.sha256(), "snapshot_sha256": desc_sha}):
            continue
        screened[key] = s
        fresh.add(key)
        report.evaluated += 1
        opp.inputs_sha256, opp.evaluation_sha256 = inputs, s.sha256()
        opp.score, opp.eligibility, opp.hard_conflict = s.relevance.score, s.eligibility, bool(s.hard_conflicts)
        opp.conditions = [*s.blocking, *s.conditions]
        opp.blocking_checks = [c.id for c in s.checks if c.outcome == "unknown" and c.blocking]
        report.resolutions_applied += [r for r in s.resolutions_applied if r not in report.resolutions_applied]
        opp.fit = s.relevance.fit_summary()
        opp.cv_family = s.relevance.family if s.relevance.family in SCREEN_FAMILIES else "general"
        opp.cv_terms, opp.jd_sha256 = {**terms_for_cv(s.relevance), **_tool_terms(s.needs)}, s.jd_snapshot_sha256
        opp.cv_positioning = _positioning_of(posting, s).as_dict()

    # ---- policy -----------------------------------------------------------------------------------------------
    cands: list[Candidate] = []
    suspected: set[str] = set()     # possible repeats of a submitted role: shown in the review queue, never in a digest
    for k in sorted(screened):
        m = matches.get(k)
        cand = screened[k].to_candidate(duplicate_of=m.record_id if m and m.blocks_recommendation else None)
        if m and m.level == "probable" and m.status == "SUBMITTED_USER_CONFIRMED" and cand.eligibility == "eligible":
            # same employer and title as a role the owner reports as submitted, but not provably the same posting:
            # nothing is prepared or recommended until the owner says which it is
            note = f"may be the role you already applied to (record {m.record_id}); confirm before anything is prepared"
            cand = replace(cand, eligibility="needs_review", open_conditions=(note, *cand.open_conditions))
            store.opportunities[k].conditions.insert(0, note)
            suspected.add(k)
        cands.append(cand)
    # roles shortlisted on an earlier day whose CV is still owed: only postings listed again today, with no CV yet
    carry: list[str] = []
    for k in sorted(in_this_run - set(screened)):
        o = store.opportunities[k]
        if o.state != State.SHORTLISTED.value or not o.auto_tailor_pending or o.resume_versions or not o.jd_sha256:
            continue
        m = matches.get(k)
        if m and (m.blocks_new_cv or (m.level == "probable" and m.status == "SUBMITTED_USER_CONFIRMED")):
            o.auto_tailor_pending = False
            o.reasons.append(f"an earlier record may cover this role ({m.record_id}); no CV is prepared automatically")
            continue
        carry.append(k)
        cands.append(Candidate(key=k, score=o.score, eligibility="eligible", jd_verified=True, first_seen=o.first_seen))
    # CVs waiting for review: reuse or revise (cv_action). Re-drafting a CV under review is an owner override, so a
    # revision is made only on the owner's redraft_cv decision; an unchanged CV is reused and never made again
    redraft: dict[str, tuple[Resolution, tuple[str, ...]]] = {}
    for k, (ask, posting) in sorted(with_cv.items()):
        o, why = store.opportunities[k], ""
        s = screen(posting, profile, evidence, now, resolutions.matching(k, posting.jd_snapshot_sha256, "resolve") if resolutions else ())
        family = s.relevance.family if s.relevance.family in SCREEN_FAMILIES else "general"
        terms = {**terms_for_cv(s.relevance), **_tool_terms(s.needs)}
        pos = _positioning_of(posting, s)
        act = cv_action(registry, replace(_target(o), family=family, terms=terms, positioning=pos), _previous(o, cv_dir))
        report.cv_action_details.append({"key": k, "career": pos.career, **act.as_dict()})
        cand = s.to_candidate()
        if act.action == "reuse":
            _count(report, "reused")
            why = "not applied: the CV is reused (its content would not change)"
        elif ask is None:
            _count(report, "revision_available")
            continue
        elif cand.eligibility != "eligible" or decide(cand, policy).band in (None, "archive"):
            _count(report, "revision_available")
            why = "not applied: the posting now has open points or scores below the CV floor"
        if why:
            if ask is not None:
                o.owner_decisions.append(ask.id)
                report.owner_decisions.append({"id": ask.id, "kind": "redraft_cv", "outcome": why})
            continue
        assert ask is not None
        o.cv_family, o.cv_terms, o.cv_positioning = family, terms, pos.as_dict()
        redraft[k] = (ask, act.reasons)
        cands.append(replace(cand, first_seen=o.first_seen))
    wanted = {c.key for c in cands if decide(c, policy).auto_tailor}
    already = store.cv_made_on.get(local_date, 0)
    cap_closed = ""                 # database mode, and the database cap could not be read: no CV this run
    if cap is not None:
        try:
            already = max(already, cap.today()[1])
        except CapUnavailable as e:
            cap_closed = str(e)
            already = policy.max_cv_packages_per_run
            report.warnings.append(f"{cap_closed}; no CV is made in this run (fail closed)")
    decisions = {d.key: d for d in plan_run(cands, policy, already_tailored_this_run=already)}
    to_tailor: list[str] = []
    for key in sorted(screened):
        opp, s, d = store.opportunities[key], screened[key], decisions[key]
        opp.reasons = list(d.reasons)
        payload: dict[str, Any] = {"evaluation_sha256": s.sha256(), "score": s.relevance.score}
        if d.state in (State.INELIGIBLE, State.NEEDS_CONFIRMATION):
            payload["reason"] = "; ".join(d.reasons)[:500]
        if d.state == State.DUPLICATE:
            payload = {"duplicate_of": opp.history_ref or "", "match_level": "exact",
                       "basis": "already on record as submitted by the owner", "evaluation_sha256": s.sha256()}
        run.move(opp, d.state, payload)
        m = matches.get(key)
        opp.auto_tailor_pending = key in wanted
        if key in wanted and m and m.blocks_new_cv:
            opp.auto_tailor_pending = False
            opp.reasons.append(f"a CV package is already on record ({m.record_id}); no new one is created automatically")
        elif d.auto_tailor:
            to_tailor.append(key)
    for key in carry:
        opp, d = store.opportunities[key], decisions[key]
        opp.reasons = list(d.reasons)
        if d.auto_tailor:
            to_tailor.append(key)
    for key in redraft:
        if decisions[key].auto_tailor:
            to_tailor.append(key)
        else:   # capped: the owner's request stays open for a later run
            _count(report, "revision_available")
            report.owner_decisions.append({"id": redraft[key][0].id, "kind": "redraft_cv", "outcome": "waiting: the CV cap was reached"})
    report.auto_tailor_planned = len(to_tailor)
    for key in to_tailor:
        band = decisions[key].band or "unbanded"
        report.cv_bands[band] = report.cv_bands.get(band, 0) + 1
    report.cv_bands = dict(sorted(report.cv_bands.items()))

    # ---- CV packages (QA decides whether the owner is told) -----------------------------------------------
    ready: list[tuple[Opportunity, dict[str, Any]]] = []
    if to_tailor and tailor and not tools_ready():
        # no attempt is counted: the roles stay shortlisted with the CV owed, and a later run on a machine with the
        # tools prepares them while the postings are still listed
        report.warnings.append("document tools are not available here (node with the docx library, LibreOffice); no CV was created")
    elif tailor:
        for key in to_tailor:
            opp = store.opportunities[key]
            if not may_retry("document", opp.document_attempts, policy):
                opp.auto_tailor_pending = False
                report.warnings.append(f"{key}: document attempts used up; waiting for you")
                continue
            version = len(opp.resume_versions) + 1
            if cap is not None and not cap_closed:
                try:
                    slot = cap.reserve(key, version)
                except CapUnavailable as e:
                    cap_closed = str(e)
                    report.warnings.append(f"{cap_closed}; no further CV is made in this run (fail closed)")
                    break
                if not slot.reserved:
                    report.warnings.append(f"the daily CV cap of {slot.cap} in the database is reached for {slot.local_date}; "
                                           "the remaining CVs wait for a later day")
                    break
            opp.document_attempts += 1
            target = _target(opp)
            content = cv_content_sha256(registry, target)
            short = _title_part(opp.employer, opp.title)
            stub = _stub(registry.header.name.title(), opp.employer, short)
            try:
                pkg = tailor_cv(registry, target, cv_dir / _stub(opp.employer, short), stub, version, now)
            except RenderError as e:
                more = may_retry("document", opp.document_attempts, policy)
                opp.auto_tailor_pending = more
                report.warnings.append(f"{key}: CV not created ({e.code}); " + ("it is tried again in the next run" if more else "waiting for you"))
                continue
            opp.auto_tailor_pending = False
            store.cv_made_on[local_date] = store.cv_made_on.get(local_date, 0) + 1
            record = _write_package_record(pkg, opp, now)
            entry: dict[str, Any] = {"version": version, "pdf": pkg.pdf_path.name, "docx": pkg.docx_path.name, "record": record,
                     "cv_sha256": pkg.cv_sha256,
                     "docx_sha256": pkg.docx_sha256, "qa_status": pkg.qa.status, "qa_report_sha256": pkg.qa.sha256(),
                     "template_id": pkg.template_id, "registry_sha256": pkg.registry_sha256,
                     "jd_snapshot_sha256": pkg.jd_snapshot_sha256, "created_at": pkg.created_at, "content_sha256": content}
            opp.resume_versions.append(entry)
            if key in redraft:      # the owner asked for this version: the owner override of a CV waiting for review
                ask, why_new = redraft[key]
                entry["revision_reasons"] = list(why_new)
                run.owner_move(opp, State.CV_DRAFTED, {"resume_version": version, "reason": ask.reason, "owner_decision": ask.id})
                opp.owner_decisions.append(ask.id)
                report.owner_decisions.append({"id": ask.id, "kind": "redraft_cv",
                                               "outcome": f"version {version} made ({', '.join(why_new)})"})
                _count(report, "revised")
            else:
                run.move(opp, State.CV_DRAFTED, {"resume_version": version})
                _count(report, "new")
            if pkg.notify_allowed:
                run.move(opp, State.QA_PASSED, {"resume_version": version, "cv_sha256": pkg.cv_sha256,
                                                "qa_report_sha256": pkg.qa.sha256()})
                run.move(opp, State.READY_FOR_OWNER_REVIEW, {"resume_version": version, "cv_sha256": pkg.cv_sha256})
                ready.append((opp, entry))
            else:
                # check ids only: the details can quote CV text
                failed = ", ".join(e.split(" ", 1)[0] for e in pkg.qa.errors)[:200] or "QA checks failed"
                run.move(opp, State.QA_FAILED, {"resume_version": version, "reason": f"document QA failed: {failed}"})
                report.warnings.append(f"{key}: CV v{version} failed document QA ({failed}); not announced, waiting for you")
            report.packages.append({"key": key, **{k: entry[k] for k in ("version", "qa_status", "cv_sha256")}})

    # ---- notifications: only after QA; one digest per local date; never a second copy ------------------------
    for opp, entry in ready:
        try:
            msg = cv_ready_message(CvReadyInput(owner_ref, app_base_url, opp.key, opp.employer, opp.title,
                                                int(entry["version"]), str(entry["cv_sha256"]), str(entry["qa_status"]),
                                                opp.url, f"/review/{_sha(opp.key)[:16]}", tuple(opp.conditions)))
        except NotifyBlocked as e:
            report.warnings.append(f"{opp.key}: CV-ready alert not built ({e.code})")
            continue
        res = deliver(store.outbox, sender, msg, owner_ref, now)
        report.notifications.append({"kind": "cv_ready", "key": opp.key, "status": res.status, "sent_now": res.sent_now})
        if res.sent_now:
            run.note(opp, "notification_sent", {"kind": "cv_ready", "idempotency_key": msg.idempotency_key, "delivery": sender.mode})
    relevant = (State.SHORTLISTED, State.NEEDS_CONFIRMATION, State.READY_FOR_OWNER_REVIEW)
    items = []
    for key in sorted(fresh - suspected):
        opp = store.opportunities[key]
        if State(opp.state) in relevant and (opp.score or 0.0) >= policy.exploratory_min:
            try:
                items.append(OpportunityItem(key, opp.employer, opp.title, opp.score or 0.0, opp.fit, tuple(opp.conditions),
                                             opp.url, f"/jobs/{_sha(key)[:16]}", _earlier(matches.get(key))))
            except NotifyBlocked:
                continue
    excluded = sum(1 for k in fresh if store.opportunities[k].state == State.INELIGIBLE.value)
    try:
        digest = digest_message(DigestInput(owner_ref, local_date, app_base_url, tuple(items),
                                            frozenset(store.outbox.notified_jobs), report.seen, excluded))
    except NotifyBlocked as e:
        digest = None
        report.warnings.append(f"daily digest not built ({e.code})")
    res = deliver(store.outbox, sender, digest, owner_ref, now)
    report.notifications.append({"kind": "daily_digest", "status": res.status, "sent_now": res.sent_now,
                                 "items": len(digest.job_keys) if digest else 0})
    counts: dict[str, int] = {}
    for o in store.opportunities.values():
        counts[o.state] = counts.get(o.state, 0) + 1
    report.by_state = dict(sorted(counts.items()))
    return report
