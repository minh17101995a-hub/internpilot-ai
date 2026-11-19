#!/usr/bin/env python3
"""P3-B detailed explanation review — READ-ONLY, bounded to named jobs (owner authorisation 2026-10-30).

Resolves each given job-id PREFIX to exactly one owner-scoped, non-synthetic job (refuses zero or ambiguous matches),
checks the pinned profile version and contract version, evaluates ONLY those jobs with the local P3-B engine, and prints
for each: the full job_evaluation JSON (bounded job excerpts only; the engine itself emits no claim text, no checklist
notes and no imported profile text — D7) and a skill-extraction diagnostic (description shape, statement pieces, and
every vocabulary skill mentioned in the text with the level or non-requirement reason the engine assigned, with
≤ 120-char excerpts). A final privacy self-check refuses to print if any fact claim, checklist note or URL would appear.
Contains no INSERT/UPDATE/DELETE/COPY/CALL; the session is set read-only before any query.

Usage:  python3 scripts/p3b_hosted_readonly_review.py --now 2026-10-28T16:00:00+00:00 --expect-profile-version 4 \\
            --ids d7a1bcd1 5e17b52a 93f77d25 5f6f071b
"""

from __future__ import annotations

import importlib.util
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "agents" / "src"))

from internpilot.eligibility import DEFAULT_WEIGHTS, Job, evaluate
from internpilot.eligibility.evaluate import CONTRACT_VERSION, LIBRARY_VERSION, to_json
from internpilot.eligibility.skills import (
    BOILERPLATE,
    VOCABULARY,
    _all_mentions,
    mention_level,
    split_pieces,
)

MAX_IDS = 5
EXPECTED_CONTRACT = "1.3"
JOB_SQL = """
select j.id, j.employer, j.title, j.status, j.internship_type, j.location, j.description_text, j.last_seen_at, j.last_verified_at,
       coalesce(j.raw_metadata->>'location_signal', 'unknown'), j.canonical_key
from public.jobs j join public.job_sources s on s.id = j.source_id and s.owner_id = j.owner_id
where j.owner_id = %s and s.provider <> 'fixture' and not coalesce((j.raw_metadata->>'synthetic')::boolean, false)
  and j.id::text like %s
"""


def _adapter() -> Any:
    spec = importlib.util.spec_from_file_location("p3b_ro_adapter", ROOT / "scripts" / "p3b_hosted_readonly_uat.py")
    m = importlib.util.module_from_spec(spec)
    sys.modules["p3b_ro_adapter"] = m
    spec.loader.exec_module(m)  # type: ignore[union-attr]
    return m


def classify_pieces(description: str) -> list[tuple[str, str]]:
    """(kind, piece) for every piece, mirroring skills._statements: too_short / boilerplate / statement."""
    out: list[tuple[str, str]] = []
    for s in split_pieces(description):
        out.append(("too_short" if len(s) < 8 else "boilerplate" if BOILERPLATE.search(s) else "statement", s))
    return out


def diagnose(job: Job, extracted: dict[str, str]) -> list[str]:
    d = job.description_text or ""
    n_sent = len(re.findall(r"[.!?;](?:\s|$)", d))
    n_bullets = len(re.findall(r"(?m)^\s*[•\-–*]\s", d))
    lines = [f"  description: {len(d)} chars, {d.count(chr(10))} line breaks, {n_sent} sentence ends, {n_bullets} bullet lines"]
    pieces = classify_pieces(d) if d else []
    counts: dict[str, int] = {}
    for kind, _ in pieces:
        counts[kind] = counts.get(kind, 0) + 1
    lines.append("  statement pieces: " + (", ".join(f"{k}={v}" for k, v in sorted(counts.items())) or "none"))
    lines.append(f"  longest piece: {max((len(p) for _, p in pieces), default=0)} chars (a very long piece usually means list items were not split)")
    mentions: list[str] = []
    for skill, aliases in VOCABULARY.items():
        for kind, piece in pieces:
            if kind != "statement":
                continue
            for m in _all_mentions(piece, aliases):
                level, why = mention_level(piece, m.start())
                a, b = max(0, m.start() - 50), m.end() + 50
                status = f"extracted as {extracted[skill]}" if skill in extracted else "not extracted"
                mentions.append(f"    - {skill}: {level or 'context'} ({why}) → {status} | “{piece[a:b].strip()[:120]}”")
                break
            else:
                continue
            break
    not_extracted = sum(1 for x in mentions if x.split("→ ")[1].startswith("not extracted"))
    lines.append(f"  vocabulary skills mentioned: {len(mentions)} (extracted {len(mentions) - not_extracted}, not extracted {not_extracted}; first mention shown)")
    lines.extend(mentions)
    return lines


JD_WINDOW = 200  # no 200-character run of any job description may appear in the output (no full JDs)
MAX_EXCERPT = 400  # every job-text excerpt field is bounded at the source; anything longer is refused
EXCERPT_KEYS = ("excerpt", "posting_excerpt", "excerpts")


def _strings(o: Any) -> list[tuple[str, str]]:
    """(key, value) for every string in a JSON-like object."""
    out: list[tuple[str, str]] = []
    stack: list[tuple[str, Any]] = [("", o)]
    while stack:
        k, v = stack.pop()
        if isinstance(v, dict):
            stack += list(v.items())
        elif isinstance(v, list):
            stack += [(k, x) for x in v]
        elif isinstance(v, str):
            out.append((k, v))
    return out


def privacy_check(lines: list[str], secrets: list[str], descriptions: list[str] | None = None, evaluations: list[dict[str, Any]] | None = None) -> None:
    """Refuse to print when a fact claim, checklist note, URL, an over-long job excerpt or a long run of a job
    description would appear (defence in depth; the engine emits none of these)."""
    text = "\n".join(lines)
    if re.search(r"https?://", text):
        raise SystemExit("REFUSED: output would contain a URL")
    for s in secrets:
        s = (s or "").strip()
        if len(s) >= 12 and (s in text or s[:40] in text):
            raise SystemExit("REFUSED: output would contain private profile text (claim or note)")
    values = [v for ev in evaluations or [] for v in _strings(ev)]
    for k, v in values:
        if k in EXCERPT_KEYS and len(v) > MAX_EXCERPT:
            raise SystemExit(f"REFUSED: a job excerpt field ({k}) exceeds {MAX_EXCERPT} characters")
    norm = " ".join((text + "\n" + "\n".join(v for _, v in values)).split())
    for d in descriptions or []:
        dn = " ".join(d.split())
        for i in range(0, max(1, len(dn) - JD_WINDOW + 1), JD_WINDOW // 2):
            w = dn[i:i + JD_WINDOW]
            if len(w) == JD_WINDOW and w in norm:
                raise SystemExit(f"REFUSED: output would contain a {JD_WINDOW}+ character run of a job description")


def review(conn: Any, now: datetime, prefixes: list[str], expect_version: int) -> tuple[list[str], list[dict[str, Any]]]:
    if not 1 <= len(prefixes) <= MAX_IDS:
        raise SystemExit(f"REFUSED: give 1–{MAX_IDS} job-id prefixes")
    if any(not re.fullmatch(r"[0-9a-f][0-9a-f-]{7,35}", p) for p in prefixes):
        raise SystemExit("REFUSED: prefixes must be 8–36 lowercase hex/uuid characters")
    if CONTRACT_VERSION != EXPECTED_CONTRACT:
        raise SystemExit(f"REFUSED: engine contract {CONTRACT_VERSION}, expected {EXPECTED_CONTRACT}")
    ad = _adapter()
    loaded_profile, loaded_facts, owner = ad.load_profile_facts(conn)
    if loaded_profile.profile_version != expect_version:
        raise SystemExit(f"REFUSED: latest profile version is {loaded_profile.profile_version}, expected {expect_version}")
    jobs: list[tuple[Job, str]] = []
    for p in prefixes:
        rows = conn.execute(JOB_SQL, (owner, p + "%")).fetchall()
        if len(rows) != 1:
            raise SystemExit(f"REFUSED: prefix {p} matches {len(rows)} owner-scoped real jobs (need exactly 1)")
        r = rows[0]
        jobs.append((Job(str(r[0]), r[1], r[2], r[3], r[4], r[5], r[9], r[6], r[7], r[8]), r[10]))
    hist = ad.load_history(conn, owner)
    header = (f"P3-B detailed explanation review (READ-ONLY) — now={now.isoformat()} library={LIBRARY_VERSION} contract={CONTRACT_VERSION} "
              f"profile={loaded_profile.profile_id[:8]}… version={loaded_profile.profile_version} facts={len(loaded_facts)} jobs={len(jobs)}")
    lines = [header]
    evaluations = []
    for job, key in jobs:
        ev = evaluate(job, loaded_profile, loaded_facts, ad.history_flags(job, key, hist), DEFAULT_WEIGHTS, now)
        evaluations.append(ev)
        lines.append(f"\n=== {job.id} (prefix {job.id[:8]}) key={key[:60]} · {job.employer[:30]} · “{job.title[:60]}”")
        lines.append("--- skill-extraction diagnostic ---")
        lines.extend(diagnose(job, {i["skill"]: i["level"] for i in ev["skill_requirements"]["items"]}))
        lines.append(f"--- full evaluation (contract {CONTRACT_VERSION}) ---")
        lines.append(to_json(ev))
    secrets = [f.claim for f in loaded_facts] + [it.note or "" for it in loaded_profile.checklist.values()]
    privacy_check(lines, secrets, [j.description_text or "" for j, _ in jobs], evaluations)
    lines.append(f"\nsafeguards: read-only transaction (default_transaction_read_only=on); 0 rows written; 0 model calls; evaluations not persisted; "
                 f"{len(evaluations)} named job(s) only; privacy self-check passed (no claim text, notes, URLs, excerpts > 400 chars or 200-char job-description runs)")
    return lines, evaluations


def main(argv: list[str]) -> int:
    now = expect = None
    ids: list[str] = []
    i = 0
    while i < len(argv):
        if argv[i] == "--now":
            now = datetime.fromisoformat(argv[i + 1]); i += 2
        elif argv[i] == "--expect-profile-version":
            expect = int(argv[i + 1]); i += 2
        elif argv[i] == "--ids":
            ids = [a for a in argv[i + 1:] if not a.startswith("--")]; i += 1 + len(ids)
        else:
            raise SystemExit(f"REFUSED: unknown argument {argv[i]}")
    if now is None or expect is None or not ids:
        raise SystemExit("REFUSED: --now, --expect-profile-version and --ids are all required")
    v = _adapter()._module("p2v_ro_review", "scripts/p2_hosted_validate.py")
    dsn = os.environ.get("INTERNPILOT_RO_DSN")
    if not dsn:
        env = v.load_env(ROOT / "agents/.env")
        dsn = v.encode_db_url(env["SUPABASE_DATABASE_URL"])
    with v.connect(dsn) as conn:
        lines, _ = review(conn, now, ids, expect)
    home = str(Path.home())
    for line in lines:
        print(line.replace(home, "/Users/<owner>"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
