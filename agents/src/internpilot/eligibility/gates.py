"""The eight hard gates. Each returns pass / fail / unknown with the inputs it used and their tiers, and belongs to a
category so the decision layer can distinguish legal/academic ineligibility from missing evidence, posting
applicability, posting availability and owner exclusions. An `unknown` never becomes a `pass` by inference."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import Literal

from internpilot.eligibility.location import assess_location
from internpilot.eligibility.posting import (
    ACADEMIC_CRITERIA_PATTERNS,
    COHORT_PATTERNS,
    WORK_AUTH_PATTERNS,
    CohortFact,
    DurationFact,
    WindowFact,
    add_months,
    cohort_contains,
    parse_cohort,
    parse_duration,
    parse_graduation,
    parse_window,
)
from internpilot.eligibility.roles import classify_role
from internpilot.eligibility.tiers import Tier, item_tier
from internpilot.eligibility.types import ChecklistItem, Job, ProfileSnapshot, Weights

GateResult = Literal["pass", "fail", "unknown"]
Category = Literal["legal_eligibility", "academic_eligibility", "timing", "posting_applicability", "posting_availability", "owner_exclusion", "posting_requirements"]

# Job-specific restrictions a posting may state. General work-authorisation / academic evidence never satisfies these by
# itself: each family found in the description makes G9 `unknown` until the owner records a check against it.
def _alt(patterns: tuple[str, ...]) -> str:
    return "|".join(f"(?:{p})" for p in patterns)


REQUIREMENT_FAMILIES: tuple[tuple[str, str, str], ...] = (
    ("citizenship_or_residency", _alt(WORK_AUTH_PATTERNS), "Confirm your E1/E2 basis satisfies the stated citizenship / residency / right-to-work / sponsorship requirement"),
    ("enrolment_or_year_of_study", _alt(COHORT_PATTERNS) + r"|year\s+[1-4]\b|undergraduate(s)?\s+only|currently\s+enrolled|local\s+universit|credit[-\s]bearing|school[-\s]endorsed",
     "Confirm the stated enrolment / graduation-cohort / year-of-study / credit-bearing condition against E3, E4 and E8"),
    ("academic_criteria", _alt(ACADEMIC_CRITERIA_PATTERNS), "Confirm the stated GPA / degree / programme requirement against your records"),
    ("duration_or_commitment", r"\b(minimum|at\s+least)\s+\d+\s*(months?|weeks?)|\d+\s*[-–]\s*\d+\s*months?|full[-\s]time\s+commitment|\d+\s+days?\s+(a|per)\s+week", "Check the stated duration / weekly commitment against your availability and E4/E5"),
    ("language_or_clearance", r"\bfluen(t|cy)\s+in\b|\bnative\s+speaker|security\s+clearance|background\s+check", "Confirm the stated language / clearance requirement"),
    ("age_or_other_statutory", r"\bage(d)?\s+(of\s+)?\d{2}|\bminimum\s+age\b|national\s+service", "Confirm the stated statutory condition"),
)


@dataclass(frozen=True)
class GateOutcome:
    id: str
    name: str
    category: Category
    result: GateResult
    rule: str
    reason: str
    inputs: dict[str, str] = field(default_factory=dict)  # input name → value shown to the owner
    tiers: dict[str, Tier] = field(default_factory=dict)  # input name → evidence tier
    posting_excerpt: str | None = None
    action: str | None = None  # what closes the gap when result != pass
    not_specified: bool = False  # R1: unknown because the POSTING does not state the information the check needs

    @property
    def assessment(self) -> str:
        """confirmed_pass | not_specified | unknown | fail — finer than `result`, which stays pass/fail/unknown."""
        if self.result == "pass":
            return "confirmed_pass"
        if self.result == "fail":
            return "fail"
        return "not_specified" if self.not_specified else "unknown"


def _excerpt(text: str, pattern: str) -> str | None:
    m = re.search(pattern, text, flags=re.IGNORECASE)
    if not m:
        return None
    s = max(0, m.start() - 60)
    return text[s : m.end() + 60].strip()[:160]


def _any(text: str | None, patterns: tuple[str, ...]) -> tuple[bool, str | None]:
    if not text:
        return False, None
    for p in patterns:
        ex = _excerpt(text, p)
        if ex:
            return True, ex
    return False, None


def _posting_duration(job: Job) -> DurationFact:
    if job.posting_duration_months:
        w = round(job.posting_duration_months * 52 / 12, 1)
        return DurationFact("stated", w, w, f"{job.posting_duration_months} months (structured field)", "structured")
    return parse_duration(job.description_text)


def _posting_window(job: Job) -> WindowFact:
    if job.posting_start or job.posting_end:
        s = (job.posting_start.year, job.posting_start.month) if job.posting_start else None
        e = (job.posting_end.year, job.posting_end.month) if job.posting_end else None
        return WindowFact("stated", s, e, f"{job.posting_start or '?'}..{job.posting_end or '?'} (structured fields)", "structured")
    w = parse_window(job.description_text)
    if w.status == "stated" and w.start and not w.end:
        d = _posting_duration(job)
        if d.status == "stated" and d.max_weeks is not None and d.min_weeks == d.max_weeks:
            months = max(1, round(d.max_weeks * 12 / 52))
            return WindowFact("stated", w.start, add_months(w.start, months - 1), f"{w.excerpt} + stated duration ({d.excerpt})", "description")
    return w


def _ym(d: date) -> tuple[int, int]:
    return (d.year, d.month)


def _fmt(ym: tuple[int, int] | None) -> str:
    return f"{ym[0]}-{ym[1]:02d}" if ym else "?"


def _rule_source(it: ChecklistItem) -> str:
    """How the official rule was stated, e.g. ' (stated as 3..6 months)'; nothing when stated in weeks or not recorded."""
    if it.rule_source_unit == "months" and (it.rule_source_min is not None or it.rule_source_max is not None):
        return f" (stated as {it.rule_source_min if it.rule_source_min is not None else '-'}..{it.rule_source_max if it.rule_source_max is not None else '-'} months)"
    return ""


def _note_presence(note: str | None) -> str:
    """D7: checklist notes are private; outputs say only whether one exists."""
    return "present (not shown)" if (note or "").strip() else "none"


def _anticipated(item: ChecklistItem) -> bool:
    """E8 graduation stays 'anticipated' unless ALL hold (P3-C): provenance recorded as university_confirmed, the item is
    confirmed (owner-confirmed with a referenced document / official source), and no note wording says otherwise."""
    note = item.note or ""
    university = item.graduation_provenance == "university_confirmed" and item_tier(item) == "confirmed"
    return not university or bool(re.search(r"\b(anticipat\w*|subject\s+to)\b", note, flags=re.IGNORECASE))


def _cohort_check(c: CohortFact, p: ProfileSnapshot) -> tuple[str, str, dict[str, str]]:
    """(reason, action, inputs) for a stated graduation-cohort condition. Always informational: G9 stays unknown."""
    e8 = p.item("E8")
    grad = parse_graduation(e8.note, e8.expected_graduation)
    tier = item_tier(e8)
    basis = ("not confirmed" if tier == "unknown" else ("owner-attested" if tier == "owner_attested" else "documented")) + (", anticipated — not university-confirmed" if grad and _anticipated(e8) else "")
    ranges = ", ".join(("up to " + _fmt(e) if s[0] < 2000 else _fmt(s) if s == e else f"{_fmt(s)}..{_fmt(e)}") for s, e in c.ranges)
    inputs = {"graduation cohort (posting)": f"'{c.expression}' → {ranges}" + (" (season words read approximately)" if c.approximate else ""),
              "expected graduation (E8)": (_fmt(grad) + f" ({basis})") if grad else "not recorded"}
    if c.conditions:
        inputs["cohort conditions (posting)"] = ", ".join(c.conditions)
    who = f"'{c.expression}'"
    if grad is None:
        cmp, act = "cannot be compared — no expected graduation month in E8", "Record your expected graduation month on E8, then compare it with the posting's cohort"
    elif cohort_contains(c, grad):
        cmp = f"your {_fmt(grad)} ({basis}) appears inside it"
        act = f"Confirm with the employer that a {_fmt(grad)} graduation meets {who}" + (" and that it is still expected (it is anticipated, not university-confirmed)" if _anticipated(e8) else "")
    else:
        cmp = f"your {_fmt(grad)} ({basis}) appears OUTSIDE it"
        act = f"Ask the employer whether a {_fmt(grad)} graduation qualifies for {who} before applying" + (" (your date is anticipated, not university-confirmed — check it with university too)" if _anticipated(e8) else "")
    inputs["comparison"] = cmp
    if c.conditions:
        act += f"; also confirm the stated condition(s): {', '.join(c.conditions)}"
    return f"graduation cohort {who}: {cmp} — not decided automatically", act + " — record the outcome; nothing is inferred", inputs


def g1_work_auth(job: Job, p: ProfileSnapshot) -> GateOutcome:
    e1, e2 = item_tier(p.item("E1")), item_tier(p.item("E2"))
    tiers: dict[str, Tier] = {"work_auth_status": "confirmed" if p.work_auth_status == "owner_confirmed" else "unknown", "E1": e1, "E2": e2}
    inputs = {"work_auth_status": p.work_auth_status, "E1": p.item("E1").status + "/" + p.item("E1").evidence_type, "E2": p.item("E2").status + "/" + p.item("E2").evidence_type,
              "posting text": "present" if (job.description_text or "").strip() else "absent"}
    if "work_auth" in p.reported_context:
        inputs["imported work_auth (reported, not used)"] = f"present, {len(p.reported_context['work_auth'])} chars (not shown)"
    stated, ex = _any(job.description_text, WORK_AUTH_PATTERNS)
    rule = ("work_auth_status owner_confirmed AND E1 and E2 confirmed with a document or official source; any posting statement about citizenship, "
            "residency, right/authorisation to work, local candidates or sponsorship requires a job-specific owner check (never inferred either way)")
    action_candidate = "Confirm E1 (residency basis) and E2 (pass validity) on Profile ▸ E1–E11 with a document or official source, then record the hard status with the attestation"
    if p.work_auth_status != "owner_confirmed" or e1 != "confirmed" or e2 != "confirmed":
        missing = [k for k, t in tiers.items() if t != "confirmed"]
        attested = [k for k in ("E1", "E2") if tiers[k] == "owner_attested"]
        reason = f"work authorisation not established: {', '.join(missing)} not confirmed" + (f" ({', '.join(attested)} owner-attested only — attestation alone does not establish job-specific legal eligibility)" if attested else "")
        if stated:
            reason += "; the posting also states a work-authorisation/residency requirement that will need a job-specific check"
            action_candidate += "; then compare it with the posting's stated requirement"
        return GateOutcome("G1", "Work authorisation", "legal_eligibility", "unknown", rule, reason, inputs, tiers, ex, action_candidate)
    if stated:
        return GateOutcome("G1", "Work authorisation", "legal_eligibility", "unknown", rule,
                           "the posting states a work-authorisation / residency / sponsorship requirement; your confirmed basis has not been checked against it", inputs, tiers, ex,
                           "Compare the posting requirement with your confirmed E1/E2 basis and record the outcome (owner review)")
    if not (job.description_text or "").strip():
        return GateOutcome("G1", "Work authorisation", "legal_eligibility", "pass", rule,
                           "candidate work authorisation confirmed with documentary evidence; posting text absent, so posting-side restrictions are not checked here (G9 reports them as not specified)",
                           inputs, tiers, None)
    return GateOutcome("G1", "Work authorisation", "legal_eligibility", "pass", rule,
                       "candidate work authorisation confirmed with documentary evidence; no work-authorisation restriction detected in the posting (detection is limited to known phrasings)", inputs, tiers, ex)


def g2_school_eligibility(job: Job, p: ProfileSnapshot) -> GateOutcome:
    e3, e4 = item_tier(p.item("E3")), item_tier(p.item("E4"))
    it4 = p.item("E4")
    dur = _posting_duration(job)
    tiers: dict[str, Tier] = {"school_eligibility_status": "confirmed" if p.school_eligibility_status == "owner_confirmed" else "unknown", "E3": e3, "E4": e4}
    rule_weeks = (it4.allowed_min_weeks, it4.allowed_max_weeks)
    inputs = {"school_eligibility_status": p.school_eligibility_status, "E3": p.item("E3").status + "/" + p.item("E3").evidence_type, "E4": it4.status + "/" + it4.evidence_type,
              "academic duration rule (E4)": (f"{rule_weeks[0] or '-'}..{rule_weeks[1] or '-'} weeks" + _rule_source(it4)) if any(rule_weeks) else "not recorded",
              "posting duration": (f"{dur.min_weeks}..{dur.max_weeks if dur.max_weeks is not None else 'open'} weeks ({dur.source})" if dur.status == "stated" else dur.status)}
    if "school_rules" in p.reported_context:
        inputs["imported school_rules (reported, not used)"] = f"present, {len(p.reported_context['school_rules'])} chars (not shown)"
    rule = ("school_eligibility_status owner_confirmed AND E3/E4 confirmed with a document or official source AND an academic duration rule recorded on E4 with that "
            "evidence AND the posting's explicitly stated duration inside the rule; career-brief preferences are never used as an academic limit")
    if p.school_eligibility_status != "owner_confirmed" or e3 != "confirmed" or e4 != "confirmed":
        missing = [k for k, t in tiers.items() if t != "confirmed"]
        attested = [k for k in ("E3", "E4") if tiers[k] == "owner_attested"]
        reason = f"school internship eligibility not established: {', '.join(missing)} not confirmed" + (f" ({', '.join(attested)} owner-attested only — attestation alone does not establish academic eligibility)" if attested else "")
        return GateOutcome("G2", "School internship eligibility", "academic_eligibility", "unknown", rule, reason, inputs, tiers, None,
                           "Confirm E3 and E4 with the university internship policy (official source) or the programme office letter (document), then record the hard status")
    if rule_weeks[0] is None and rule_weeks[1] is None:
        return GateOutcome("G2", "School internship eligibility", "academic_eligibility", "unknown", rule,
                           "no verified academic duration rule: E4 has no allowed internship duration recorded with official evidence", inputs, tiers, None,
                           "Record the programme's allowed internship duration on E4 together with the official source (the career-brief target duration is a preference, not a rule)")
    if dur.status != "stated":
        nsp = dur.status in ("not_specified", "vague")
        return GateOutcome("G2", "School internship eligibility", "academic_eligibility", "unknown", rule,
                           {"not_specified": "the posting does not state its duration", "vague": "the posting's duration is vague", "conflicting": "the posting states conflicting durations"}[dur.status],
                           inputs, tiers, dur.excerpt, "Check the internship duration in the posting or with the employer, then compare it with the E4 rule", not_specified=nsp)
    lo_r, hi_r = rule_weeks[0] or 0.0, rule_weeks[1] if rule_weeks[1] is not None else float("inf")
    lo_p, hi_p = dur.min_weeks or 0.0, dur.max_weeks if dur.max_weeks is not None else float("inf")
    if hi_p < lo_r or lo_p > hi_r:
        return GateOutcome("G2", "School internship eligibility", "academic_eligibility", "fail", rule,
                           f"the stated posting duration ({dur.min_weeks}–{dur.max_weeks if dur.max_weeks is not None else 'open'} weeks) is outside the verified academic rule ({rule_weeks[0] or '-'}–{rule_weeks[1] or '-'} weeks)",
                           inputs, tiers, dur.excerpt, "If the programme allows an exception, record it on E4 with the official source")
    if lo_p >= lo_r and hi_p <= hi_r:
        return GateOutcome("G2", "School internship eligibility", "academic_eligibility", "pass", rule,
                           "eligibility confirmed and the stated posting duration is inside the verified academic duration rule", inputs, tiers, dur.excerpt)
    return GateOutcome("G2", "School internship eligibility", "academic_eligibility", "unknown", rule,
                       "the stated posting duration is only partly inside the verified academic rule (e.g. an open-ended minimum or a range crossing a limit)", inputs, tiers, dur.excerpt,
                       "Confirm the exact duration with the employer and compare it with the E4 rule")


def g3_enrolment(job: Job, p: ProfileSnapshot) -> GateOutcome:
    e8 = p.item("E8")
    t = item_tier(e8)
    grad = parse_graduation(e8.note, e8.expected_graduation)
    win = _posting_window(job)
    cohort = parse_cohort(job.description_text)
    inputs = {"E8": f"{e8.status}/{e8.evidence_type}" + (f" confirmed_on={e8.confirmed_on}" if e8.confirmed_on else ""), "E8 note": _note_presence(e8.note),
              "expected graduation (month)": _fmt(grad) + (" (anticipated)" if grad and _anticipated(e8) else ""),
              "posting end (month)": _fmt(win.end) if win.status == "stated" else win.status}
    if cohort.status != "not_specified":
        inputs["posting graduation-cohort condition"] = "present — assessed in G9, not an internship end date"
    rule = ("E8 owner_confirmed (attestation suffices for the owner's own enrolment) AND the posting's stated end month is before the expected graduation month; "
            "an end in or after that month, or an unstated end, is unknown — never inferred")
    if t == "unknown":
        return GateOutcome("G3", "Enrolment / graduation timing", "academic_eligibility", "unknown", rule, "enrolment and expected graduation not confirmed", inputs, {"E8": t}, None,
                           "Confirm E8 on Profile ▸ E1–E11 (attestation, or the enrolment letter as a document)")
    if grad is None:
        return GateOutcome("G3", "Enrolment / graduation timing", "academic_eligibility", "unknown", rule, "expected graduation month not stated in E8", inputs, {"E8": t}, None,
                           "Add the expected graduation month and year to E8")
    if win.status != "stated" or win.end is None:
        return GateOutcome("G3", "Enrolment / graduation timing", "academic_eligibility", "unknown", rule,
                           f"enrolment confirmed ({'owner-attested' if t == 'owner_attested' else 'documented'}), but the posting does not state an internship end month to compare with graduation {_fmt(grad)}"
                           + ("; the posting's graduation-cohort condition is a separate requirement (see G9) and is not used as an end date" if cohort.status != "not_specified" else ""),
                           inputs, {"E8": t}, win.excerpt, "Check the internship end date in the posting or with the employer", not_specified=win.status in ("not_specified", "vague") or win.end is None)
    if win.end < grad:
        return GateOutcome("G3", "Enrolment / graduation timing", "academic_eligibility", "pass", rule,
                           f"the posting ends {_fmt(win.end)}, before the expected graduation {_fmt(grad)} ({'owner-attested' if t == 'owner_attested' else 'documented'}" + (", anticipated" if _anticipated(e8) else "") + ")", inputs, {"E8": t}, win.excerpt)
    return GateOutcome("G3", "Enrolment / graduation timing", "academic_eligibility", "unknown", rule,
                       f"the posting ends {_fmt(win.end)}, in or after the expected graduation {_fmt(grad)} — confirm the programme and employer allow it", inputs, {"E8": t}, win.excerpt,
                       "Check whether an internship ending at or after graduation is allowed and record the outcome")


def g4_availability(job: Job, p: ProfileSnapshot) -> GateOutcome:
    win = _posting_window(job)
    exact = bool(job.posting_start and job.posting_end)
    e5 = p.item("E5")
    inputs = {"availability": f"{p.availability_start or '-'}..{p.availability_end or '-'}", "E5": e5.status,
              "hours per week (E5, owner-reported, context only)": str(e5.hours_per_week) if e5.hours_per_week else "not recorded",
              "posting window": (f"{job.posting_start}..{job.posting_end} (structured)" if exact else f"{_fmt(win.start)}..{_fmt(win.end)} ({win.source}, month granularity)" if win.status == "stated" else win.status)}
    rule = ("availability_start/end set AND the posting's explicitly stated window lies inside it; disjoint windows fail; partial overlap, same-boundary "
            "months without exact days, vague or unstated windows are unknown")
    if p.availability_start is None or p.availability_end is None:
        return GateOutcome("G4", "Availability window", "timing", "unknown", rule, "availability dates not set", inputs, {"availability": "unknown"}, None,
                           "Set availability start/end on Profile (hard statuses) and confirm E5")
    if exact:
        ps, pe = job.posting_start, job.posting_end
        assert ps is not None and pe is not None
        if pe < p.availability_start or ps > p.availability_end:
            return GateOutcome("G4", "Availability window", "timing", "fail", rule, "the posting window does not overlap your availability", inputs, {"availability": "confirmed"}, None,
                               "Nothing to do unless your availability changes")
        if ps >= p.availability_start and pe <= p.availability_end:
            return GateOutcome("G4", "Availability window", "timing", "pass", rule, "the stated posting window lies inside your availability", inputs, {"availability": "confirmed"})
        return GateOutcome("G4", "Availability window", "timing", "unknown", rule, "the posting window only partly overlaps your availability", inputs, {"availability": "confirmed"}, None,
                           "Check whether the employer can adjust the dates")
    if win.status != "stated" or win.start is None or win.end is None:
        why = {"not_specified": "the posting does not state its window", "vague": "the posting's timing is vague (no explicit months)", "conflicting": "the posting states conflicting dates",
               "stated": "the posting states a start month but no end and no exact duration"}[win.status]
        return GateOutcome("G4", "Availability window", "timing", "unknown", rule, why, inputs, {"availability": "confirmed"}, win.excerpt,
                           "Check the internship dates in the posting or with the employer", not_specified=win.status != "conflicting")
    a0, a1 = _ym(p.availability_start), _ym(p.availability_end)
    if win.end < a0 or win.start > a1:
        return GateOutcome("G4", "Availability window", "timing", "fail", rule, f"the stated window {_fmt(win.start)}..{_fmt(win.end)} does not overlap your availability", inputs,
                           {"availability": "confirmed"}, win.excerpt, "Nothing to do unless your availability changes")
    if win.start > a0 and win.end < a1:
        return GateOutcome("G4", "Availability window", "timing", "pass", rule, f"the stated window {_fmt(win.start)}..{_fmt(win.end)} lies inside your availability", inputs, {"availability": "confirmed"}, win.excerpt)
    return GateOutcome("G4", "Availability window", "timing", "unknown", rule,
                       f"the stated window {_fmt(win.start)}..{_fmt(win.end)} touches or crosses a boundary month of your availability; exact days are not stated", inputs,
                       {"availability": "confirmed"}, win.excerpt, "Confirm the exact start and end dates with the employer")


def g5_role_type(job: Job, p: ProfileSnapshot) -> GateOutcome:
    """Shared deterministic classifier (`roles.classify_role`): an explicit internship signal in the title or a
    role-defining statement in the description passes; an explicit graduate/full-time/senior title or a discovery
    non-internship classification fails; everything else — conflicts, experience-only mentions, no signal — is unknown."""
    sig = classify_role(job.title, job.description_text, job.internship_type)
    inputs = {"internship_type (discovery)": job.internship_type, "title": job.title[:100], "basis": sig.basis}
    rule = ("internship signal in the title, or a description statement that this role is an internship, passes; an explicit "
            "new-graduate / graduate-programme / permanent / full-time / senior title, or discovery's non-internship classification, fails; "
            "conflicting signals, past-internship mentions and missing signals stay unknown (never pass)")
    tier: Tier = "confirmed" if sig.basis in ("stored_internship_with_signal", "stored_non_internship") else "reported" if sig.kind != "ambiguous" else "unknown"
    if sig.kind == "internship":
        return GateOutcome("G5", "Role type", "posting_applicability", "pass", rule, sig.reason, inputs, {"role_type": tier}, sig.excerpt)
    if sig.kind == "non_internship":
        return GateOutcome("G5", "Role type", "posting_applicability", "fail", rule, sig.reason, inputs, {"role_type": tier}, sig.excerpt,
                           "Not an internship — excluded from the internship search regardless of the fit score")
    return GateOutcome("G5", "Role type", "posting_applicability", "unknown", rule, sig.reason, inputs, {"role_type": "unknown"}, sig.excerpt,
                       "Open the posting and check whether it is an internship (the Jobs page shows discovery's classification but has no control to change it; record your conclusion in your notes)")


def g6_location(job: Job, p: ProfileSnapshot) -> GateOutcome:
    loc = assess_location(job.location, job.location_signal, job.title, job.description_text)
    inputs = {"location_signal (discovery)": job.location_signal, "location field": (job.location or "")[:80], "assessment": loc.kind}
    if loc.coverage_context:
        inputs["market/territory context (not workplace)"] = " | ".join(loc.coverage_context)[:200]
    rule = ("workplace = the structured location field plus explicit description statements ('based in', 'located in', 'work location:'); market, territory, "
            "client and language mentions are context only. Singapore with no contrary workplace statement passes; a field naming no Singapore fails; "
            "multi-location or a conflicting workplace statement is unknown (never a confirmed fail)")
    if loc.kind == "singapore":
        return GateOutcome("G6", "Location basis", "posting_applicability", "pass", rule, loc.reason, inputs, {"location": "reported"}, loc.excerpt)
    if loc.kind == "elsewhere":
        return GateOutcome("G6", "Location basis", "posting_applicability", "fail", rule, loc.reason, inputs, {"location": "reported"}, loc.excerpt,
                           "Not a Singapore posting — nothing to do unless the employer offers a Singapore option")
    if loc.kind in ("multi_location", "conflict"):
        return GateOutcome("G6", "Location basis", "posting_applicability", "unknown", rule, loc.reason, inputs, {"location": "unknown"}, loc.excerpt,
                           "Confirm with the posting or employer that the role can be done from Singapore")
    return GateOutcome("G6", "Location basis", "posting_applicability", "unknown", rule, loc.reason, inputs, {"location": "unknown"}, loc.excerpt,
                       "Confirm the work location / remote arrangement with the posting", not_specified=loc.kind == "unspecified")


def g7_liveness(job: Job, p: ProfileSnapshot, now: datetime, w: Weights) -> GateOutcome:
    seen = job.last_seen_at
    age_days = (now - seen).days if seen else None
    inputs = {"status": job.status, "last_seen_at": seen.isoformat() if seen else "-", "last_verified_at": job.last_verified_at.isoformat() if job.last_verified_at else "-", "age_days": str(age_days) if age_days is not None else "-"}
    rule = f"stored discovery status open AND seen in a listing scan within {w.freshness_days} days passes (listed_open — not employer confirmation); closed/stale fail; unverified stays unknown — freshness alone never proves liveness"
    if job.status in ("closed", "stale"):
        return GateOutcome("G7", "Posting availability", "posting_availability", "fail", rule, f"stored discovery status {job.status}", inputs, {"status": "reported"}, None, "Nothing to do; discovery no longer lists the posting")
    if job.status == "open" and age_days is not None and age_days <= w.freshness_days:
        return GateOutcome("G7", "Posting availability", "posting_availability", "pass", rule, f"listed as open by job discovery, last seen in a listing scan {age_days} days ago — stored discovery status, not employer-confirmed availability", inputs, {"status": "reported"})
    if job.status == "open":
        return GateOutcome("G7", "Posting availability", "posting_availability", "unknown", rule, f"open but last seen {age_days if age_days is not None else 'unknown'} days ago (beyond the {w.freshness_days}-day window)", inputs, {"status": "reported"}, None,
                           "Re-verify the posting before applying")
    return GateOutcome("G7", "Posting availability", "posting_availability", "unknown", rule, "posting liveness unverified", inputs, {"status": "unknown"}, None, "Re-verify the posting before applying")


LEGAL_SUFFIXES = r"\b(pte|private|ltd|limited|inc|incorporated|llc|llp|corp|corporation|co|company|plc|gmbh|ag|sa|bv|holdings?|group|singapore|sg|asia|apac|technologies|technology)\b"


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", s.lower())).strip()


def normalize_employer(name: str) -> str:
    """Lower-case, punctuation removed, legal/regional suffixes dropped: 'Metabase Pte. Ltd.' → 'metabase'."""
    n = re.sub(LEGAL_SUFFIXES, " ", _norm(name))
    return re.sub(r"\s+", " ", n).strip()


def g8_owner_exclusions(job: Job, p: ProfileSnapshot) -> GateOutcome:
    emp = normalize_employer(job.employer)
    title = _norm(job.title)
    inputs = {"employer (normalised)": emp[:80], "excluded_companies": ", ".join(p.excluded_companies)[:120], "excluded_tracks": ", ".join(p.excluded_tracks)[:120]}
    if p.employer_aliases:
        inputs["approved aliases"] = "; ".join(f"{k}: {', '.join(v)}" for k, v in sorted(p.employer_aliases.items()))[:160]
    rule = ("excluded company matches only by normalised exact name or an owner-approved alias (no substring matching); excluded track matches whole words in "
            "the title; an owner exclusion is a preference, not legal ineligibility")
    for c in p.excluded_companies:
        target = normalize_employer(c)
        names = {target} | {normalize_employer(a) for a in p.employer_aliases.get(target, ())}
        if target and emp in names:
            how = "exact name" if emp == target else "owner-approved alias"
            return GateOutcome("G8", "Owner exclusions", "owner_exclusion", "fail", rule, f"employer matches your excluded company '{c}' ({how})", inputs, {"owner_preference": "confirmed"}, None,
                               "Remove the exclusion on Profile ▸ Career brief if you want this employer considered")
    for t in p.excluded_tracks:
        nt = _norm(t)
        if nt and re.search(r"\b" + re.escape(nt) + r"\b", title):
            return GateOutcome("G8", "Owner exclusions", "owner_exclusion", "fail", rule, f"title matches your excluded track '{t}' (exact label)", inputs, {"owner_preference": "confirmed"}, None,
                               "Remove the exclusion on Profile ▸ Career brief if you want this track considered")
    for t in p.excluded_tracks:
        phrase = track_phrase_match(t, job.title)
        if phrase:
            inputs["track match"] = f"possible_match: phrase '{phrase}' of excluded track '{t}'"[:200]
            return GateOutcome("G8", "Owner exclusions", "owner_exclusion", "unknown", rule,
                               f"possible match with your excluded track '{t}': the title '{job.title[:80]}' matches its phrase '{phrase}' — owner confirmation required; not excluded automatically",
                               inputs, {"owner_preference": "confirmed", "track match": "unknown"}, job.title[:120],
                               f"Decide whether this role falls under your excluded track '{t}' (your stored preferences are not changed)")
    return GateOutcome("G8", "Owner exclusions", "owner_exclusion", "pass", rule, "no owner exclusion applies (exact labels and their phrases checked)", inputs, {"owner_preference": "confirmed"})


# ---- D2: excluded-track phrase matching (Option A) -------------------------------------------------------------------
# A compound label such as "Pure Software Engineering / Backend Engineering" is split into meaningful phrases
# ("software engineering", "backend engineering"); a phrase found in the title (normalised, stemmed, contiguous) is a
# POSSIBLE match that the owner must confirm. Broad single words ("engineering", "data", "product") never match alone.
TRACK_SPLIT = r"\s*(?:/|&|,|;|\+|\(|\)|\band\b|\bor\b)\s*"
TRACK_QUALIFIERS = {"pure", "general", "generic", "core", "traditional", "classic", "hardcore", "only", "other", "any", "all", "focused", "heavy", "based"}
TRACK_TRAILERS = {"role", "roles", "position", "positions", "job", "jobs", "track", "tracks", "work", "function", "functions"}
BROAD_TERMS = {"engineer", "research", "analy", "data", "product", "business", "operation", "manag", "market", "technology", "tech", "ai", "model", "develop",
               "design", "strategy", "solution", "system", "scien", "intern", "associate", "specialist", "consult", "support", "service", "digital", "general"}
STEMS = (("engineering", "engineer"), ("engineers", "engineer"), ("researchers", "research"), ("researcher", "research"), ("developers", "develop"),
         ("developer", "develop"), ("development", "develop"), ("analysts", "analy"), ("analyst", "analy"), ("analytics", "analy"), ("analysis", "analy"),
         ("scientists", "scien"), ("scientist", "scien"), ("science", "scien"), ("designers", "design"), ("designer", "design"), ("managers", "manag"),
         ("manager", "manag"), ("management", "manag"), ("marketing", "market"), ("marketer", "market"), ("operations", "operation"), ("solutions", "solution"),
         ("systems", "system"), ("consultant", "consult"), ("consulting", "consult"), ("models", "model"), ("modelling", "model"), ("modeling", "model"))
STEM = dict(STEMS)
JOINED = ((r"\bback[\s-]+end\b", "backend"), (r"\bfront[\s-]+end\b", "frontend"), (r"\bfull[\s-]+stack\b", "fullstack"), (r"\bdev[\s-]?ops\b", "devops"), (r"\bml\b", "machine learning"))


def _stems(s: str) -> list[str]:
    s = s.lower()
    for pat, rep in JOINED:
        s = re.sub(pat, rep, s)
    return [STEM.get(w, w) for w in _norm(s).split()]


def track_phrases(label: str) -> list[tuple[list[str], str]]:
    """Meaningful (stemmed phrase, label segment) pairs of an excluded-track label; a single broad word is never a phrase."""
    out: list[tuple[list[str], str]] = []
    for seg in re.split(TRACK_SPLIT, label, flags=re.IGNORECASE):
        shown = _norm(seg).split()
        words = [w for w in _stems(seg) if w]
        if len(shown) != len(words):  # a joined form changed the word count ("back end" → "backend"); show the stems
            shown = list(words)
        while words and words[0] in TRACK_QUALIFIERS:
            words, shown = words[1:], shown[1:]
        while words and words[-1] in TRACK_TRAILERS:
            words, shown = words[:-1], shown[:-1]
        if not words or (len(words) == 1 and (words[0] in BROAD_TERMS or len(words[0]) < 3)):
            continue
        if all(words != w for w, _ in out):
            out.append((words, " ".join(shown)))
    return out


def track_phrase_match(label: str, title: str) -> str | None:
    """The first phrase of `label` that occurs contiguously (whole stemmed words) in `title`, as written in the label."""
    tw = _stems(title)
    for ph, seg in track_phrases(label):
        n = len(ph)
        if any(tw[i:i + n] == ph for i in range(len(tw) - n + 1)):
            return seg
    return None


def g9_posting_requirements(job: Job, p: ProfileSnapshot) -> GateOutcome:
    """Job-specific restrictions stated by the posting. General evidence (G1–G4) can never satisfy them automatically:
    every detected family stays `unknown` until the owner records a check; a missing description means the
    requirements are unreadable, which is also `unknown`. This gate never fails (a contradiction needs the owner)."""
    rule = "job-specific requirements stated in the posting are unknown until the owner confirms them; a missing description leaves them unreadable (unknown); general work-authorisation/academic evidence never satisfies a posting-specific restriction by itself"
    text = job.description_text or ""
    if not text.strip():
        return GateOutcome("G9", "Posting-specific requirements", "posting_requirements", "unknown", rule, "job description not available — posting-specific requirements unreadable",
                           {"description": "missing"}, {"description": "unknown"}, None, "Fetch/verify the job description, then review any stated requirements", not_specified=True)
    found: list[tuple[str, str, str]] = []
    for family, pattern, action in REQUIREMENT_FAMILIES:
        ex = _excerpt(text, pattern)
        if ex:
            found.append((family, ex, action))
    if not found:
        return GateOutcome("G9", "Posting-specific requirements", "posting_requirements", "pass", rule, "no job-specific restriction phrases detected in the description (phrase detection is deterministic and limited to known families)",
                           {"description": f"{len(text)} chars", "families_checked": ", ".join(f for f, _, _ in REQUIREMENT_FAMILIES)}, {"description": "reported"})
    fam = ", ".join(f for f, _, _ in found)
    inputs = {"families_found": fam, "excerpts": " | ".join(e for _, e, _ in found)[:400]}
    reason = f"the posting states requirement(s) in: {fam} — not checked against your evidence"
    actions = [a for _, _, a in found]
    excerpt: str | None = found[0][1]
    cohort = parse_cohort(text)
    if cohort.status == "stated":
        c_reason, c_action, c_inputs = _cohort_check(cohort, p)
        inputs.update(c_inputs)
        reason += f"; {c_reason}"
        actions = [c_action if f == "enrolment_or_year_of_study" else a for f, _, a in found]
        excerpt = cohort.excerpt
    elif cohort.status == "condition_only":
        inputs["cohort conditions (posting)"] = ", ".join(cohort.conditions)
    return GateOutcome("G9", "Posting-specific requirements", "posting_requirements", "unknown", rule, reason,
                       inputs, {f: "unknown" for f, _, _ in found}, excerpt, "; ".join(actions))


def run_gates(job: Job, p: ProfileSnapshot, now: datetime, w: Weights) -> list[GateOutcome]:
    """All nine gates, always evaluated in full so every failing/unknown gate is explained."""
    return [g1_work_auth(job, p), g2_school_eligibility(job, p), g3_enrolment(job, p), g4_availability(job, p),
            g5_role_type(job, p), g6_location(job, p), g7_liveness(job, p, now, w), g8_owner_exclusions(job, p), g9_posting_requirements(job, p)]


def utc_now() -> datetime:
    return datetime.now(UTC)


__all__ = ["GateOutcome", "date", "run_gates", "timedelta", "utc_now"]
