#!/usr/bin/env python3
"""P3-B real-data UAT — READ-ONLY hosted adapter (owner authorisation 2026-10-28, bounded to one run, ≤ 20 jobs).

Opens the hosted connection exactly like scripts/p3_fact_history.py (agents/.env SUPABASE_DATABASE_URL, or
INTERNPILOT_RO_DSN for the local harness), sets `default_transaction_read_only = on`, SELECTs the latest profile,
the evidence facts and a deterministic sample of jobs, evaluates them with the local P3-B engine and prints a sanitized
summary. It contains no INSERT/UPDATE/DELETE/COPY/CALL and never references job_evaluations as a write target.

Usage:  python3 scripts/p3b_hosted_readonly_uat.py [--now 2026-10-29T00:00:00+00:00] [--limit 20] [--json JOB_ID_PREFIX ...]
Privacy: claims and checklist notes stay in memory and are never printed (engine 0.4.0 emits ids/tiers only; E8's note is read only to parse the graduation month), no URLs,
no full JDs (≤ 160-char excerpts only where a requirement phrase matched), home directory never printed.
"""

from __future__ import annotations

import importlib.util
import os
import re
import sys
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "agents" / "src"))

from internpilot.eligibility import (
    DEFAULT_WEIGHTS,
    Fact,
    Job,
    PriorHistoryFlag,
    ProfileSnapshot,
    evaluate,
)
from internpilot.eligibility.checklist import checklist_from_stored
from internpilot.eligibility.evaluate import LIBRARY_VERSION, to_json
from internpilot.eligibility.roles import RoleSignal, classify_role

CANDIDATE_GATES = {"G1", "G2", "G3", "G4", "G8"}
JOB_GATES = {"G5", "G6", "G7", "G9"}
IMPORTED_CONTEXT_KEYS = ("work_auth", "school_rules", "internship_window_reported", "credit_bearing_minimum_weeks_reported")

# Candidate pool: every real (non-synthetic) Singapore-signal row of the owner. The sampler then applies the SAME
# deterministic role classifier as gate G5 (internpilot.eligibility.roles), excludes non-internships, closed/stale
# postings and unsignalled ambiguous roles (counted and listed, never relabelled), orders by internship-signal priority
# then canonical_key, and caps at 20.
POOL_SQL = """
select j.id, j.employer, j.title, j.status, j.internship_type, j.location, j.description_text, j.last_seen_at, j.last_verified_at,
       coalesce(j.raw_metadata->>'location_signal', 'unknown') as location_signal, j.canonical_key
from public.jobs j join public.job_sources s on s.id = j.source_id and s.owner_id = j.owner_id
where j.owner_id = %(owner)s and s.provider <> 'fixture' and not coalesce((j.raw_metadata->>'synthetic')::boolean, false)
  and coalesce(j.raw_metadata->>'location_signal', '') = 'singapore'
order by j.canonical_key
"""


@dataclass
class Loaded:
    profile: ProfileSnapshot
    facts: list[Fact]
    jobs: list[Job]
    keys: dict[str, str]  # job id → canonical_key (printed as provenance)
    history: dict[str, list[PriorHistoryFlag]]
    pool: int
    decisions: dict[str, int]          # filter decision → count (before the cap)
    selected_basis: dict[str, str]     # job id → role-classification basis
    ambiguous_examples: list[str]      # "key · title" of excluded ambiguous rows (first 10), identifiable not relabelled


def _module(name: str, rel: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)  # type: ignore[union-attr]
    return m


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", (s or "").lower())).strip()


def load_profile_facts(conn: Any) -> tuple[ProfileSnapshot, list[Fact], Any]:
    """Read-only session (asserted) → (latest profile snapshot, evidence facts, owner id). Shared with the review script."""
    conn.execute("set default_transaction_read_only = on")
    assert conn.execute("show default_transaction_read_only").fetchone()[0] == "on"
    owner = conn.execute("select owner_id from public.app_owner limit 1").fetchone()[0]
    p = conn.execute(
        "select id, profile_version, work_auth_status, school_eligibility_status, availability_start, availability_end, career_brief"
        " from public.candidate_profiles where owner_id=%s order by profile_version desc limit 1", (owner,)).fetchone()
    pid, ver, wa, se, a0, a1, brief = p
    brief = brief or {}
    cl = brief.get("eligibility_checklist") or {}
    checklist = checklist_from_stored(cl)  # shared storage contract (P3-C); notes kept only for E8
    reported = {k: "present (reported, not used)" for k in IMPORTED_CONTEXT_KEYS if k in brief}
    profile = ProfileSnapshot(str(pid), int(ver), wa, se, a0, a1, checklist,
                              tuple(brief.get("tracks") or ()), tuple(brief.get("excluded_tracks") or ()), tuple(brief.get("preferred_companies") or ()),
                              tuple(brief.get("excluded_companies") or ()), brief.get("target_start") or None, brief.get("target_duration_months") or None, reported)
    facts = [Fact(str(r[0]), r[1], r[2], r[3], bool(r[4]), r[5], r[6], r[1] == "achievement" and bool(re.search(r"\d", r[2])))
             for r in conn.execute("select id, category, claim, trust, verified_by_owner, review_state, corroboration from public.evidence_facts where owner_id=%s order by id", (owner,)).fetchall()]
    return profile, facts, owner


def load_history(conn: Any, owner: Any) -> list[tuple[Any, ...]]:
    return conn.execute("select source_ref, employer_normalized, title_normalized, canonical_key, posting_url_normalized, submission_state, research_stage"
                        " from public.prior_opportunities where owner_id=%s", (owner,)).fetchall()


def history_flags(job: Job, key: str, hist_rows: list[tuple[Any, ...]]) -> list[PriorHistoryFlag]:
    flags = []
    for sref, emp_n, title_n, ckey, _url_n, sub, stage in hist_rows:
        if ckey and ckey == key:
            flags.append(PriorHistoryFlag(sref, "exact", sub, stage))
        elif emp_n and emp_n == _norm(job.employer) and set(_norm(title_n).split()) & set(_norm(job.title).split()):
            flags.append(PriorHistoryFlag(sref, "probable", sub, stage))
    return flags


def load(conn: Any, limit: int) -> Loaded:
    profile, facts, owner = load_profile_facts(conn)
    pool_rows = conn.execute(POOL_SQL, {"owner": owner}).fetchall()
    decisions: Counter[str] = Counter()
    candidates: list[tuple[int, str, Any, RoleSignal]] = []
    ambiguous_examples: list[str] = []
    for r in pool_rows:
        sig = classify_role(r[2], r[6], r[4])
        if r[3] in ("closed", "stale"):
            decisions[f"excluded: posting {r[3]}"] += 1
        elif sig.kind == "non_internship":
            decisions[f"excluded: non-internship ({sig.basis})"] += 1
        elif sig.kind == "ambiguous" and sig.priority >= 9:
            decisions[f"excluded: ambiguous role type ({sig.basis})"] += 1
            if len(ambiguous_examples) < 10:
                ambiguous_examples.append(f"{r[10][:40]} · {r[2][:50]}")
        else:
            decisions[f"eligible for sample: {sig.kind} ({sig.basis}, priority {sig.priority})"] += 1
            candidates.append((sig.priority, r[10], r, sig))
    candidates.sort(key=lambda c: (c[0], c[1]))
    chosen = candidates[:limit]
    if len(candidates) > limit:
        decisions["not selected: over the cap"] = len(candidates) - limit
    jobs, keys, basis = [], {}, {}
    for _, _, r, sig in chosen:
        jid = str(r[0])
        jobs.append(Job(jid, r[1], r[2], r[3], r[4], r[5], r[9], r[6], r[7], r[8]))
        keys[jid] = r[10]
        basis[jid] = sig.basis
    hist_rows = load_history(conn, owner)
    history: dict[str, list[PriorHistoryFlag]] = {j.id: history_flags(j, keys[j.id], hist_rows) for j in jobs}
    return Loaded(profile, facts, jobs, keys, history, len(pool_rows), dict(sorted(decisions.items())), basis, ambiguous_examples)


def summarise(evaluations: list[dict[str, Any]], loaded: Loaded) -> list[str]:
    out: list[str] = []
    dist = Counter(e["eligibility"] for e in evaluations)
    out.append(f"distribution: eligible={dist.get('eligible', 0)} needs_review={dist.get('needs_review', 0)} ineligible={dist.get('ineligible', 0)}"
               f" | availability: {dict(Counter(e['posting_available'] for e in evaluations))} | owner_excluded: {sum(1 for e in evaluations if e['owner_excluded'])}")
    unresolved: Counter[str] = Counter()
    cand: Counter[str] = Counter()
    jobside: Counter[str] = Counter()
    actions: Counter[str] = Counter()
    for e in evaluations:
        for g in e["eligibility_reasons"]:
            if g["result"] != "pass":
                unresolved[f"{g['gate']} {g['name']} = {g['assessment']}"] += 1
                is_job = g["assessment"] == "not_specified" or g["gate"] not in CANDIDATE_GATES
                (jobside if is_job else cand)[f"{g['gate']}: {g['reason'][:90]}"] += 1
                if g["action"] and g["result"] == "unknown":
                    actions[f"[{'job' if is_job else 'candidate'}] {g['action'][:120]}"] += 1
        for item in e["skill_requirements"]["items"]:
            if not item["evidenced"]:
                cand[f"skill not evidenced in profile: {item['skill']}"] += 1
        if not e["skill_requirements"]["extracted"]:
            jobside["no reliable skill requirements extractable from the description"] += 1
        if e["score_title_only"]:
            jobside["JD: job description not available"] += 1
    out.append("most common unresolved gates: " + "; ".join(f"{k} ×{v}" for k, v in unresolved.most_common(8)))
    out.append("most common missing candidate evidence (not evidenced ≠ lacking): " + "; ".join(f"{k} ×{v}" for k, v in cand.most_common(10)))
    out.append("most common missing job information: " + "; ".join(f"{k} ×{v}" for k, v in jobside.most_common(6)))
    out.append("actions ranked by evaluations whose uncertainty they could resolve (collecting evidence does not by itself pass a gate; the check is re-run on the new evidence):")
    for k, v in actions.most_common(10):
        out.append(f"   {v:3d}  {k}")
    return out


def run(conn: Any, now: datetime, limit: int, json_prefixes: list[str]) -> tuple[list[str], list[dict[str, Any]]]:
    loaded = load(conn, limit)
    lines: list[str] = []
    lines.append(f"P3-B real-data UAT (READ-ONLY) — now={now.isoformat()} library={LIBRARY_VERSION} profile={loaded.profile.profile_id[:8]}… version={loaded.profile.profile_version} facts={len(loaded.facts)}")
    lines.append(f"sample pool: real Singapore-signal rows = {loaded.pool}; selected = {len(loaded.jobs)} (cap {limit}; order: internship-signal priority, then canonical_key)")
    lines.append("filter decisions (role classifier shared with G5; before the cap):")
    for k, v in loaded.decisions.items():
        lines.append(f"   {v:4d}  {k}")
    if loaded.ambiguous_examples:
        lines.append("excluded ambiguous rows (kept identifiable, not relabelled): " + " | ".join(loaded.ambiguous_examples))
    lines.append("provenance: jobs/job_sources (P2 scout), candidate_profiles latest version, evidence_facts (005/006 columns), prior_opportunities (004); posting windows/durations NOT parsed; availability = stored discovery status, not employer-confirmed")
    evaluations = []
    for j in loaded.jobs:
        ev = evaluate(j, loaded.profile, loaded.facts, loaded.history.get(j.id, []), DEFAULT_WEIGHTS, now)
        evaluations.append(ev)
        gates = " ".join(f"{g['gate']}={g['result'][0]}" for g in ev["eligibility_reasons"])
        cside = [g["gate"] for g in ev["eligibility_reasons"] if g["result"] != "pass" and g["gate"] in CANDIDATE_GATES and g["assessment"] != "not_specified"]
        jside = [g["gate"] + ("(not specified)" if g["assessment"] == "not_specified" else "") for g in ev["eligibility_reasons"]
                 if g["result"] != "pass" and (g["gate"] in JOB_GATES or g["assessment"] == "not_specified")]
        lines.append(f"{j.id[:8]}… key={loaded.keys[j.id][:40]:<40} {j.employer[:22]:<22} “{j.title[:48]}” [{loaded.selected_basis[j.id]}]")
        lines.append(f"     {ev['eligibility']:<12} avail={ev['posting_available']:<11} excluded={ev['owner_excluded']!s:<5} score={ev['score']!s:<6}{'(title-only) ' if ev['score_title_only'] else ' '}conf={ev['evidence_confidence']:<6} {gates}")
        sk = ev["skill_requirements"]["items"]
        lines.append(f"     candidate-side gaps: {cside or '-'} | job-side gaps: {jside or '-'} | skills grounded {len(sk)}, evidenced {sum(1 for i in sk if i['evidenced'])}")
        lines.append(f"     next: {ev['recommendation'][:150]}")
    lines.append("")
    lines.extend(summarise(evaluations, loaded))
    for ev in evaluations:
        if any(ev["job_id"].startswith(px) for px in json_prefixes):
            lines.append("\n--- full evaluation " + ev["job_id"][:8] + " ---")
            lines.append(to_json(ev))
    lines.append(f"\nsafeguards: read-only transaction (default_transaction_read_only=on); 0 rows written; 0 model calls; evaluations not persisted; {len(evaluations)} evaluation(s)")
    return lines, evaluations


def main(argv: list[str]) -> int:
    now = datetime.now(UTC).replace(microsecond=0)
    limit = 20
    json_prefixes: list[str] = []
    i = 0
    while i < len(argv):
        if argv[i] == "--now":
            now = datetime.fromisoformat(argv[i + 1]); i += 2
        elif argv[i] == "--limit":
            limit = min(int(argv[i + 1]), 20); i += 2
        elif argv[i] == "--json":
            json_prefixes = [a for a in argv[i + 1:] if not a.startswith("--")]; break
        else:
            i += 1
    v = _module("p2v_ro", "scripts/p2_hosted_validate.py")
    dsn = os.environ.get("INTERNPILOT_RO_DSN")
    if not dsn:
        env = v.load_env(ROOT / "agents/.env")
        dsn = v.encode_db_url(env["SUPABASE_DATABASE_URL"])
    with v.connect(dsn) as conn:
        lines, _ = run(conn, now, limit, json_prefixes)
    home = str(Path.home())
    for line in lines:
        print(line.replace(home, "/Users/<owner>"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
