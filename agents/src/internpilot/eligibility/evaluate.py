"""Compose gates + fit into one deterministic, JSON-serialisable evaluation (contract job_evaluation 1.3).

Privacy (D7): outputs carry fact ids, categories, trust tiers and review states — never claim text, checklist notes or
imported profile text; job text appears only as bounded excerpts."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict
from datetime import datetime
from typing import Any

from internpilot.eligibility.gates import GateOutcome, run_gates
from internpilot.eligibility.scoring import score_fit
from internpilot.eligibility.types import (
    DEFAULT_WEIGHTS,
    Fact,
    Job,
    PriorHistoryFlag,
    ProfileSnapshot,
    Weights,
)

CONTRACT_VERSION = "1.3"
LIBRARY_VERSION = "p3b-0.5.0"
CANDIDATE_SIDE_GATES = ("G1", "G2", "G3", "G4", "G8")  # G5, G6, G7, G9 are job-side
ELIGIBILITY_GATES = ("G1", "G2", "G3", "G4", "G5", "G6", "G9")  # G7 = availability, G8 = owner exclusion (reported separately)


def _decide(gates: list[GateOutcome]) -> tuple[str, str]:
    core = [g for g in gates if g.id in ELIGIBILITY_GATES]
    fails = [g for g in core if g.result == "fail"]
    unknowns = [g for g in core if g.result == "unknown"]
    if fails:
        cats = sorted({g.category for g in fails})
        return "ineligible", "actual eligibility failure: " + "; ".join(f"{g.id} {g.name} — {g.reason}" for g in fails) + f" [{', '.join(cats)}]"
    if unknowns:
        nsp = [g for g in unknowns if g.not_specified]
        unk = [g for g in unknowns if not g.not_specified]
        parts = []
        if unk:
            parts.append("missing evidence / unknown eligibility: " + "; ".join(f"{g.id} {g.name} — {g.reason}" for g in unk))
        if nsp:
            parts.append("not specified by the posting: " + "; ".join(f"{g.id} {g.name} — {g.reason}" for g in nsp))
        return "needs_review", " | ".join(parts)
    return "eligible", "all seven eligibility gates pass on confirmed evidence (G9: no posting-specific restriction detected)"


def evaluate(job: Job, profile: ProfileSnapshot, facts: list[Fact], history: list[PriorHistoryFlag] | None = None,
             weights: Weights = DEFAULT_WEIGHTS, now: datetime | None = None) -> dict[str, Any]:
    """Pure function. `now` must be passed explicitly for reproducibility (tests and the CLI pin it)."""
    if now is None:
        raise ValueError("pass `now` explicitly (timezone-aware) so the evaluation is reproducible")
    gates = run_gates(job, profile, now, weights)
    eligibility, basis = _decide(gates)
    g7 = next(g for g in gates if g.id == "G7")
    g8 = next(g for g in gates if g.id == "G8")
    # stored discovery status, never employer-confirmed availability
    posting_available = {"pass": "listed_open", "fail": "closed", "unknown": "unknown"}[g7.result]
    owner_excluded = g8.result == "fail"
    exclusion_status = "excluded" if owner_excluded else ("possible_match" if g8.result == "unknown" else "none")
    owner_exclusion = {"status": exclusion_status, "reason": g8.reason,
                       "matched": g8.inputs.get("track match") if exclusion_status == "possible_match" else None,
                       "note": "an owner exclusion is a preference, never legal or academic ineligibility; a possible match is never applied automatically"}
    fit = score_fit(job, profile, facts, weights)

    gaps: list[dict[str, Any]] = []
    for g in gates:
        if g.result != "pass" and g.action:
            side = "job" if g.not_specified else ("candidate" if g.id in CANDIDATE_SIDE_GATES else "job")
            gaps.append({"gate": g.id, "side": side, "kind": "fail" if g.result == "fail" else ("not_specified" if g.not_specified else "unknown"), "missing": g.reason, "action": g.action})
    for f in sorted(facts, key=lambda x: x.id):
        if f.review_state in ("rejected", "left_unverified"):
            gaps.append({"fact_id": f.id, "side": "candidate", "kind": "excluded_evidence", "category": f.category, "missing": f"fact {f.id[:8]}… ({f.category}, {f.review_state}) not usable as evidence", "action": "Re-review the fact with a document if it should count"})
    for key, val in sorted(profile.reported_context.items()):
        gaps.append({"context": key, "side": "candidate", "kind": "reported_context", "missing": f"imported {key}: reported, not confirmed ({len(val)} chars of imported text, not shown)", "action": "Confirm through the E1–E11 checklist with evidence; the imported text is context only"})
    if fit.title_only:
        gaps.append({"gate": "fit", "side": "job", "kind": "missing_input", "missing": "job description not available", "action": "Fetch/verify the job description before relying on the fit score (title-only)"})
    missing_skills = [r for r in fit.skill_requirements if not r.evidenced]
    if missing_skills:
        gaps.append({"gate": "fit", "side": "candidate", "kind": "missing_evidence",
                     "missing": "not evidenced in the profile: " + ", ".join(f"{r.skill} ({r.level})" for r in missing_skills[:10]) + " (absence of evidence, not proof the skill is lacking)",
                     "action": "If you have this skill or experience, add a fact on Profile and review it with evidence; otherwise leave it — nothing is inferred either way"})
    elif not fit.skill_requirements and not fit.title_only:
        gaps.append({"gate": "fit", "side": "job", "kind": "missing_input", "missing": "no reliable skill requirements could be extracted from the description (curated vocabulary)",
                     "action": "Read the posting's requirements yourself; the skills dimension was not assessed"})

    history_flags = [
        {"source_ref": h.source_ref, "match_level": h.match_level, "submission_state": h.submission_state, "research_stage": h.research_stage,
         "note": "informational only — a CV draft or an import-time record is not a submission; nothing is merged or marked submitted"}
        for h in sorted(history or [], key=lambda h: h.source_ref)
    ]
    g5 = next(g for g in gates if g.id == "G5")
    confirm_exclusion = f"confirm the possible owner-exclusion match first ({g8.reason}); " if exclusion_status == "possible_match" else ""
    if owner_excluded:
        recommendation = f"skip by owner preference ({g8.reason}); eligibility itself is {eligibility}"
    elif g5.result == "fail":
        recommendation = f"not an internship ({g5.reason}) — excluded from the internship search regardless of the fit score"
    elif eligibility == "ineligible":
        recommendation = "do not apply — " + basis
    elif eligibility == "needs_review":
        recommendation = (confirm_exclusion + "resolve the open gates before applying"
                          + (" — the role type is unresolved, so a high fit score does not indicate a suitable internship" if g5.result == "unknown" else "")
                          + " — " + "; ".join(g["action"] for g in gaps if g.get("gate") in ELIGIBILITY_GATES))
    elif exclusion_status == "possible_match":
        recommendation = confirm_exclusion + f"eligibility itself is {eligibility}"
    elif posting_available != "listed_open":
        recommendation = f"eligible on the checks performed; posting availability {posting_available} — re-verify before applying"
    else:
        recommendation = "eligible on the checks performed; listed open by job discovery (re-verify with the employer); fit score is informational"

    rationale = (f"Eligibility {eligibility} ({basis}). Posting availability: {posting_available} ({g7.reason}). "
                 f"Owner exclusion: {'yes — ' + g8.reason if owner_excluded else ('possible match, owner confirmation required — ' + g8.reason) if exclusion_status == 'possible_match' else 'none'}. "
                 + (f"Fit {fit.score:g}/100" if fit.score is not None else "Fit not computable") + (" (title-only, capped)" if fit.capped else " (title-only)" if fit.title_only else "")
                 + f"; evidence confidence {fit.evidence_confidence} ({fit.confidence_reason}). Fit is informational and never makes a non-internship or unresolved role suitable.")

    out: dict[str, Any] = {
        "contract_version": CONTRACT_VERSION,
        "library_version": LIBRARY_VERSION,
        "model_version": None,
        "evaluated_at": now.isoformat(),
        "job_id": job.id,
        "profile_id": profile.profile_id,
        "profile_version": profile.profile_version,
        "eligibility": eligibility,
        "eligibility_basis": basis,
        "posting_available": posting_available,
        "owner_excluded": owner_excluded,
        "owner_exclusion": owner_exclusion,
        "recommendation": recommendation,
        "eligibility_reasons": [
            {"gate": g.id, "name": g.name, "category": g.category, "result": g.result, "assessment": g.assessment, "rule": g.rule, "reason": g.reason,
             "inputs": dict(sorted(g.inputs.items())), "tiers": dict(sorted(g.tiers.items())), "posting_excerpt": g.posting_excerpt, "action": g.action}
            for g in gates
        ],
        "score": fit.score,
        "score_title_only": fit.title_only,
        "score_capped": fit.capped,
        "score_breakdown": {
            "weights": {"skills": weights.skills, "track": weights.track, "experience": weights.experience, "preferences": weights.preferences, "completeness": weights.completeness,
                        "title_only_cap": weights.title_only_cap, "tier_multipliers": {"confirmed": weights.tier_confirmed, "owner_attested": weights.tier_owner_attested, "reported": weights.tier_reported, "unknown": weights.tier_unknown},
                        "provisional": True},
            "dimensions": [
                {"id": d.id, "weight": d.weight, "raw": d.raw, "weighted": None if d.weighted is None else round(d.weighted, 2), "reason": d.reason,
                 "facts": [asdict(u) for u in d.facts]}
                for d in fit.dimensions
            ],
        },
        "evidence_confidence": fit.evidence_confidence,
        "evidence_confidence_reason": fit.confidence_reason,
        "warnings": list(fit.warnings),
        "fit_rationale": rationale,
        "skill_requirements": {
            "extracted": bool(fit.skill_requirements),
            "note": ("curated vocabulary applied to requirement/responsibility statements and the title; 'not evidenced' means no profile fact records it, never that the candidate lacks it"
                     if fit.skill_requirements else "no reliable skill requirements could be extracted from the description" if not fit.title_only else "job description not available — only the title was checked"),
            "items": [{"skill": r.skill, "level": r.level, "excerpt": r.excerpt, "evidenced": r.evidenced, "best_tier": r.best_tier,
                       "evidenced_by": [{"fact_id": f, "tier": t} for f, t in r.evidenced_by]} for r in fit.skill_requirements],
        },
        "evidence_fact_ids": list(fit.fact_ids),
        "evidence_gaps": gaps,
        "prior_history_flags": history_flags,
        "safeguards": {"writes": "none", "model_calls": "none", "hosted": False},
    }
    out["evaluation_sha256"] = evaluation_digest(out)
    return out


def evaluation_digest(evaluation: dict[str, Any]) -> str:
    """SHA-256 of the canonical JSON of every field EXCEPT `evaluation_sha256` itself (never self-inclusive)."""
    body = {k: v for k, v in evaluation.items() if k != "evaluation_sha256"}
    return hashlib.sha256(json.dumps(body, sort_keys=True, default=str, ensure_ascii=False).encode()).hexdigest()


def to_json(evaluation: dict[str, Any]) -> str:
    return json.dumps(evaluation, sort_keys=True, indent=2, default=str, ensure_ascii=False)
