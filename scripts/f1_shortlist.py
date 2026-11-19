#!/usr/bin/env python3
"""Fast-Track F1 — READ-ONLY shortlist of Singapore internships (owner GO-F1 BUILD 2026-11-01; RUN separately gated).

Inputs
  (a) database snapshot: every real (non-synthetic) Singapore-signal job of the owner that the shared role classifier
      does not mark as a non-internship and that is not closed/stale (internship AND ambiguous rows are kept, labelled);
  (b) owner-entered postings from a local, git-ignored JSON file (`private/manual_postings.json`), provenance
      "owner_entered_unverified"; nothing is fetched.
Both go through the existing P3-B engine (contract 1.3) with the latest profile, facts and history. Nothing is
persisted, no model is called, the hosted session is read-only (asserted by the shared adapter loader).

Ranking is deterministic DOMAIN RELEVANCE (title/description keywords for the owner's preferred domains; SWE/backend
flagged as possible owner exclusion, never excluded), then internship-signal strength, then stated-window alignment
with the INTENDED availability 2027-01-01..2027-06-30 (not recorded in the profile — shown as a separate check), then
canonical key. The fit score is displayed with its confidence and is NEVER used to rank or drop a row. Unknown gates
stay unknown; missing candidate evidence never excludes a row.

Usage
  python3 scripts/f1_shortlist.py --now 2026-11-01T00:00:00+00:00 [--manual private/manual_postings.json] \\
      [--out private/f1_shortlist_YYYYMMDD.md] [--limit 20]            # hosted, read-only (GO-F1 RUN)
  python3 scripts/f1_shortlist.py --fixture agents/src/internpilot/data/eligibility_fixtures/f1_demo.json --now … [--manual …]
                                                                        # local synthetic demo, no database
  python3 scripts/f1_shortlist.py --template > private/manual_postings.json   # print the input template
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import sys
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any, Literal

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
from internpilot.eligibility.evaluate import CONTRACT_VERSION, LIBRARY_VERSION
from internpilot.eligibility.posting import parse_duration, parse_window
from internpilot.eligibility.roles import classify_role

F1_VERSION = "f1-0.1.0"
INTENDED_START, INTENDED_END = date(2027, 1, 1), date(2027, 6, 30)  # owner-stated intended availability (not in profile)
MAX_MANUAL = 25
MAX_DESCRIPTION = 20000
PROVENANCE_DB = "database_snapshot_not_live_verified"
PROVENANCE_MANUAL = "owner_entered_unverified"
PROVENANCE_VERIFIED = "source_verified"  # only with an explicit verification step: date + evidence recorded by the owner

# Deterministic domain relevance. Each domain: (weight, title patterns, description patterns). Title hits count fully,
# description hits count a third. Order of domains is the tie-break order.
DOMAINS: tuple[tuple[str, float, tuple[str, ...], tuple[str, ...]], ...] = (
    ("Business AI / AI solutions", 3.0, (r"\bai\b", r"\bartificial intelligence\b", r"\bgen(?:erative)?\s*ai\b", r"\bllm\b", r"\bagentic\b", r"\bmachine learning\b", r"\bml\b", r"\bautomation\b"),
     (r"\bai\b", r"\bgenerative ai\b", r"\bllms?\b", r"\bagentic\b", r"\bmachine learning\b", r"\bautomation\b")),
    ("Data / business analytics", 3.0, (r"\bdata\b", r"\banalyst\b", r"\banalytics\b", r"\bbusiness intelligence\b", r"\bbi\b", r"\binsights?\b"),
     (r"\bsql\b", r"\bdashboards?\b", r"\bdata analysis\b", r"\banalytics\b", r"\btableau\b", r"\bpower bi\b")),
    ("Fintech / payments", 2.5, (r"\bfintech\b", r"\bpayments?\b", r"\bfinancial\b", r"\bfinance\b", r"\btreasury\b", r"\brisk\b"), (r"\bpayments?\b", r"\bfintech\b", r"\bfinancial data\b")),
    ("Growth / marketing", 2.5, (r"\bgrowth\b", r"\bmarketing\b", r"\bcrm\b", r"\blifecycle\b", r"\bperformance marketing\b"), (r"\bgrowth\b", r"\bcampaigns?\b", r"\bfunnel\b", r"\bacquisition\b")),
    ("Strategy / consulting", 2.5, (r"\bstrategy\b", r"\bstrategic\b", r"\bconsult\w*\b", r"\btransformation\b", r"\bbusiness development\b"), (r"\bstrategy\b", r"\bmarket research\b", r"\bbusiness case\b")),
    ("Product", 2.5, (r"\bproduct\b", r"\bprogram(?:me)? manag\w+\b", r"\bproduct operations\b"), (r"\broadmap\b", r"\bproduct requirements?\b", r"\buser research\b")),
    ("Operations / technical operations", 1.5, (r"\boperations?\b", r"\btechops\b", r"\breliability\b"), (r"\boperations\b", r"\bprocess\b")),
    ("Software engineering (possible owner exclusion)", 1.0, (r"\bsoftware engineer\w*\b", r"\bbackend\b", r"\bback-end\b", r"\bfull[- ]?stack\b", r"\bdeveloper\b"), ()),
)
GENERIC_INTERN = re.compile(r"\b(intern(?:ship)?|internships?)\b", re.IGNORECASE)
DEADLINE = re.compile(r"\b(?:application(?:s)?\s+(?:deadline|close[sd]?|due)|apply\s+by|deadline|closing\s+date)\b[^.\n]{0,40}?"
                      r"(\d{1,2}(?:st|nd|rd|th)?\s+(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s+20\d{2}|"
                      r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s+\d{1,2}(?:st|nd|rd|th)?,?\s+20\d{2}|20\d{2}-\d{2}-\d{2})", re.IGNORECASE)
ROLLING = re.compile(r"\b(rolling\s+basis|applications?\s+(?:are\s+)?reviewed\s+on\s+a\s+rolling)\b", re.IGNORECASE)

TEMPLATE_PLACEHOLDER = "Paste the posting text here."
TEMPLATE: dict[str, Any] = {
    "_instructions": [
        "Owner-entered postings (provenance: owner_entered_unverified). Copy the posting text yourself; nothing is fetched.",
        "Keep this file under private/ (git-ignored). Never put personal identifiers in it. ≤ 25 entries.",
        "Required: employer, title, url (https://…), location. Optional: description_text (the posting text you copied),",
        "deadline (YYYY-MM-DD or the posting's words), posting_start / posting_end (YYYY-MM-DD) ONLY if the posting states them,",
        "duration_months ONLY if stated, verified_on (YYYY-MM-DD) + verified_evidence (what you saw) to mark it source_verified.",
    ],
    "postings": [
        {"ref": "M1", "employer": "Example Pte Ltd", "title": "AI Solutions Intern (Jan–Jun 2027)", "url": "https://careers.example.com/jobs/123", "location": "Singapore",
         "description_text": TEMPLATE_PLACEHOLDER, "deadline": "", "posting_start": "", "posting_end": "", "duration_months": None, "verified_on": "", "verified_evidence": ""},
    ],
}


@dataclass(frozen=True)
class Source:
    """One shortlist input with its provenance (db snapshot or owner-entered)."""
    job: Job
    key: str  # canonical key (db) or "manual:<ref>"
    provenance: str
    url: str | None
    deadline_stated: str | None  # from the manual file only (owner-entered)
    verified_on: str | None = None
    verified_evidence_present: bool = False
    stored_internship_type: str = "unknown"


@dataclass
class Row:
    rank: int
    source: Source
    domain: str
    relevance: float
    relevance_rationale: str
    role_kind: str
    role_basis: str
    evaluation: dict[str, Any]
    window_check: str
    deadline: str
    duplicate: str
    merged: list[Source] = field(default_factory=list)


def _module(name: str, rel: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    assert spec is not None and spec.loader is not None
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m


def _norm(s: str | None) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", (s or "").lower())).strip()


# ---- manual postings -----------------------------------------------------------------------------------------------

def _date(s: Any, field_name: str, ref: str, problems: list[str]) -> date | None:
    if s in (None, ""):
        return None
    if not isinstance(s, str) or not re.fullmatch(r"20\d{2}-\d{2}-\d{2}", s):
        problems.append(f"{ref}: {field_name} must be YYYY-MM-DD")
        return None
    try:
        return date.fromisoformat(s)
    except ValueError:
        problems.append(f"{ref}: {field_name} is not a valid date")
        return None


def load_manual(path: Path | None, now: datetime) -> tuple[list[Source], list[str]]:
    """Validate and load owner-entered postings. Malformed entries are REJECTED with a reason, never guessed."""
    if path is None:
        return [], []
    if not path.exists():
        return [], [f"manual file not found: {path.name}"]
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return [], [f"manual file unreadable: {type(e).__name__}"]
    postings = raw.get("postings") if isinstance(raw, dict) else None
    if not isinstance(postings, list):
        return [], ["manual file must be an object with a 'postings' list"]
    if len(postings) > MAX_MANUAL:
        return [], [f"manual file has {len(postings)} postings; the limit is {MAX_MANUAL}"]
    out: list[Source] = []
    problems: list[str] = []
    seen_refs: set[str] = set()
    for i, p in enumerate(postings):
        ref = str(p.get("ref") or f"M{i + 1}") if isinstance(p, dict) else f"M{i + 1}"
        if not isinstance(p, dict):
            problems.append(f"{ref}: not an object")
            continue
        if ref in seen_refs:
            problems.append(f"{ref}: duplicate ref")
            continue
        seen_refs.add(ref)
        missing = [k for k in ("employer", "title", "url", "location") if not isinstance(p.get(k), str) or not p[k].strip()]
        if missing:
            problems.append(f"{ref}: missing {', '.join(missing)}")
            continue
        url = p["url"].strip()
        if not url.startswith("https://"):
            problems.append(f"{ref}: url must start with https://")
            continue
        desc = p.get("description_text") or None
        if desc is not None and (not isinstance(desc, str) or len(desc) > MAX_DESCRIPTION):
            problems.append(f"{ref}: description_text must be a string of ≤ {MAX_DESCRIPTION} chars")
            continue
        if desc and desc.strip() == TEMPLATE_PLACEHOLDER:
            desc = None  # the template placeholder is not a description
        start, end = _date(p.get("posting_start"), "posting_start", ref, problems), _date(p.get("posting_end"), "posting_end", ref, problems)
        dur = p.get("duration_months")
        if dur not in (None, "") and not (isinstance(dur, int) and 1 <= dur <= 24):
            problems.append(f"{ref}: duration_months must be an integer 1–24")
            dur = None
        verified_on = _date(p.get("verified_on"), "verified_on", ref, problems)
        evidence = bool((p.get("verified_evidence") or "").strip()) if isinstance(p.get("verified_evidence"), str) else False
        if verified_on and not evidence:
            problems.append(f"{ref}: verified_on needs verified_evidence (what you saw); treated as unverified")
            verified_on = None
        prov = PROVENANCE_VERIFIED if verified_on and evidence else PROVENANCE_MANUAL
        loc = p["location"].strip()
        signal: Literal["singapore", "unknown"] = "singapore" if "singapore" in loc.lower() else "unknown"
        job = Job(f"manual-{ref}", p["employer"].strip(), p["title"].strip(), "unverified", "unknown", loc, signal, desc, now, None,
                  start, end, int(dur) if isinstance(dur, int) else None)
        raw_deadline = p.get("deadline")
        deadline = raw_deadline.strip() if isinstance(raw_deadline, str) and raw_deadline.strip() else None
        out.append(Source(job, f"manual:{ref}", prov, url, deadline, verified_on.isoformat() if verified_on else None, evidence, "unknown"))
    return out, problems


# ---- relevance, window, deadline, duplicates ---------------------------------------------------------------------------

def relevance(title: str, description: str | None) -> tuple[str, float, str]:
    """(top domain, score, rationale). Deterministic: title hits weigh 1, description hits 1/3 (capped at 2 per domain)."""
    t, d = title.lower(), (description or "").lower()
    best: tuple[str, float, str] = ("Unclassified", 0.0, "no preferred-domain keyword in the title or description")
    for name, weight, tpats, dpats in DOMAINS:
        th = [p for p in tpats if re.search(p, t)]
        dh = [p for p in dpats if re.search(p, d)]
        score = weight * (len(th) + min(len(dh), 2) / 3)
        if score > best[1]:
            why = ", ".join(f"title:{_label(p)}" for p in th) + (", " if th and dh else "") + ", ".join(f"jd:{_label(p)}" for p in dh[:2])
            best = (name, round(score, 2), why)
    return best


def _label(pattern: str) -> str:
    """Readable keyword for a relevance pattern (regex syntax removed)."""
    s = pattern.replace("\\b", "").replace("\\w*", "").replace("\\s*", " ").replace("[- ]?", "-").replace("(?:erative)", "").replace("(?:s)", "").replace("(?:me)", "").replace("\\w+", "")
    return re.sub(r"[()?]", "", s).strip()


def window_check(job: Job) -> str:
    """Stated internship window vs the INTENDED availability (not recorded in the profile). Never a gate result."""
    if job.posting_start and job.posting_end:
        s, e = job.posting_start, job.posting_end
        src = "structured"
    else:
        w = parse_window(job.description_text)
        if w.status != "stated" or not w.start:
            dur = parse_duration(job.description_text)
            dtxt = ""
            if dur.status == "stated" and dur.min_weeks is not None:
                dtxt = f"; duration stated {dur.min_weeks:g} weeks" if dur.max_weeks == dur.min_weeks else f"; duration stated {dur.min_weeks:g}–{dur.max_weeks if dur.max_weeks is not None else 'open'} weeks"
            return f"window not stated by the posting ({w.status}){dtxt}"
        s = date(w.start[0], w.start[1], 1)
        e = date(w.end[0], w.end[1], 28) if w.end else None
        src = "description (month granularity)"
        if e is None:
            return f"start stated {w.start[0]}-{w.start[1]:02d} ({src}); end not stated"
    if e < INTENDED_START or s > INTENDED_END:
        return f"stated {s}..{e} ({src}) lies OUTSIDE the intended Jan–Jun 2027 window"
    if s >= INTENDED_START and e <= INTENDED_END:
        return f"stated {s}..{e} ({src}) inside the intended Jan–Jun 2027 window"
    return f"stated {s}..{e} ({src}) partly overlaps the intended Jan–Jun 2027 window"


def deadline_text(src: Source) -> str:
    if src.deadline_stated:
        return f"owner-entered: {src.deadline_stated[:40]}"
    d = src.job.description_text or ""
    m = DEADLINE.search(d)
    if m:
        return f"posting states: {m.group(1).strip()[:30]} (deterministic extraction — confirm on the source)"
    if ROLLING.search(d):
        return "posting states: rolling basis"
    return "not stated"


def duplicate_text(flags: list[PriorHistoryFlag]) -> str:
    """Historical tracking rows are not confirmed applications. Only 'submitted' with evidence counts as submitted."""
    if not flags:
        return "none"
    parts = []
    for f in flags:
        if f.submission_state == "submitted":
            label = "confirmed submitted (history evidence)"
        elif f.research_stage == "cv_drafted":
            label = "previously tracked — CV drafted, submission unknown (possibly applied)"
        else:
            label = "previously tracked — researched only, not a submission"
        parts.append(f"{f.source_ref} ({f.match_level}): {label}")
    return "; ".join(parts) + " — never suppressed automatically"


def _dedup_key(job: Job, url: str | None) -> tuple[str, str]:
    return (_norm(job.employer), _norm(re.sub(r"\(.*?\)", " ", job.title)))


def merge_duplicates(sources: list[Source]) -> list[tuple[Source, list[Source]]]:
    """Same employer + title (normalised) across inputs → one row. Database provenance wins as the primary (it has the
    stored text and key); the merged source's provenance and URL are kept and listed. Nothing is dropped silently."""
    groups: dict[tuple[str, str], list[Source]] = {}
    for s in sources:
        groups.setdefault(_dedup_key(s.job, s.url), []).append(s)
    out = []
    for members in groups.values():
        members.sort(key=lambda s: (0 if s.provenance == PROVENANCE_DB else 1, s.key))
        out.append((members[0], members[1:]))
    return out


# ---- shortlist ----------------------------------------------------------------------------------------------------

def _hist_flags(src: Source, hist_rows: list[tuple[Any, ...]], ad: Any) -> list[PriorHistoryFlag]:
    if src.provenance == PROVENANCE_DB:
        return list(ad.history_flags(src.job, src.key, hist_rows))
    flags: list[PriorHistoryFlag] = []
    for sref, emp_n, title_n, _ckey, url_n, sub, stage in hist_rows:  # manual rows: match on URL or employer+title words
        if url_n and src.url and _norm(url_n) == _norm(src.url):
            flags.append(PriorHistoryFlag(sref, "exact", sub, stage))
        elif emp_n and emp_n == _norm(src.job.employer) and set(_norm(title_n).split()) & set(_norm(src.job.title).split()):
            flags.append(PriorHistoryFlag(sref, "probable", sub, stage))
    return flags


def shortlist(profile: ProfileSnapshot, facts: list[Fact], sources: list[Source], hist_rows: list[tuple[Any, ...]], now: datetime, limit: int, ad: Any) -> tuple[list[Row], dict[str, int]]:
    decisions: dict[str, int] = {}
    kept: list[tuple[Source, list[Source]]] = []
    for primary, merged in merge_duplicates(sources):
        job = primary.job
        sig = classify_role(job.title, job.description_text, primary.stored_internship_type)
        if job.status in ("closed", "stale"):
            decisions[f"excluded: posting {job.status} in the snapshot"] = decisions.get(f"excluded: posting {job.status} in the snapshot", 0) + 1
        elif sig.kind == "non_internship":
            decisions["excluded: non-internship (role classifier)"] = decisions.get("excluded: non-internship (role classifier)", 0) + 1
        else:
            decisions[f"kept: {sig.kind}"] = decisions.get(f"kept: {sig.kind}", 0) + 1
            kept.append((primary, merged))
    rows: list[Row] = []
    for primary, merged in kept:
        job = primary.job
        sig = classify_role(job.title, job.description_text, primary.stored_internship_type)
        flags = _hist_flags(primary, hist_rows, ad)
        ev = evaluate(job, profile, facts, flags, DEFAULT_WEIGHTS, now)
        dom, score, why = relevance(job.title, job.description_text)
        wc = window_check(job)
        dl = deadline_text(primary)
        if dl == "not stated":
            dl = next((deadline_text(m) for m in merged if deadline_text(m) != "not stated"), dl)
        rows.append(Row(0, primary, dom, score, why, sig.kind, sig.basis, ev, wc, dl, duplicate_text(flags), merged))
    align = {"inside": 0, "partly": 1, "not stated": 2, "start stated": 2, "OUTSIDE": 3}

    def _align(r: Row) -> int:
        return next((v for k, v in align.items() if k in r.window_check), 2)

    rows.sort(key=lambda r: (-r.relevance, 0 if r.role_kind == "internship" else 1, _align(r), r.source.key))
    rows = rows[:limit]
    for i, r in enumerate(rows, 1):
        r.rank = i
    return rows, decisions


# ---- report -------------------------------------------------------------------------------------------------------

def _gate_summary(ev: dict[str, Any]) -> tuple[str, str]:
    cand = [g for g in ev["evidence_gaps"] if g.get("side") == "candidate" and g.get("gate") in ("G1", "G2", "G3", "G4", "G8")]
    jobside = [g for g in ev["evidence_gaps"] if g.get("side") == "job" and g.get("gate") in ("G1", "G2", "G3", "G4", "G5", "G6", "G7", "G9")]
    c = "; ".join(f"{g['gate']} {g['kind']}" for g in cand) or "none open"
    j = "; ".join(f"{g['gate']} {g['kind']}" for g in jobside) or "none open"
    return c, j


def report(rows: list[Row], decisions: dict[str, int], problems: list[str], profile: ProfileSnapshot, now: datetime, n_db: int, n_manual: int) -> str:
    L = [f"# F1 shortlist — {now.isoformat()} — engine {LIBRARY_VERSION} / contract {CONTRACT_VERSION} / {F1_VERSION} — profile v{profile.profile_version}",
         "", ("Read-only. Nothing persisted, no model, nothing fetched. Provenance: `database_snapshot_not_live_verified` = seen in the last listing scan, "
              "NOT confirmed open; `owner_entered_unverified` = typed by the owner, unverified; `source_verified` = owner recorded a verification date + evidence."),
         ("Ranking = deterministic domain relevance → internship signal → stated-window alignment with the INTENDED availability 2027-01-01..2027-06-30 "
          "(not recorded in the profile; G4 stays candidate-unknown until E5 is saved) → key. The fit score is shown but never used to rank or drop a row. "
          "Unknown gates are unknown, not passes; missing candidate evidence never excludes a row."),
         "", f"inputs: database rows {n_db}, owner-entered {n_manual}; decisions: " + ", ".join(f"{k}={v}" for k, v in sorted(decisions.items())) + f"; shown {len(rows)}"]
    if problems:
        L += ["", "**Rejected owner-entered entries (fix and re-run):** " + " | ".join(problems)]
    for r in rows:
        ev = r.evaluation
        c, j = _gate_summary(ev)
        ex = ev["owner_exclusion"]
        L += ["", f"## {r.rank}. {r.source.job.employer} — {r.source.job.title}",
              f"- location: {r.source.job.location or 'not stated'} · domain: {r.domain} · relevance {r.relevance:g} ({r.relevance_rationale})",
              f"- role type: {r.role_kind} ({r.role_basis})",
              f"- provenance: {r.source.provenance}" + (f" (verified {r.source.verified_on})" if r.source.verified_on else "") + f" · key `{r.source.key}`"
              + (" · merged with " + ", ".join(f"`{m.key}` ({m.provenance}{', verified ' + m.verified_on if m.verified_on else ''})" for m in r.merged) if r.merged else ""),
              f"- url: {r.source.url or '(db row: open /jobs/<id> for the original link)'}" + ("".join(f" · also {m.url}" for m in r.merged if m.url and m.url != r.source.url)),
              f"- dates: {r.window_check} · deadline: {r.deadline}",
              f"- eligibility {ev['eligibility']} — candidate-side open: {c} — posting-side open: {j}",
              f"- posting availability: {ev['posting_available']} (listing snapshot, not employer-confirmed)",
              f"- owner exclusion: {ex['status']}" + (f" ({ex['matched']})" if ex.get("matched") else ""),
              f"- fit {ev['score'] if ev['score'] is not None else 'n/a'}/100, evidence confidence {ev['evidence_confidence']} ({ev['evidence_confidence_reason']}) — informational only",
              "- skills: " + (", ".join(f"{i['skill']} ({i['level']}, {'evidenced' if i['evidenced'] else 'not evidenced'})" for i in ev["skill_requirements"]["items"][:8]) or "none extracted"),
              f"- prior history: {r.duplicate}",
              "- next verification: open the source URL, confirm the posting is still accepting applications, note dates/deadline, then record verified_on + verified_evidence in the manual file"]
    L += ["", f"shortlist_sha256: {hashlib.sha256(json.dumps([[r.source.key, r.rank, r.relevance, r.evaluation['evaluation_sha256']] for r in rows]).encode()).hexdigest()[:16]}…"]
    return "\n".join(L) + "\n"


def sanitized_summary(rows: list[Row], decisions: dict[str, int], problems: list[str], n_db: int, n_manual: int) -> str:
    """Evidence-safe summary: counts, ranks, employers, titles, provenance, eligibility — no JD text, no URLs, no fact text."""
    L = [f"# F1 shortlist summary (sanitised) — {F1_VERSION}", f"inputs: db={n_db} manual={n_manual} shown={len(rows)} rejected_manual={len(problems)}",
         "decisions: " + ", ".join(f"{k}={v}" for k, v in sorted(decisions.items()))]
    for r in rows:
        ev = r.evaluation
        L.append(f"{r.rank:>2}. {r.source.job.employer[:30]} | {r.source.job.title[:50]} | {r.domain} {r.relevance:g} | {r.role_kind} | {r.source.provenance} | "
                 f"{ev['eligibility']} | excl {ev['owner_exclusion']['status']} | fit {ev['score']} ({ev['evidence_confidence']}) | {r.window_check[:40]}")
    return "\n".join(L) + "\n"


# ---- loaders --------------------------------------------------------------------------------------------------------

DB_POOL_SQL = """
select j.id, j.employer, j.title, j.status, j.internship_type, j.location, j.description_text, j.last_seen_at, j.last_verified_at,
       coalesce(j.raw_metadata->>'location_signal', 'unknown'), j.canonical_key, j.original_url
from public.jobs j join public.job_sources s on s.id = j.source_id and s.owner_id = j.owner_id
where j.owner_id = %(owner)s and s.provider <> 'fixture' and not coalesce((j.raw_metadata->>'synthetic')::boolean, false)
  and coalesce(j.raw_metadata->>'location_signal', '') = 'singapore'
order by j.canonical_key
"""


def db_sources(rows: list[tuple[Any, ...]]) -> list[Source]:
    out = []
    for r in rows:
        job = Job(str(r[0]), r[1], r[2], r[3], r[4], r[5], r[9], r[6], r[7], r[8])
        url = r[11] if isinstance(r[11], str) and r[11].startswith("https://") else None
        out.append(Source(job, r[10], PROVENANCE_DB, url, None, None, False, r[4]))
    return out


def load_fixture(path: Path) -> tuple[ProfileSnapshot, list[Fact], list[Source], list[tuple[Any, ...]]]:
    """Synthetic fixture (same profile/facts format as p3b_dry_evaluate; jobs carry provenance fields)."""
    dry = _module("p3b_dry_evaluate_f1", "scripts/p3b_dry_evaluate.py")
    raw = json.loads(path.read_text())
    _now, profile, facts, _hist, _jobs = dry.load(path)
    rows = []
    for j in raw["jobs"]:
        rows.append((j["id"], j["employer"], j["title"], j.get("status", "unverified"), j.get("internship_type", "unknown"), j.get("location"), j.get("description_text"),
                     datetime.fromisoformat(j["last_seen_at"]) if j.get("last_seen_at") else None, None, j.get("location_signal", "unknown"), j.get("canonical_key", f"fixture:{j['id']}"), j.get("original_url")))
    hist = [tuple(h.get(k) for k in ("source_ref", "employer_normalized", "title_normalized", "canonical_key", "posting_url_normalized", "submission_state", "research_stage")) for h in raw.get("history_rows", [])]
    return profile, facts, db_sources(rows), hist


PRIVATE_DIR = ROOT / "private"  # the repository's git-ignored private directory — the ONLY place a full report may be written


def safe_out_path(arg: str) -> Path:
    """Fail closed: the resolved (symlinks followed) output path must lie inside the repository's own `private/`.
    A path segment merely named "private" elsewhere (e.g. macOS /private/var/…) is NOT enough; `..` traversal and
    symlinks that escape are refused; the file name must be a plain .md/.txt name."""
    raw = Path(arg)
    candidate = raw if raw.is_absolute() else ROOT / raw
    try:
        root = PRIVATE_DIR.resolve(strict=True)
        parent = candidate.parent.resolve(strict=True)
    except (OSError, RuntimeError):
        raise SystemExit("REFUSED: --out must be an existing directory inside the repository's private/ (git-ignored)") from None
    if root != parent and root not in parent.parents:
        raise SystemExit(f"REFUSED: --out must be under the repository's private/ directory (resolved target is outside it): {ROOT.name}/private/…")
    if candidate.name != candidate.name.strip() or not re.fullmatch(r"[A-Za-z0-9._-]+\.(md|txt)", candidate.name) or candidate.is_symlink():
        raise SystemExit("REFUSED: --out file name must be a plain name ending in .md or .txt and not a symlink")
    return parent / candidate.name


def main(argv: list[str]) -> int:
    if "--template" in argv:
        print(json.dumps(TEMPLATE, indent=2, ensure_ascii=False))
        return 0
    opts: dict[str, str] = {}
    i = 0
    while i < len(argv):
        if argv[i].startswith("--") and i + 1 < len(argv) and not argv[i + 1].startswith("--"):
            opts[argv[i]] = argv[i + 1]
            i += 2
        else:
            raise SystemExit(f"REFUSED: unknown or incomplete argument {argv[i]}")
    if "--now" not in opts:
        raise SystemExit("REFUSED: --now is required (pinned, timezone-aware ISO timestamp)")
    now = datetime.fromisoformat(opts["--now"])
    if now.tzinfo is None:
        now = now.replace(tzinfo=UTC)
    limit = int(opts.get("--limit", "20"))
    if not 1 <= limit <= 20:
        raise SystemExit("REFUSED: --limit must be 1–20")
    manual_path = Path(opts["--manual"]) if "--manual" in opts else None
    out_path = safe_out_path(opts["--out"]) if "--out" in opts else None  # validated BEFORE any read, fixture or hosted
    ad = _module("p3b_ro_adapter_f1", "scripts/p3b_hosted_readonly_uat.py")
    if "--fixture" in opts:
        profile, facts, sources, hist = load_fixture(Path(opts["--fixture"]))
    else:
        v = ad._module("p2v_ro_f1", "scripts/p2_hosted_validate.py")
        dsn = os.environ.get("INTERNPILOT_RO_DSN")
        if not dsn:
            env = v.load_env(ROOT / "agents/.env")
            dsn = v.encode_db_url(env["SUPABASE_DATABASE_URL"])
        with v.connect(dsn) as conn:
            profile, facts, owner = ad.load_profile_facts(conn)  # sets + asserts read-only before any query
            sources = db_sources(conn.execute(DB_POOL_SQL, {"owner": owner}).fetchall())
            hist = ad.load_history(conn, owner)
    manual, problems = load_manual(manual_path, now)
    rows, decisions = shortlist(profile, facts, sources + manual, hist, now, limit, ad)
    text = report(rows, decisions, problems, profile, now, len(sources), len(manual))
    home = str(Path.home())
    if out_path is not None:
        out_path.write_text(text.replace(home, "/Users/<owner>"), encoding="utf-8")
        print(sanitized_summary(rows, decisions, problems, len(sources), len(manual)).replace(home, "/Users/<owner>"))
        print(f"full report written to private/{out_path.name} (private, not for commit)")
    else:
        print(text.replace(home, "/Users/<owner>"))
    print("safeguards: read-only; 0 rows written; 0 model calls; 0 fetches; evaluations not persisted")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
