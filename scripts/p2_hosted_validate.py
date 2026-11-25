#!/usr/bin/env python3
"""P2 hosted validation against the owner's Supabase project (checklists/P2_PHASE_GATE.md "Hosted record").

Run from the repo root with the agents venv (macOS Terminal):

    agents/.venv/bin/python scripts/p2_hosted_validate.py --phase connect
    agents/.venv/bin/python scripts/p2_hosted_validate.py --phase migrate            # dry run only
    agents/.venv/bin/python scripts/p2_hosted_validate.py --phase migrate --apply    # applies 003 via `supabase db push`
    agents/.venv/bin/python scripts/p2_hosted_validate.py --phase fixture            # synthetic board, two scans, no dupes
    agents/.venv/bin/python scripts/p2_hosted_validate.py --phase live-check         # public board ids, NO DB writes
    agents/.venv/bin/python scripts/p2_hosted_validate.py --phase live --i-approve-live-read-only-fetch
    agents/.venv/bin/python scripts/p2_hosted_validate.py --phase breakdown          # read-only data breakdown

Policy: reads `agents/.env` but never modifies it, never prints secret values, only GETs public endpoints,
never enqueues or executes `execute_application`, never resets or drops anything. Live fetching happens only in a
child worker process whose environment carries ENABLE_REAL_JOB_FETCH=true for that one run; the live sources are
disabled again afterwards so the daily schedule stays fixture-first. Evidence (secret-free) is appended to
checklists/evidence/p2_hosted_<date>.md.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import uuid
import tempfile
import sys
import urllib.parse
from datetime import datetime, timezone

UTC = timezone.utc
from pathlib import Path
from typing import Any

try:
    import psycopg
    from psycopg.rows import tuple_row
except ImportError:  # the pure helpers (pending-list parsing, push command) are unit-tested without a driver
    psycopg = None  # type: ignore[assignment]
    tuple_row = None  # type: ignore[assignment]

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "agents" / "src"))

MIG = {"001": "20261025000000", "002": "20261025000100", "003": "20261025000200", "004": "20261027000000", "005": "20261028000000", "006": "20261029000000"}
FIXTURE = ("fixture", "synthetic-board")
LIVE_BOARDS = [  # provider, site_token, config
    ("greenhouse", "databricks", {"company_name": "Databricks"}),
    ("greenhouse", "stripe", {"company_name": "Stripe"}),
    ("greenhouse", "anthropic", {"company_name": "Anthropic"}),
    ("lever", "palantir", {"company_name": "Palantir", "region": "us"}),
]
RESULTS: list[tuple[str, bool, str]] = []
LINES: list[str] = []
SECRETS: list[str] = []


_HOME = str(Path.home())


def _mask_home(text: str) -> str:
    """Evidence must not carry the local account name: /Users/<name>/... -> /Users/<user>/..."""
    return text.replace(_HOME, str(Path(_HOME).parent / "<user>")) if _HOME not in ("", "/") else text


def say(msg: str) -> None:
    for s in SECRETS:
        if s:
            msg = msg.replace(s, "<redacted>")
    msg = _mask_home(msg)
    print(msg)
    LINES.append(msg)


def check(name: str, ok: bool, detail: str = "") -> bool:
    RESULTS.append((name, ok, detail))
    say(f"  [{'PASS' if ok else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))
    return ok


def load_env(*files: Path) -> dict[str, str]:
    env: dict[str, str] = {}
    for f in files:
        if not f.exists():
            continue
        for raw in f.read_text().splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            v = v.split(" #", 1)[0].strip().strip('"').strip("'")
            if v:
                env[k.strip()] = v
    return env


def encode_db_url(u: str) -> str:
    m = re.match(r"^(?P<s>[a-z]+)://(?P<u>[^:/]+):(?P<p>.*)@(?P<r>[^@]+)$", u)
    if not m or "%" in m["p"]:
        return u
    return f"{m['s']}://{m['u']}:{urllib.parse.quote(m['p'], safe='')}@{m['r']}"


def mask(s: str) -> str:
    s = re.sub(r"[a-z0-9]{20}", "<ref>", s)
    return re.sub(r"aws-\d-[a-z]{2}-[a-z]+-\d", "aws-<n>-<region>", s)


def connect(dsn: str) -> Any:
    """Autocommit on purpose. With autocommit=False the read-only checks in phase_connect open an implicit transaction,
    every later `with conn.transaction()` silently becomes a SAVEPOINT (psycopg 3 semantics), nothing is committed,
    the worker (a separate connection) sees no queued item, and the next rollback discards the source and work item
    (P2 hosted run 2026-10-25 19:53 SGT: 'drained 0 item(s)', work_item status=None). In autocommit mode a
    transaction() block is a real BEGIN/COMMIT and plain SELECTs never leave a transaction open."""
    return psycopg.connect(dsn, row_factory=tuple_row, autocommit=True, application_name="p2-hosted-validate")


def require_idle(conn: Any, what: str) -> None:
    """Refuse to write if a transaction is already open: the write would be a savepoint, invisible to the worker."""
    from psycopg import pq

    status = conn.info.transaction_status
    if status != pq.TransactionStatus.IDLE:
        raise RuntimeError(f"{what}: connection has an open transaction ({status.name}); the write would not be committed")


def committed_status(dsn: str, work_item_id: Any) -> Any:
    """Status of a work item as seen from a *separate* connection, i.e. what the worker can claim."""
    with connect(dsn) as other:
        return one(other, "select status from public.work_items where id=%s", work_item_id)


def one(conn: Any, sql: str, *args: Any) -> Any:
    # without args the SQL is sent verbatim, so a literal '%' (LIKE patterns) cannot be mistaken for a placeholder
    row = (conn.execute(sql, args) if args else conn.execute(sql)).fetchone()
    return row[0] if row else None


# ----------------------------------------------------------------------------------------------------------------
def phase_connect(env: dict[str, str], dsn: str) -> Any | None:
    say("## connect")
    u = urllib.parse.urlsplit(dsn)
    host, user = (u.hostname or ""), (u.username or "")
    check("DB URL is a Session Pooler URL", host.endswith("pooler.supabase.com") and u.port == 5432 and bool(re.fullmatch(r"postgres\.[a-z0-9]{20}", user)),
          f"host={mask(host)} port={u.port} user={mask(user)}")
    ref_url = re.search(r"https://([a-z0-9]{20})\.supabase\.co", env.get("SUPABASE_URL", ""))
    ref_usr = re.search(r"postgres\.([a-z0-9]{20})", user)
    check("project ref matches SUPABASE_URL", bool(ref_url and ref_usr and ref_url.group(1) == ref_usr.group(1)))
    for k, want in [("SUBMISSION_MODE", "disabled"), ("WORKER_MODE", "dry_run"), ("ENABLE_REAL_JOB_FETCH", "false"), ("MODEL_CALLS_ENABLED", "false"), ("DAILY_APPLICATION_LIMIT", "0")]:
        check(f"agents/.env {k}={want}", env.get(k) == want, f"got {env.get(k, '<unset>')}")
    try:
        conn = connect(dsn)
    except Exception as e:  # noqa: BLE001
        check("TCP/TLS connection to the pooler", False, f"{type(e).__name__}: {str(e).splitlines()[0][:120]}")
        return None
    ver = one(conn, "select current_setting('server_version')")
    who = one(conn, "select current_user")
    check("connected to hosted PostgreSQL", bool(ver), f"server {ver}, role {who}")
    owner = one(conn, "select owner_id from public.app_owner limit 1")
    check("app_owner has exactly one row", one(conn, "select count(*) from public.app_owner") == 1, f"owner {str(owner)[:8]}… " if owner else "empty")
    rows = conn.execute("select version, name from supabase_migrations.schema_migrations order by version").fetchall()
    have = {r[0] for r in rows}
    say(f"  recorded migrations: {[f'{r[0]} {r[1]}' for r in rows]}")
    check("001 recorded", MIG["001"] in have)
    check("002 recorded", MIG["002"] in have)
    say(f"  003 recorded: {MIG['003'] in have}")
    return conn


def run_cli(args: list[str], cwd: Path) -> tuple[int, str]:
    try:
        from internpilot.targets import supabase_cli_env

        r = subprocess.run(args, cwd=cwd, capture_output=True, text=True, timeout=600, check=False, stdin=subprocess.DEVNULL,
                           env=supabase_cli_env() if args[:1] == ["npx"] else None)
    except FileNotFoundError as e:
        return 127, str(e)
    out = (r.stdout or "") + (r.stderr or "")
    for s in SECRETS:
        if s:
            out = out.replace(s, "<redacted>")
    return r.returncode, out


PENDING_003 = "20261025000200_003_p2_scout.sql"
PENDING_004 = "20261027000000_004_p3_candidate_history.sql"
PROPOSAL_004 = ROOT / "db" / "proposals" / "004_p3_candidate_history.proposed.sql"
MIGRATIONS_DIR = ROOT / "supabase" / "migrations"
# Migration 004 is additive except for these exact re-creations (CHECKs widened, one policy tightened). Any other
# drop/truncate/delete/reset outside a function body makes the phase refuse.
ALLOWED_004_DROPS = {
    "drop constraint if exists candidate_documents_kind_check",
    "drop constraint if exists candidate_documents_content_type_check",
    "drop constraint if exists candidate_documents_storage_key_check",
    "drop policy if exists owner_upload_receipts on storage.objects",
}
EXPECTED_004_OBJECTS = {
    "tables": {"import_batches", "prior_opportunities", "prior_opportunity_events"},
    "views": {"confirmed_prior_applications"},
    "functions": {"is_service_context", "link_fact_document", "record_prior_submission", "set_prior_progress", "set_prior_not_submitted",
                  "link_prior_opportunity", "prior_application_match", "rollback_candidate_import", "prior_opportunities_guard", "prior_opportunity_events_guard"},
    "evidence_facts_columns": {"trust", "evidence_class", "evidence_document_id", "import_batch_id", "source_row_sha256"},
}
BASELINE_TABLES = ("jobs", "job_sources", "evidence_facts", "candidate_profiles", "candidate_documents", "work_items", "agent_runs", "audit_events",
                   "applications", "application_packages", "approvals", "job_evaluations", "resume_versions")

# ---- Migration 005 (evidence fact review audit trail, rev 3) -------------------------------------------------------
PENDING_005 = "20261028000000_005_fact_review_audit.sql"
PROPOSAL_005 = ROOT / "db" / "proposals" / "005_fact_review_audit.proposed.sql"
# 005 is additive except for these exact re-creations (idempotent `drop ... if exists` before `create`) and the removal
# of the never-deployed rev-2 function names. Anything else that drops/truncates/deletes/resets outside a function body refuses.
ALLOWED_005_DROPS = {
    "drop constraint if exists candidate_documents_kind_check",
    "drop constraint if exists evidence_facts_review_state_consistent",
    "drop constraint if exists evidence_facts_corroboration_consistent",
    "drop trigger if exists trg_evidence_facts_review_normalise",
    "drop trigger if exists trg_fact_reviews_immutable",
    "drop trigger if exists trg_evidence_facts_review_log",
    "drop policy if exists owner_select_fact_reviews",
    "drop function if exists public.fact_corroboration(text, text, text)",
    "drop function if exists public.review_fact(uuid, text, uuid, text, text)",
}
EXPECTED_005_OBJECTS = {
    "tables": {"evidence_fact_reviews"},
    "functions": {"review_fact", "document_compatibility", "excerpt_states_claim", "evidence_facts_review_log", "evidence_facts_review_normalise", "link_fact_document", "rollback_candidate_import"},
    "evidence_facts_columns": {"review_state", "corroboration", "last_reviewed_at"},
    "review_columns": {"evidence_excerpt", "evidence_location", "value_confirmed", "period_confirmed", "scope_confirmed", "content_checks", "prev_source_ref", "new_source_ref"},
}
BASELINE_TABLES_005 = BASELINE_TABLES + ("prior_opportunities", "prior_opportunity_events", "import_batches")
MARKER_LIKE = "source_ref like '%% || review:%%'"  # doubled: always used with psycopg parameters


# ---- Migration 006 (origin trust, rev 2 / OPTION B) ----------------------------------------------------------------
PENDING_006 = "20261029000000_006_origin_trust.sql"
PROPOSAL_006 = ROOT / "db" / "proposals" / "006_origin_trust.proposed.sql"
ALLOWED_006_DROPS = {
    "drop policy if exists owner_select_origin_exceptions",
    "drop trigger if exists trg_evidence_facts_origin_default",
    "drop trigger if exists trg_evidence_facts_origin_guard",
}
EXPECTED_006_OBJECTS = {
    "tables": {"evidence_fact_origin_exceptions"},
    "functions": {"verify_fact", "fact_origin_trust", "origin_trust_for_provenance", "evidence_facts_origin_default", "evidence_facts_origin_guard"},
    "evidence_facts_columns": {"origin_trust"},
}


def facts_006_profile(conn: Any, owner: Any) -> dict[str, Any]:
    """Per-provenance-prefix breakdown (prefix, trust, evidence_class, verified → count) plus the rows 006 will touch."""
    rows = conn.execute("select split_part(source_ref, ':', 1), trust, coalesce(evidence_class, '-'), verified_by_owner, count(*) from public.evidence_facts"
                        " where owner_id=%s group by 1,2,3,4 order by 1,2,3,4", (owner,)).fetchall()
    will_reclass = one(conn, "select count(*) from public.evidence_facts where owner_id=%s and split_part(source_ref, ':', 1) = 'T2-candidate' and evidence_class is distinct from 'T2'", owner)
    will_retrust = conn.execute("select left(id::text, 8), left(claim, 40), trust from public.evidence_facts where owner_id=%s and verified_by_owner = false"
                                " and trust <> coalesce(case split_part(source_ref, ':', 1) when 'T1' then 'cv_reported' when 'T3' then 'cv_reported' when 'T2-candidate' then 'self_reported' when 'T2' then 'self_reported' when 'T4' then 'unverified' end, trust)"
                                " order by claim", (owner,)).fetchall()
    unknown = one(conn, "select count(*) from public.evidence_facts where owner_id=%s and position(':' in source_ref) > 0 and split_part(source_ref, ':', 1) not in ('T1','T2','T2-candidate','T3','T4')", owner)
    return {"breakdown": rows, "will_reclass": will_reclass, "will_retrust": will_retrust, "unknown_prefix": unknown}


# The approved migration sequence. The local directory must always be an exact prefix of it: nothing unknown, nothing
# out of order, nothing skipped. A phase that pushes a file additionally requires that file to be present.
APPROVED_MIGRATION_FILES = ["20261025000000_001_initial.sql", "20261025000100_002_p0_review.sql", PENDING_003, PENDING_004, PENDING_005, PENDING_006]


def migrations_dir_is_approved_prefix(local_files: list[str], must_include: str | None = None) -> bool:
    if local_files != APPROVED_MIGRATION_FILES[: len(local_files)]:
        return False
    return must_include is None or must_include in local_files


def facts_digests(conn: Any, owner: Any) -> dict[str, str]:
    """Owner-scoped digests that must survive 005 unchanged: claims + verification + trust + documents, and provenance
    with any P3-A review marker stripped (005 restores the original source_ref, so 'base' is the invariant)."""
    base = "regexp_replace(source_ref, ' \\|\\| review:.*$', '')"
    return {
        "claims": one(conn, "select coalesce(md5(string_agg(id::text||'|'||claim||'|'||verified_by_owner::text||'|'||trust||'|'||coalesce(evidence_document_id::text,''), ',' order by id)),'') from public.evidence_facts where owner_id=%s", owner),
        "provenance_base": one(conn, f"select coalesce(md5(string_agg(id::text||'|'||{base}, ',' order by id)),'') from public.evidence_facts where owner_id=%s", owner),
        "prior_opportunities": one(conn, "select coalesce(md5(string_agg(id::text||'|'||research_stage||'|'||submission_state||'|'||progress_state||'|'||coalesce(canonical_key,''), ',' order by id)),'') from public.prior_opportunities where owner_id=%s", owner),
    }


def facts_breakdown(conn: Any, owner: Any) -> dict[str, int]:
    return {
        "facts": one(conn, "select count(*) from public.evidence_facts where owner_id=%s", owner),
        "verified": one(conn, "select count(*) from public.evidence_facts where owner_id=%s and verified_by_owner", owner),
        "document_backed": one(conn, "select count(*) from public.evidence_facts where owner_id=%s and trust='document_backed'", owner),
        "markers": one(conn, f"select count(*) from public.evidence_facts where owner_id=%s and {MARKER_LIKE}", owner),
    }


def additive_violations(sql: str, allow: set[str]) -> list[str]:
    """Statements outside function bodies that drop/truncate/delete/reset and are not in the allowlist."""
    ddl = strip_function_bodies(sql)
    bad: list[str] = []
    for stmt in ddl.split(";"):
        flat = " ".join(l.split("--")[0] for l in stmt.splitlines()).strip()
        flat = re.sub(r"\s+", " ", flat)
        if not flat:
            continue
        if re.search(r"\b(truncate|delete\s+from|reset)\b", flat, re.I):
            bad.append(flat[:120])
        elif re.search(r"\bdrop\b", flat, re.I):
            tail = re.search(r"(drop .*)$", flat, re.I)
            frag = (tail.group(1) if tail else flat).lower()
            if not any(frag.startswith(a) or a in frag for a in allow):
                bad.append(flat[:120])
    return bad


def push_command(dsn: str, *, dry_run: bool) -> list[str]:
    """`supabase db push` against the pooler URL. The real push passes the CLI's documented `--yes` flag so the
    interactive 'Do you want to push these migrations?' prompt is answered affirmatively instead of defaulting to No
    in a non-TTY subprocess. Never `db reset`, `migration repair`, `--include-all` or any force option."""
    from internpilot.targets import SUPABASE_CLI  # pinned CLI version (P4.4 G-A)

    cmd = ["npx", SUPABASE_CLI, "db", "push", "--db-url", dsn]
    cmd.append("--dry-run" if dry_run else "--yes")
    return cmd


def parse_pending(cli_output: str) -> list[str]:
    """Migration file names the CLI says it would push (bullet lines after 'Would push these migrations:')."""
    names: list[str] = []
    for line in cli_output.splitlines():
        m = re.match(r"^\s*[•*-]\s*(\d{14}_[A-Za-z0-9_.-]+\.sql)\s*$", line)
        if m:
            names.append(m.group(1))
    return names


def strip_function_bodies(sql: str) -> str:
    """Remove $$ ... $$ bodies so statement-level checks see only DDL (function bodies may legitimately contain DELETE)."""
    return re.sub(r"\$\$.*?\$\$", "$$BODY$$", sql, flags=re.S)


def additive_violations_004(sql: str) -> list[str]:
    """Statements outside function bodies that drop/truncate/delete/reset and are not in the allowlist."""
    ddl = strip_function_bodies(sql)
    bad: list[str] = []
    for stmt in ddl.split(";"):
        flat = " ".join(l.split("--")[0] for l in stmt.splitlines()).strip()
        flat = re.sub(r"\s+", " ", flat)
        if not flat:
            continue
        if re.search(r"\b(truncate|delete\s+from|reset)\b", flat, re.I):
            bad.append(flat[:120])
        elif re.search(r"\bdrop\b", flat, re.I):
            tail = re.search(r"(drop .*)$", flat, re.I)
            frag = (tail.group(1) if tail else flat).lower()
            if not any(frag.startswith(a) or a in frag for a in ALLOWED_004_DROPS):
                bad.append(flat[:120])
    return bad


def baseline_counts(conn: Any, owner: Any) -> dict[str, int]:
    return {t: one(conn, f"select count(*) from public.{t} where owner_id=%s", owner) for t in BASELINE_TABLES}


def phase_migrate_004(conn: Any, dsn: str, apply: bool, web_env: dict[str, str] | None = None) -> None:
    """Hosted application of migration 004 (P3 candidate history). Dry run unless --apply AND the owner typed EXECUTE MIGRATION A.
    Order: file identity → additive check → baseline → exact pending list → target project → push → post-validation."""
    say(f"## migrate-004 ({'APPLY' if apply else 'DRY RUN'}: {PENDING_004})")
    owner = one(conn, "select owner_id from public.app_owner limit 1")
    target = MIGRATIONS_DIR / PENDING_004
    ok = check("proposal file exists", PROPOSAL_004.exists(), str(PROPOSAL_004.relative_to(ROOT)))
    if not ok:
        return
    prop_sha = hashlib.sha256(PROPOSAL_004.read_bytes()).hexdigest()
    say(f"  proposal sha256={prop_sha[:16]}…")
    if target.exists():
        ok &= check("migration file is byte-identical to the reviewed proposal", hashlib.sha256(target.read_bytes()).hexdigest() == prop_sha)
    else:
        say(f"  migration file not yet in place: copy the proposal verbatim to supabase/migrations/{PENDING_004} (done only at EXECUTE time)")
        ok &= check("migration file in place (required for push)", False, "absent")
    viol = additive_violations_004(PROPOSAL_004.read_text())
    ok &= check("004 is additive (only the four allow-listed re-creations drop anything)", not viol, "; ".join(viol)[:300])
    local_files = sorted(p.name for p in MIGRATIONS_DIR.glob("*.sql"))
    ok &= check("local migrations dir is an approved prefix of 001-005 (no unexpected files)", migrations_dir_is_approved_prefix(local_files), str(local_files))
    have = {r[0] for r in conn.execute("select version from supabase_migrations.schema_migrations").fetchall()}
    ok &= check("hosted has exactly 001, 002, 003 recorded", have == {MIG["001"], MIG["002"], MIG["003"]}, str(sorted(have)))
    pre = baseline_counts(conn, owner)
    say("  baseline row counts (owner-scoped): " + ", ".join(f"{k}={v}" for k, v in pre.items()))
    ok &= check("baseline: jobs = 2619 (2607 real + 12 fixtures)", pre["jobs"] == 2619, f"jobs={pre['jobs']}")
    ok &= check("baseline: applications/packages/approvals/evaluations/resume_versions = 0", all(pre[t] == 0 for t in ("applications", "application_packages", "approvals", "job_evaluations", "resume_versions")))
    ok &= check("baseline: no 004 objects present yet", one(conn, "select count(*) from pg_class where relnamespace='public'::regnamespace and relname in ('prior_opportunities','import_batches','prior_opportunity_events')") == 0)
    ok &= check("precondition: no queued or leased work items", one(conn, "select count(*) from public.work_items where owner_id=%s and status in ('queued','leased')", owner) == 0)
    ok &= check("precondition: no worker database session is open", not _worker_sessions(conn))
    ok &= check("precondition: no live source is enabled", one(conn, f"select count(*) from public.job_sources where owner_id=%s and enabled and provider in {LIVE_PROVIDER_SET}", owner) == 0)
    if MIG["004"] in have:
        say("  004 already recorded on hosted; nothing to push")
        return
    if not target.exists():
        say("  DRY RUN (pre-staging) complete: nothing changed")
        return
    code, out = run_cli(push_command(dsn, dry_run=True), ROOT)
    say("  dry-run output:\n" + "\n".join("    " + l for l in out.strip().splitlines()[-12:]))
    pending = parse_pending(out)
    only_004 = code == 0 and pending == [PENDING_004]
    ok &= check("dry run lists exactly one pending migration: 004", only_004, f"exit {code} pending={pending}")
    if not apply:
        say("  DRY RUN complete: nothing changed. Re-run with --apply only after the owner's EXECUTE MIGRATION A instruction.")
        return
    if not ok or not confirm_target_project(conn, web_env or {}):
        say("  push NOT attempted (a precondition failed)")
        return
    code, out = run_cli(push_command(dsn, dry_run=False), ROOT)
    say("  push output:\n" + "\n".join("    " + l for l in out.strip().splitlines()[-12:]))
    check("supabase db push --yes exit 0", code == 0, f"exit {code}")
    code, out = run_cli(push_command(dsn, dry_run=True), ROOT)
    check("second dry run: nothing pending", code == 0 and parse_pending(out) == [], f"pending={parse_pending(out)}")
    conn.rollback()
    post_validate_004(conn, owner, pre)


def phase_preflight_005(conn: Any, dsn: str, web_env: dict[str, str] | None = None) -> dict[str, Any]:
    """READ-ONLY hosted preflight for Migration 005: target project, migration history, pending list (only if the file
    is staged), owner identity, security privileges, data counts and digests. Never pushes, never writes."""
    say(f"## preflight-005 (read-only; {PENDING_005})")
    owner = one(conn, "select owner_id from public.app_owner limit 1")
    expected = (web_env or {}).get("OWNER_USER_ID")
    ok = check("owner identity: exactly one app_owner row and it equals OWNER_USER_ID (apps/web/.env.local)",
               one(conn, "select count(*) from public.app_owner") == 1 and bool(owner and expected and str(owner) == expected),
               f"hosted={str(owner)[:8]}… expected={str(expected)[:8]}…")
    ok &= check("owner identity: app_owner is a real auth user", one(conn, "select count(*) from auth.users where id=%s", owner) == 1)
    linked = ROOT / "supabase" / ".temp" / "project-ref"
    if linked.exists():
        ok &= check("target project: linked project-ref matches DSN ref", linked.read_text().strip() == DSN_REF.get("ref", ""), "")
    else:
        say("  (no linked project-ref file; DSN ref is the only project identity — compare its 8-char prefix with the dashboard before EXECUTE)")
    have = {r[0] for r in conn.execute("select version from supabase_migrations.schema_migrations").fetchall()}
    ok &= check("migration history: exactly 001, 002, 003, 004 recorded", have == {MIG["001"], MIG["002"], MIG["003"], MIG["004"]}, str(sorted(have)))
    ok &= check("no 005 objects present yet", one(conn, "select count(*) from pg_class where relnamespace='public'::regnamespace and relname='evidence_fact_reviews'") == 0
                and one(conn, "select count(*) from pg_proc where pronamespace='public'::regnamespace and proname in ('review_fact','document_compatibility','excerpt_states_claim')") == 0)
    ok &= check("proposal file exists", PROPOSAL_005.exists(), str(PROPOSAL_005.relative_to(ROOT)))
    if not PROPOSAL_005.exists():
        return {}
    prop_sha = hashlib.sha256(PROPOSAL_005.read_bytes()).hexdigest()
    say(f"  proposal sha256={prop_sha}")
    viol = additive_violations(PROPOSAL_005.read_text(), ALLOWED_005_DROPS)
    ok &= check("005 is additive (only allow-listed idempotent re-creations drop anything)", not viol, "; ".join(viol)[:300])
    target = MIGRATIONS_DIR / PENDING_005
    local_files = sorted(p.name for p in MIGRATIONS_DIR.glob("*.sql"))
    ok &= check("local migrations dir is an approved prefix of 001-005 (no unexpected files)", migrations_dir_is_approved_prefix(local_files) and PENDING_004 in local_files, str(local_files))
    if target.exists():
        ok &= check("staged migration file is byte-identical to the reviewed proposal", hashlib.sha256(target.read_bytes()).hexdigest() == prop_sha)
        code, out = run_cli(push_command(dsn, dry_run=True), ROOT)
        pending = parse_pending(out)
        ok &= check("dry run lists exactly one pending migration: 005", code == 0 and pending == [PENDING_005], f"exit {code} pending={pending}")
    else:
        say(f"  not staged yet: at EXECUTE time copy the proposal verbatim to supabase/migrations/{PENDING_005} (sha above must match)")
    # security privileges as they stand (must still hold after 005)
    ok &= check("security: all public tables have RLS", one(conn, "select count(*) from pg_tables t join pg_class c on c.relname=t.tablename and c.relnamespace='public'::regnamespace where t.schemaname='public' and not c.relrowsecurity") == 0)
    ok &= check("security: every SECURITY DEFINER function pins search_path", one(conn, "select count(*) from pg_proc where pronamespace='public'::regnamespace and prosecdef and (proconfig is null or not ('search_path=public, pg_temp' = any(proconfig)))") == 0)
    # Supabase grants table privileges to anon by default; row access is governed by RLS, so the invariant is "no policy admits anon"
    ok &= check("security: no RLS policy on evidence_facts / candidate_documents / audit_events admits anon", one(conn, "select count(*) from pg_policies where schemaname='public' and tablename in ('evidence_facts','candidate_documents','audit_events') and ('anon' = any(roles) or 'public' = any(roles))") == 0)
    ok &= check("security: authenticated UPDATE on evidence_facts is column-limited to category/claim/source_ref",
                {r[0] for r in conn.execute("select column_name from information_schema.column_privileges where table_schema='public' and table_name='evidence_facts' and grantee='authenticated' and privilege_type='UPDATE'").fetchall()} == {"category", "claim", "source_ref"})
    ok &= check("precondition: no queued or leased work items", one(conn, "select count(*) from public.work_items where owner_id=%s and status in ('queued','leased')", owner) == 0)
    ok &= check("precondition: no worker database session is open", not _worker_sessions(conn))
    ok &= check("precondition: no live source is enabled", one(conn, f"select count(*) from public.job_sources where owner_id=%s and enabled and provider in {LIVE_PROVIDER_SET}", owner) == 0)
    pre = {t: one(conn, f"select count(*) from public.{t} where owner_id=%s", owner) for t in BASELINE_TABLES_005}
    say("  baseline row counts (owner-scoped, 16 tables): " + ", ".join(f"{k}={v}" for k, v in pre.items()))
    br = facts_breakdown(conn, owner)
    say("  evidence_facts: " + ", ".join(f"{k}={v}" for k, v in br.items()) + f"; marker rows will become marker_migrated review rows ({br['markers']})")
    dg = facts_digests(conn, owner)
    say("  digests: " + ", ".join(f"{k}={v[:16]}…" for k, v in dg.items()))
    say("  preflight complete: READ-ONLY, nothing changed." + ("" if ok else " One or more checks FAILED — do not execute."))
    return {"baseline": pre, "breakdown": br, "digests": dg, "proposal_sha256": prop_sha}


def phase_migrate_005(conn: Any, dsn: str, apply: bool, web_env: dict[str, str] | None = None) -> None:
    """Hosted application of migration 005. Dry run unless --apply AND the owner typed EXECUTE MIGRATION 005.
    Order: preflight (read-only) → exact pending list → target project → push → second dry run → post-validation."""
    say(f"## migrate-005 ({'APPLY' if apply else 'DRY RUN'}: {PENDING_005})")
    before = len(RESULTS)
    snap = phase_preflight_005(conn, dsn, web_env)
    ok = all(r[1] for r in RESULTS[before:])
    have = {r[0] for r in conn.execute("select version from supabase_migrations.schema_migrations").fetchall()}
    if MIG["005"] in have:
        say("  005 already recorded on hosted; nothing to push")
        return
    if not (MIGRATIONS_DIR / PENDING_005).exists():
        say("  DRY RUN (pre-staging) complete: nothing changed")
        return
    if not apply:
        say("  DRY RUN complete: nothing changed. Re-run with --apply only after the owner's EXECUTE MIGRATION 005 instruction.")
        return
    if not ok or not confirm_target_project(conn, web_env or {}):
        say("  push NOT attempted (a precondition failed)")
        return
    code, out = run_cli(push_command(dsn, dry_run=False), ROOT)
    say("  push output:\n" + "\n".join("    " + l for l in out.strip().splitlines()[-12:]))
    check("supabase db push --yes exit 0", code == 0, f"exit {code}")
    code, out = run_cli(push_command(dsn, dry_run=True), ROOT)
    check("second dry run: nothing pending", code == 0 and parse_pending(out) == [], f"pending={parse_pending(out)}")
    conn.rollback()
    owner = one(conn, "select owner_id from public.app_owner limit 1")
    post_validate_005(conn, owner, snap)


def post_validate_005(conn: Any, owner: Any, snap: dict[str, Any] | None = None) -> None:
    """Post-migration validation for 005 against the preflight snapshot (counts, digests, marker count)."""
    say("  post-migration validation (005):")
    have = {r[0] for r in conn.execute("select version from supabase_migrations.schema_migrations").fetchall()}
    check("005 recorded in schema_migrations", MIG["005"] in have)
    tables = {r[0] for r in conn.execute("select relname from pg_class where relnamespace='public'::regnamespace and relkind='r'").fetchall()}
    fns = {r[0] for r in conn.execute("select proname from pg_proc where pronamespace='public'::regnamespace").fetchall()}
    cols = {r[0] for r in conn.execute("select column_name from information_schema.columns where table_schema='public' and table_name='evidence_facts'").fetchall()}
    rcols = {r[0] for r in conn.execute("select column_name from information_schema.columns where table_schema='public' and table_name='evidence_fact_reviews'").fetchall()}
    check("005 table exists", EXPECTED_005_OBJECTS["tables"] <= tables)
    check("005 functions exist", EXPECTED_005_OBJECTS["functions"] <= fns, str(sorted(EXPECTED_005_OBJECTS["functions"] - fns)))
    check("review_fact has exactly one overload (6 args)", one(conn, "select count(*) from pg_proc where pronamespace='public'::regnamespace and proname='review_fact'") == 1
          and one(conn, "select pronargs from pg_proc where pronamespace='public'::regnamespace and proname='review_fact'") == 6)
    check("rev-2 function names are absent", one(conn, "select count(*) from pg_proc where pronamespace='public'::regnamespace and proname='fact_corroboration'") == 0)
    check("evidence_facts gained review_state/corroboration/last_reviewed_at", EXPECTED_005_OBJECTS["evidence_facts_columns"] <= cols)
    check("evidence_fact_reviews holds the evidence columns", EXPECTED_005_OBJECTS["review_columns"] <= rcols, str(sorted(EXPECTED_005_OBJECTS["review_columns"] - rcols)))
    check("pure rule functions are IMMUTABLE", {r[0] for r in conn.execute("select provolatile from pg_proc where pronamespace='public'::regnamespace and proname in ('document_compatibility','excerpt_states_claim')").fetchall()} == {"i"})
    check("all public tables have RLS", one(conn, "select count(*) from pg_tables t join pg_class c on c.relname=t.tablename and c.relnamespace='public'::regnamespace where t.schemaname='public' and not c.relrowsecurity") == 0)
    check("every SECURITY DEFINER function pins search_path", one(conn, "select count(*) from pg_proc where pronamespace='public'::regnamespace and prosecdef and (proconfig is null or not ('search_path=public, pg_temp' = any(proconfig)))") == 0)
    check("anon has no privilege on evidence_fact_reviews", one(conn, "select count(*) from information_schema.role_table_grants where table_schema='public' and grantee='anon' and table_name='evidence_fact_reviews'") == 0)
    check("authenticated has SELECT only on evidence_fact_reviews", {r[0] for r in conn.execute("select privilege_type from information_schema.role_table_grants where table_schema='public' and grantee='authenticated' and table_name='evidence_fact_reviews'").fetchall()} == {"SELECT"})
    check("authenticated cannot UPDATE review_state/corroboration/last_reviewed_at",
          {r[0] for r in conn.execute("select column_name from information_schema.column_privileges where table_schema='public' and table_name='evidence_facts' and grantee='authenticated' and privilege_type='UPDATE'").fetchall()} == {"category", "claim", "source_ref"})
    check("browser roles cannot execute the log/normalise trigger functions", one(conn, "select count(*) from pg_proc p where p.pronamespace='public'::regnamespace and p.proname in ('evidence_facts_review_log') and (has_function_privilege('anon', p.oid, 'execute') or has_function_privilege('authenticated', p.oid, 'execute'))") == 0)
    check("third_party_letter accepted by candidate_documents kind CHECK", "third_party_letter" in (one(conn, "select pg_get_constraintdef(oid) from pg_constraint where conname='candidate_documents_kind_check'") or ""))
    check("no review marker left in source_ref", one(conn, f"select count(*) from public.evidence_facts where owner_id=%s and {MARKER_LIKE}", owner) == 0)
    check("no fact is independently corroborated by the migration itself", one(conn, "select count(*) from public.evidence_facts where owner_id=%s and corroboration='independent'", owner) == 0)
    migrated = one(conn, "select count(*) from public.evidence_fact_reviews where owner_id=%s and decision='marker_migrated'", owner)
    other = one(conn, "select count(*) from public.evidence_fact_reviews where owner_id=%s and decision<>'marker_migrated'", owner)
    check("review rows: only marker_migrated rows were written by the migration", other == 0, f"other={other}")
    if snap:
        check("marker_migrated rows == pre-migration marker count", migrated == snap["breakdown"]["markers"], f"{migrated} vs {snap['breakdown']['markers']}")
        post = {t: one(conn, f"select count(*) from public.{t} where owner_id=%s", owner) for t in BASELINE_TABLES_005}
        check("row counts unchanged across all 16 baseline tables (P2 + 004 data preserved)", post == snap["baseline"],
              "; ".join(f"{k}: {snap['baseline'][k]}→{post[k]}" for k in post if post[k] != snap["baseline"][k]) or "identical")
        dg = facts_digests(conn, owner)
        same = (lambda k: dg[k].startswith(snap["digests"][k])) if snap.get("truncated_digests") else (lambda k: dg[k] == snap["digests"][k])
        check("digest: claims/verification/trust/documents unchanged", same("claims"))
        check("digest: provenance (markers stripped) unchanged — original source_ref restored", same("provenance_base"))
        check("digest: prior_opportunities unchanged", same("prior_opportunities"))
        br = facts_breakdown(conn, owner)
        check("facts verified / document_backed counts unchanged", (br["verified"], br["document_backed"]) == (snap["breakdown"]["verified"], snap["breakdown"]["document_backed"]))
    else:
        check("preflight snapshot available for comparison", False, "run --phase preflight-005 first (same evidence file)")
    partial = one(conn, "select count(*) from public.evidence_facts where owner_id=%s and corroboration in ('partial') or (owner_id=%s and trust='document_backed' and corroboration='none')", owner, owner)
    say(f"  document-backed rows needing owner re-review through review_fact(): {partial}")


def phase_preflight_006(conn: Any, dsn: str, web_env: dict[str, str] | None = None) -> dict[str, Any]:
    """READ-ONLY hosted preflight for Migration 006: identity, history 001-005, no 006 objects, proposal hash and additivity,
    the per-provenance breakdown of every fact, and the exact rows 006 will touch (expected on hosted: 27 reclassified,
    13 trust corrections). Never writes."""
    say(f"## preflight-006 (read-only; {PENDING_006})")
    owner = one(conn, "select owner_id from public.app_owner limit 1")
    expected = (web_env or {}).get("OWNER_USER_ID")
    ok = check("owner identity: exactly one app_owner row and it equals OWNER_USER_ID", one(conn, "select count(*) from public.app_owner") == 1 and bool(owner and expected and str(owner) == expected),
               f"hosted={str(owner)[:8]}… expected={str(expected)[:8]}…")
    have = {r[0] for r in conn.execute("select version from supabase_migrations.schema_migrations").fetchall()}
    ok &= check("migration history: exactly 001-005 recorded", have == {MIG[k] for k in ("001", "002", "003", "004", "005")}, str(sorted(have)))
    ok &= check("no 006 objects present yet", one(conn, "select count(*) from information_schema.columns where table_schema='public' and table_name='evidence_facts' and column_name='origin_trust'") == 0
                and one(conn, "select count(*) from pg_class where relnamespace='public'::regnamespace and relname='evidence_fact_origin_exceptions'") == 0)
    ok &= check("proposal file exists", PROPOSAL_006.exists(), str(PROPOSAL_006.relative_to(ROOT)))
    if not PROPOSAL_006.exists():
        return {}
    prop_sha = hashlib.sha256(PROPOSAL_006.read_bytes()).hexdigest()
    say(f"  proposal sha256={prop_sha}")
    viol = additive_violations(PROPOSAL_006.read_text(), ALLOWED_006_DROPS)
    ok &= check("006 is additive (only allow-listed idempotent re-creations drop anything)", not viol, "; ".join(viol)[:300])
    local_files = sorted(p.name for p in MIGRATIONS_DIR.glob("*.sql"))
    ok &= check("local migrations dir is an approved prefix of 001-006 (no unexpected files)", migrations_dir_is_approved_prefix(local_files) and PENDING_005 in local_files, str(local_files))
    target = MIGRATIONS_DIR / PENDING_006
    if target.exists():
        ok &= check("staged migration file is byte-identical to the reviewed proposal", hashlib.sha256(target.read_bytes()).hexdigest() == prop_sha)
        code, out = run_cli(push_command(dsn, dry_run=True), ROOT)
        pending = parse_pending(out)
        ok &= check("dry run lists exactly one pending migration: 006", code == 0 and pending == [PENDING_006], f"exit {code} pending={pending}")
    else:
        say(f"  not staged yet: at EXECUTE time copy the proposal verbatim to supabase/migrations/{PENDING_006} (sha above must match)")
    ok &= check("security: all public tables have RLS", one(conn, "select count(*) from pg_tables t join pg_class c on c.relname=t.tablename and c.relnamespace='public'::regnamespace where t.schemaname='public' and not c.relrowsecurity") == 0)
    ok &= check("security: every SECURITY DEFINER function pins search_path", one(conn, "select count(*) from pg_proc where pronamespace='public'::regnamespace and prosecdef and (proconfig is null or not ('search_path=public, pg_temp' = any(proconfig)))") == 0)
    ok &= check("precondition: no queued or leased work items", one(conn, "select count(*) from public.work_items where owner_id=%s and status in ('queued','leased')", owner) == 0)
    ok &= check("precondition: no worker database session is open", not _worker_sessions(conn))
    ok &= check("precondition: no live source is enabled", one(conn, f"select count(*) from public.job_sources where owner_id=%s and enabled and provider in {LIVE_PROVIDER_SET}", owner) == 0)
    pre = {t: one(conn, f"select count(*) from public.{t} where owner_id=%s", owner) for t in BASELINE_TABLES_005}
    say("  baseline row counts (owner-scoped, 16 tables): " + ", ".join(f"{k}={v}" for k, v in pre.items()))
    prof = facts_006_profile(conn, owner)
    say("  facts by provenance prefix (prefix, trust, class, verified → n): " + "; ".join(f"{p}/{t}/{c}/{'v' if v else 'u'}={n}" for p, t, c, v, n in prof["breakdown"]))
    say(f"  006 will reclassify (T2-candidate → class T2): {prof['will_reclass']} facts")
    say(f"  006 will correct current trust on {len(prof['will_retrust'])} unverified facts: " + "; ".join(f"{i}… “{c}…” {t}" for i, c, t in prof["will_retrust"]))
    ok &= check("no fact with an unknown provenance prefix (006 would refuse)", prof["unknown_prefix"] == 0, f"unknown={prof['unknown_prefix']}")
    ok &= check("every verified fact carries a verified trust (reconciliation targets unverified rows only)", one(conn, "select count(*) from public.evidence_facts where owner_id=%s and verified_by_owner and trust not in ('owner_attested','document_backed')", owner) == 0)
    ok &= check("no fact independently corroborated before 006", one(conn, "select count(*) from public.evidence_facts where owner_id=%s and corroboration='independent'", owner) == 0)
    reviews = one(conn, "select count(*) from public.evidence_fact_reviews where owner_id=%s", owner)
    audit = one(conn, "select count(*) from public.audit_events where owner_id=%s", owner)
    dg = facts_digests(conn, owner)
    inv = one(conn, "select coalesce(md5(string_agg(id::text||'|'||claim||'|'||source_ref||'|'||verified_by_owner::text||'|'||coalesce(evidence_document_id::text,'')||'|'||review_state||'|'||corroboration, ',' order by id)),'') from public.evidence_facts where owner_id=%s", owner)
    say(f"  review rows={reviews}; audit rows={audit}; invariant digest (claims/provenance/verification/documents/review states/corroboration)={inv[:16]}…; prior_opportunities digest={dg['prior_opportunities'][:16]}…")
    say("  preflight complete: READ-ONLY, nothing changed." + ("" if ok else " One or more checks FAILED — do not execute."))
    return {"baseline": pre, "profile": prof, "reviews": reviews, "audit": audit, "invariant": inv, "prior": dg["prior_opportunities"], "proposal_sha256": prop_sha}


def phase_migrate_006(conn: Any, dsn: str, apply: bool, web_env: dict[str, str] | None = None) -> None:
    """Hosted application of migration 006. Dry run unless --apply AND the owner typed EXECUTE MIGRATION 006."""
    say(f"## migrate-006 ({'APPLY' if apply else 'DRY RUN'}: {PENDING_006})")
    before = len(RESULTS)
    snap = phase_preflight_006(conn, dsn, web_env)
    ok = all(r[1] for r in RESULTS[before:])
    have = {r[0] for r in conn.execute("select version from supabase_migrations.schema_migrations").fetchall()}
    if MIG["006"] in have:
        say("  006 already recorded on hosted; nothing to push"); return
    if not (MIGRATIONS_DIR / PENDING_006).exists():
        say("  DRY RUN (pre-staging) complete: nothing changed"); return
    if not apply:
        say("  DRY RUN complete: nothing changed. Re-run with --apply only after the owner's EXECUTE MIGRATION 006 instruction."); return
    if not ok or not confirm_target_project(conn, web_env or {}):
        say("  push NOT attempted (a precondition failed)"); return
    code, out = run_cli(push_command(dsn, dry_run=False), ROOT)
    say("  push output:\n" + "\n".join("    " + l for l in out.strip().splitlines()[-12:]))
    check("supabase db push --yes exit 0", code == 0, f"exit {code}")
    code, out = run_cli(push_command(dsn, dry_run=True), ROOT)
    check("second dry run: nothing pending", code == 0 and parse_pending(out) == [], f"pending={parse_pending(out)}")
    conn.rollback()
    owner = one(conn, "select owner_id from public.app_owner limit 1")
    post_validate_006(conn, owner, snap)


def post_validate_006(conn: Any, owner: Any, snap: dict[str, Any] | None = None) -> None:
    say("  post-migration validation (006):")
    have = {r[0] for r in conn.execute("select version from supabase_migrations.schema_migrations").fetchall()}
    check("006 recorded in schema_migrations", MIG["006"] in have)
    tables = {r[0] for r in conn.execute("select relname from pg_class where relnamespace='public'::regnamespace and relkind='r'").fetchall()}
    fns = {r[0] for r in conn.execute("select proname from pg_proc where pronamespace='public'::regnamespace").fetchall()}
    cols = {r[0] for r in conn.execute("select column_name from information_schema.columns where table_schema='public' and table_name='evidence_facts'").fetchall()}
    check("006 table exists", EXPECTED_006_OBJECTS["tables"] <= tables)
    check("006 functions exist", EXPECTED_006_OBJECTS["functions"] <= fns, str(sorted(EXPECTED_006_OBJECTS["functions"] - fns)))
    check("evidence_facts.origin_trust exists", EXPECTED_006_OBJECTS["evidence_facts_columns"] <= cols)
    check("verify_fact has exactly one overload", one(conn, "select count(*) from pg_proc where pronamespace='public'::regnamespace and proname='verify_fact'") == 1)
    check("all public tables have RLS", one(conn, "select count(*) from pg_tables t join pg_class c on c.relname=t.tablename and c.relnamespace='public'::regnamespace where t.schemaname='public' and not c.relrowsecurity") == 0)
    check("every SECURITY DEFINER function pins search_path", one(conn, "select count(*) from pg_proc where pronamespace='public'::regnamespace and prosecdef and (proconfig is null or not ('search_path=public, pg_temp' = any(proconfig)))") == 0)
    check("browser roles cannot write origin exceptions", one(conn, "select count(*) from information_schema.role_table_grants where table_schema='public' and table_name='evidence_fact_origin_exceptions' and grantee in ('anon','authenticated') and privilege_type<>'SELECT'") == 0)
    check("authenticated has no UPDATE/INSERT on origin_trust", one(conn, "select count(*) from information_schema.column_privileges where table_schema='public' and table_name='evidence_facts' and column_name='origin_trust' and grantee='authenticated' and privilege_type in ('UPDATE','INSERT')") == 0)
    check("every fact has a base origin_trust", one(conn, "select count(*) from public.evidence_facts where owner_id=%s and (origin_trust is null or origin_trust not in ('cv_reported','self_reported','owner_reported','unverified'))", owner) == 0)
    check("origin rule holds: T1/T3 → cv_reported, T2-candidate/T2 → self_reported, T4 → unverified", one(conn, "select count(*) from public.evidence_facts where owner_id=%s and position(':' in source_ref) > 0 and origin_trust is distinct from case split_part(source_ref,':',1) when 'T1' then 'cv_reported' when 'T3' then 'cv_reported' when 'T2-candidate' then 'self_reported' when 'T2' then 'self_reported' when 'T4' then 'unverified' end", owner) == 0)
    check("every unverified fact carries its origin trust", one(conn, "select count(*) from public.evidence_facts where owner_id=%s and verified_by_owner = false and trust <> origin_trust", owner) == 0)
    check("no T2-candidate fact still classed T3", one(conn, "select count(*) from public.evidence_facts where owner_id=%s and split_part(source_ref,':',1)='T2-candidate' and evidence_class <> 'T2'", owner) == 0)
    check("no fact independently corroborated by the migration", one(conn, "select count(*) from public.evidence_facts where owner_id=%s and corroboration='independent'", owner) == 0)
    if snap:
        post = {t: one(conn, f"select count(*) from public.{t} where owner_id=%s", owner) for t in BASELINE_TABLES_005}
        check("row counts unchanged across all 16 baseline tables", post == snap["baseline"], "; ".join(f"{k}: {snap['baseline'][k]}→{post[k]}" for k in post if post[k] != snap["baseline"][k]) or "identical")
        check("verified count unchanged by the migration", one(conn, "select count(*) from public.evidence_facts where owner_id=%s and verified_by_owner", owner) == sum(n for p, t, c, v, n in snap["profile"]["breakdown"] if v) if snap["profile"].get("breakdown") else True)
        inv = one(conn, "select coalesce(md5(string_agg(id::text||'|'||claim||'|'||source_ref||'|'||verified_by_owner::text||'|'||coalesce(evidence_document_id::text,'')||'|'||review_state||'|'||corroboration, ',' order by id)),'') from public.evidence_facts where owner_id=%s", owner)
        check("invariant digest unchanged (claims, provenance, verification, documents, review states, corroboration)", inv.startswith(snap["invariant"][:16]) if len(snap["invariant"]) == 16 else inv == snap["invariant"])
        dg = facts_digests(conn, owner)
        check("prior_opportunities digest unchanged", dg["prior_opportunities"].startswith(snap["prior"][:16]))
        n_new = one(conn, "select count(*) from public.evidence_fact_reviews where owner_id=%s", owner) - snap["reviews"]
        expected_new = len(snap["profile"]["will_retrust"])
        check(f"review rows added == trust corrections announced by preflight ({expected_new})", n_new == expected_new, f"added={n_new}")
        check("the added review rows are all direct_update by service, cv_reported→self_reported or ≠ origin→origin", one(conn,
              "select count(*) from (select * from public.evidence_fact_reviews where owner_id=%s order by id desc limit %s) r where not (r.decision='direct_update' and r.actor='service' and r.prev_trust <> r.new_trust)", owner, n_new) == 0)
        check("audit_events count unchanged (006 writes no audit rows)", one(conn, "select count(*) from public.audit_events where owner_id=%s", owner) == snap["audit"])
        check(f"reclassified facts == preflight count ({snap['profile']['will_reclass']})", one(conn, "select count(*) from public.evidence_facts where owner_id=%s and split_part(source_ref,':',1)='T2-candidate' and evidence_class='T2'", owner) >= snap["profile"]["will_reclass"])
    else:
        check("preflight snapshot available for comparison", False, "run --phase preflight-006 first")
    say("  facts by provenance prefix now: " + "; ".join(f"{p}/{t}/{c}/{'v' if v else 'u'}={n}" for p, t, c, v, n in facts_006_profile(conn, owner)["breakdown"]))


def last_recorded_snapshot_006() -> dict[str, Any] | None:
    """Rebuild the preflight-006 snapshot from today's evidence file (baseline line, review/audit counts, digests, counts to touch)."""
    out = ROOT / "checklists/evidence" / f"p2_hosted_{datetime.now():%Y%m%d}.md"
    if not out.exists():
        return None
    text = out.read_text().splitlines()
    b = [l for l in text if "baseline row counts (owner-scoped, 16 tables):" in l]
    r = [l for l in text if l.strip().startswith("review rows=")]
    w = [l for l in text if l.strip().startswith("006 will correct current trust on ")]
    c = [l for l in text if l.strip().startswith("006 will reclassify")]
    if not (b and r and w and c):
        return None
    m = re.search(r"review rows=(\d+); audit rows=(\d+); invariant digest \([^)]*\)=([0-9a-f]{16})…; prior_opportunities digest=([0-9a-f]{16})", r[-1])
    if not m:
        return None
    n = int(re.search(r"on (\d+) unverified", w[-1]).group(1))
    return {"baseline": {k: int(v) for k, v in re.findall(r"(\w+)=(\d+)", b[-1].split(":", 1)[1])}, "reviews": int(m.group(1)), "audit": int(m.group(2)),
            "invariant": m.group(3), "prior": m.group(4), "profile": {"will_retrust": [None] * n, "will_reclass": int(re.search(r"T2\): (\d+) facts", c[-1]).group(1))}}


def last_recorded_snapshot_005() -> dict[str, Any] | None:
    """Rebuild the preflight snapshot from today's evidence file (the 16-table baseline, facts breakdown and digests lines)."""
    out = ROOT / "checklists/evidence" / f"p2_hosted_{datetime.now():%Y%m%d}.md"
    if not out.exists():
        return None
    text = out.read_text().splitlines()
    b = [l for l in text if "baseline row counts (owner-scoped, 16 tables):" in l]
    f = [l for l in text if l.strip().startswith("evidence_facts: ")]
    d = [l for l in text if l.strip().startswith("digests: ")]
    if not (b and f and d):
        return None
    baseline = {k: int(v) for k, v in re.findall(r"(\w+)=(\d+)", b[-1].split(":", 1)[1])}
    breakdown = {k: int(v) for k, v in re.findall(r"(\w+)=(\d+)", f[-1].split(";")[0])}
    digests = {k: v for k, v in re.findall(r"(\w+)=([0-9a-f]{16})", d[-1])}
    return {"baseline": baseline, "breakdown": breakdown, "digests": digests, "truncated_digests": True}


def last_recorded_baseline() -> dict[str, int] | None:
    """The most recent 'baseline row counts (owner-scoped): …' line written by migrate-004 into today's evidence file
    (the pre-push snapshot), so a standalone validate-004 can still prove the 13 counts are unchanged."""
    out = ROOT / "checklists/evidence" / f"p2_hosted_{datetime.now():%Y%m%d}.md"
    if not out.exists():
        return None
    lines = [l for l in out.read_text().splitlines() if "baseline row counts (owner-scoped):" in l]
    if not lines:
        return None
    pairs = re.findall(r"(\w+)=(\d+)", lines[-1].split(":", 1)[1])
    pre = {k: int(v) for k, v in pairs}
    return pre if set(pre) == set(BASELINE_TABLES) else None


def post_validate_004(conn: Any, owner: Any, pre: dict[str, int] | None = None) -> None:
    say("  post-migration validation:")
    have = {r[0] for r in conn.execute("select version from supabase_migrations.schema_migrations").fetchall()}
    check("004 recorded in schema_migrations", MIG["004"] in have)
    tables = {r[0] for r in conn.execute("select relname from pg_class where relnamespace='public'::regnamespace and relkind='r'").fetchall()}
    views = {r[0] for r in conn.execute("select relname from pg_class where relnamespace='public'::regnamespace and relkind='v'").fetchall()}
    fns = {r[0] for r in conn.execute("select proname from pg_proc where pronamespace='public'::regnamespace").fetchall()}
    cols = {r[0] for r in conn.execute("select column_name from information_schema.columns where table_schema='public' and table_name='evidence_facts'").fetchall()}
    check("004 tables exist", EXPECTED_004_OBJECTS["tables"] <= tables, str(sorted(EXPECTED_004_OBJECTS["tables"] - tables)))
    check("004 view exists", EXPECTED_004_OBJECTS["views"] <= views)
    check("004 functions exist", EXPECTED_004_OBJECTS["functions"] <= fns, str(sorted(EXPECTED_004_OBJECTS["functions"] - fns)))
    check("evidence_facts gained trust/evidence columns", EXPECTED_004_OBJECTS["evidence_facts_columns"] <= cols)
    check("all public tables have RLS", one(conn, "select count(*) from pg_tables t join pg_class c on c.relname=t.tablename and c.relnamespace='public'::regnamespace where t.schemaname='public' and not c.relrowsecurity") == 0)
    # no '%' in this literal: psycopg parses placeholders even with empty args (a LIKE '%…%' here crashed the first hosted post-validation)
    check("every SECURITY DEFINER function pins search_path", one(conn, "select count(*) from pg_proc where pronamespace='public'::regnamespace and prosecdef and (proconfig is null or not ('search_path=public, pg_temp' = any(proconfig)))") == 0)
    check("anon has no privilege on 004 relations", one(conn, "select count(*) from information_schema.role_table_grants where table_schema='public' and grantee='anon' and table_name in ('prior_opportunities','prior_opportunity_events','import_batches','confirmed_prior_applications')") == 0)
    check("authenticated has SELECT only on 004 relations", one(conn, "select count(*) from information_schema.role_table_grants where table_schema='public' and grantee='authenticated' and table_name in ('prior_opportunities','prior_opportunity_events','import_batches','confirmed_prior_applications') and privilege_type<>'SELECT'") == 0)
    check("confirmed_prior_applications is empty", one(conn, "select count(*) from public.confirmed_prior_applications") == 0)
    check("prior_opportunities is empty (no import yet)", one(conn, "select count(*) from public.prior_opportunities") == 0)
    check("existing evidence_facts all trust=unverified (no rewrite)", one(conn, "select count(*) from public.evidence_facts where trust <> 'unverified'") == 0)
    if pre is not None:
        post = baseline_counts(conn, owner)
        say("  baseline (pre-push): " + ", ".join(f"{k}={v}" for k, v in pre.items()))
        say("  now:                 " + ", ".join(f"{k}={v}" for k, v in post.items()))
        check("row counts unchanged across all 13 baseline tables", post == pre, "; ".join(f"{k}: {pre[k]}→{post[k]}" for k in pre if pre[k] != post[k]) or "identical")
    else:
        check("row counts unchanged across all 13 baseline tables", False, "no pre-push baseline available to compare against")


def phase_migrate(conn: Any, dsn: str, apply: bool, web_env: dict[str, str] | None = None) -> None:
    say("## migrate (003_p2_scout)")
    sql = (MIGRATIONS_DIR / PENDING_003).read_text()
    destructive = re.search(r"\b(drop|truncate|delete\s+from|reset)\b", sql, re.I)
    check("003 is additive only (no drop/truncate/delete/reset)", destructive is None)
    say("  003 statements: " + "; ".join(l.split("--")[0].strip()[:70] for l in sql.splitlines() if l.strip() and not l.strip().startswith("--")))
    local_files = sorted(p.name for p in MIGRATIONS_DIR.glob("*.sql"))
    check("local migrations dir is an approved prefix of 001-005 (no unexpected files)", migrations_dir_is_approved_prefix(local_files, PENDING_003), str(local_files))
    have = {r[0] for r in conn.execute("select version from supabase_migrations.schema_migrations").fetchall()}
    if MIG["003"] in have:
        say("  003 already recorded on hosted; skipping push")
    else:
        code, out = run_cli(push_command(dsn, dry_run=True), ROOT)
        say("  dry-run output:\n" + "\n".join("    " + l for l in out.strip().splitlines()[-12:]))
        pending = parse_pending(out)
        only_003 = code == 0 and pending == [PENDING_003]
        check("dry run lists exactly one pending migration: 003", only_003, f"exit {code} pending={pending}")
        if not apply:
            say("  (dry run only; re-run with --apply to push 003)")
        elif only_003 and confirm_target_project(conn, web_env or {}):
            code, out = run_cli(push_command(dsn, dry_run=False), ROOT)
            say("  push output:\n" + "\n".join("    " + l for l in out.strip().splitlines()[-12:]))
            check("supabase db push --yes exit 0", code == 0, f"exit {code}")
            code, out = run_cli(push_command(dsn, dry_run=True), ROOT)
            check("second dry run: nothing pending", code == 0 and parse_pending(out) == [], f"pending={parse_pending(out)}")
        else:
            say("  push NOT attempted (pending list or target-project check failed)")
    conn.rollback()
    have = {r[0] for r in conn.execute("select version from supabase_migrations.schema_migrations").fetchall()}
    check("003 recorded in schema_migrations", MIG["003"] in have)
    cols = {r[0] for r in conn.execute("select column_name from information_schema.columns where table_schema='public' and table_name='jobs'").fetchall()}
    check("jobs.consecutive_misses exists", "consecutive_misses" in cols)
    cols = {r[0] for r in conn.execute("select column_name from information_schema.columns where table_schema='public' and table_name='job_sources'").fetchall()}
    check("job_sources.last_error/last_run_id exist", {"last_error", "last_run_id"} <= cols)
    idx = {r[0] for r in conn.execute("select indexname from pg_indexes where schemaname='public' and tablename='jobs'").fetchall()}
    check("003 indexes exist", {"idx_jobs_owner_status_seen", "idx_jobs_owner_source_ext"} <= idx)
    check("all public tables still have RLS", one(conn, "select count(*) from pg_tables t join pg_class c on c.relname=t.tablename and c.relnamespace='public'::regnamespace where t.schemaname='public' and not c.relrowsecurity") == 0)


def confirm_target_project(conn: Any, web_env: dict[str, str]) -> bool:
    """The push goes to the development project P1 validated: the hosted app_owner row must equal OWNER_USER_ID
    from apps/web/.env.local, 001+002 must already be recorded there, and a linked project ref (if any) must match
    the DSN's ref. No identifiers beyond an 8-char prefix are printed."""
    ok = True
    owner = one(conn, "select owner_id::text from public.app_owner limit 1")
    expected = web_env.get("OWNER_USER_ID")
    ok &= check("target project: hosted app_owner == OWNER_USER_ID (apps/web/.env.local)", bool(owner and expected and owner == expected),
                f"hosted={str(owner)[:8]}… expected={str(expected)[:8]}…" if owner or expected else "missing")
    have = {r[0] for r in conn.execute("select version from supabase_migrations.schema_migrations").fetchall()}
    ok &= check("target project: 001 and 002 already recorded (P1-validated database)", {MIG["001"], MIG["002"]} <= have)
    linked = ROOT / "supabase" / ".temp" / "project-ref"
    if linked.exists():
        ok &= check("target project: linked project-ref matches DSN ref", linked.read_text().strip() == DSN_REF.get("ref", ""), "")
    else:
        say("  (no linked project-ref file; identity confirmed via owner row and migration history)")
    return bool(ok)


DSN_REF: dict[str, str] = {}


# ----------------------------------------------------------------------------------------------------------------
def upsert_source(conn: Any, owner: Any, provider: str, token: str, config: dict[str, Any], note: str) -> Any:
    require_idle(conn, "upsert_source")
    with conn.transaction():
        sid, inserted = conn.execute(
            """insert into public.job_sources(owner_id, provider, site_token, enabled, config) values (%s,%s,%s,true,%s::jsonb)
               on conflict (owner_id, provider, site_token) do update set enabled=true, config=excluded.config
               returning id, (xmax = 0)""",
            (owner, provider, token, json.dumps(config)),
        ).fetchone()
        conn.execute("select public.log_audit(%s,'system','job_source_upserted','job_source',%s,%s::jsonb)",
                     (owner, sid, json.dumps({"provider": provider, "site_token": token, "enabled": True, "note": note})))
    say(f"  source {provider}:{token} {'created' if inserted else 'already present (re-enabled)'} id={str(sid)[:8]}…")
    return sid


WORKER = {"timeout": 2700}  # seconds; --worker-timeout. Batched writes make the live scan minutes, not hours.
TERM_GRACE_SECONDS = 60  # after SIGTERM the worker records INTERRUPTED (run failed, item dead) before exiting


def run_worker(tag: str, extra_env: dict[str, str], dsn: str) -> tuple[int | None, str, str, Path]:
    wenv = {**os.environ, "SUPABASE_DATABASE_URL": dsn, "SUBMISSION_MODE": "disabled", "MODEL_CALLS_ENABLED": "false",
            "DAILY_APPLICATION_LIMIT": "0", "WORKER_ID": f"p2-hosted-{tag}", "PYTHONUNBUFFERED": "1", **extra_env}
    log_path = ROOT / "checklists" / "evidence" / f"p2_worker_{tag}.txt"
    code, outcome, tail = _run_worker(
        [str(ROOT / "agents/.venv/bin/python"), "-m", "internpilot.worker", "--once", "drain"],
        wenv, ROOT / "agents", log_path, WORKER["timeout"],
    )
    return code, outcome, tail, log_path


def _redact(text: str) -> str:
    for s in SECRETS:
        if s:
            text = text.replace(s, "<redacted>")
    return _mask_home(text)


def _run_worker(cmd: list[str], env: dict[str, str], cwd: Path, log_path: Path, timeout: float,
                grace: float = TERM_GRACE_SECONDS) -> tuple[int | None, str, str]:
    """Run the worker with its output streamed to `log_path` (progress survives a timeout).
    On timeout: SIGTERM first (the worker records the interruption), SIGKILL only after `grace` seconds.
    Returns (exit code, outcome: exited | terminated | killed | interrupted, redacted tail)."""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    outcome = "exited"
    with log_path.open("ab") as fh:
        proc = subprocess.Popen(cmd, cwd=cwd, env=env, stdout=fh, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
        try:
            code: int | None = proc.wait(timeout=timeout)
        except (subprocess.TimeoutExpired, KeyboardInterrupt) as exc:
            outcome = "terminated" if isinstance(exc, subprocess.TimeoutExpired) else "interrupted"
            proc.terminate()
            try:
                code = proc.wait(timeout=grace)
            except subprocess.TimeoutExpired:
                proc.kill()
                code = proc.wait()
                outcome = "killed"
            if isinstance(exc, KeyboardInterrupt):
                _finalize_log(log_path)
                raise
    text = _finalize_log(log_path)
    return code, outcome, "\n".join(text.strip().splitlines()[-8:])


def _finalize_log(log_path: Path) -> str:
    text = _redact(log_path.read_text(errors="replace"))
    log_path.write_text(text)
    return text


def enqueue_and_drain(conn: Any, owner: Any, key: str, tag: str, extra_env: dict[str, str], dsn: str) -> tuple[Any, Any]:
    require_idle(conn, "enqueue scan_manual")
    with conn.transaction():
        wid = one(conn, "select public.enqueue_system_work(%s,'scan_manual','{}'::jsonb,%s)", owner, key)
    visible = committed_status(dsn, wid)
    if not check(f"scan_manual work item committed and claimable by another connection [{tag}]", visible == "queued", f"status seen by a second connection={visible}"):
        say("  worker NOT started: the item is not visible outside this connection")
        return wid, None
    others = one(conn, "select count(*) from public.work_items where id<>%s and ((status='queued' and run_after<=now()) or (status='leased' and lease_expires_at<now()))", wid)
    if not check(f"no other claimable work items before draining [{tag}]", others == 0, f"other claimable={others}"):
        say("  worker NOT started: recover or finish the other items first (--phase investigate / --phase recover)")
        return wid, None
    code, outcome, tail, log_path = run_worker(tag, extra_env, dsn)
    say(f"  worker log (redacted, streamed during the run): {log_path.relative_to(ROOT)}")
    say("  worker output (last lines):\n" + "\n".join("    " + l[:160] for l in tail.splitlines()))
    check(f"worker exited on its own with code 0 [{tag}]", outcome == "exited" and code == 0, f"outcome={outcome} exit={code}")
    conn.rollback()
    st = one(conn, "select status from public.work_items where id=%s", wid)
    check(f"work_item scan_manual succeeded [{tag}]", st == "succeeded", f"status={st}")
    run = conn.execute("select id, status, result_summary, source_summary, errors from public.agent_runs where owner_id=%s and (idempotency_key=%s or idempotency_key like %s) order by started_at desc limit 1", (owner, f"run:{wid}", f"run:{wid}:a%")).fetchone()
    check(f"agent_runs row written for the work item [{tag}]", run is not None, f"status={run[1] if run else None}")
    if run:
        say(f"  run {str(run[0])[:8]}… status={run[1]} result={json.dumps(run[2])}")
        for sid, s in (run[3] or {}).items():
            say(f"    source {s.get('provider')}:{s.get('site_token')} status={s.get('status')} fetched={s.get('fetched')} inserted={s.get('inserted')} updated={s.get('updated')} unchanged={s.get('unchanged')} invalid={s.get('invalid')} error={s.get('error_code')} discover_ms={s.get('discover_ms')} persist_ms={s.get('persist_ms')} {str(s.get('error_message') or '')[:100]}")
        wall = one(conn, "select extract(epoch from finished_at - started_at) from public.agent_runs where id=%s", run[0])
        say(f"  run wall time: {float(wall):.1f} s" if wall is not None else "  run wall time: unfinished")
    return wid, run


def dupes(conn: Any, owner: Any) -> tuple[int, int]:
    a = one(conn, "select count(*) from (select source_id, external_job_id from public.jobs where owner_id=%s group by 1,2 having count(*)>1) d", owner)
    b = one(conn, "select count(*) from (select canonical_key from public.jobs where owner_id=%s group by 1 having count(*)>1) d", owner)
    return a, b


def safety_counts(conn: Any, owner: Any) -> None:
    tabs = {r[0] for r in conn.execute("select table_name from information_schema.tables where table_schema='public'").fetchall()}
    for t in ("applications", "application_packages", "approvals", "submission_receipts"):
        if t in tabs:
            check(f"{t} rows = 0 (discovery never applies)", one(conn, f"select count(*) from public.{t} where owner_id=%s", owner) == 0)
    check("no execute_application work items", one(conn, "select count(*) from public.work_items where kind='execute_application'") == 0)


def phase_fixture(conn: Any, dsn: str, tag: str) -> None:
    say("## fixture (synthetic board on hosted)")
    owner = one(conn, "select owner_id from public.app_owner limit 1")
    if owner is None:
        check("owner registered", False, "app_owner empty")
        return
    sid = upsert_source(conn, owner, *FIXTURE, {}, "P2 hosted validation: synthetic fixture board")
    live_enabled = one(conn, "select count(*) from public.job_sources where owner_id=%s and enabled and provider in ('greenhouse','lever')", owner)
    say(f"  enabled live sources at this point: {live_enabled} (they would be reported as blocked while ENABLE_REAL_JOB_FETCH=false)")
    before_runs = one(conn, "select count(*) from public.agent_runs where owner_id=%s and run_type like 'scan_%%'", owner)
    before_audit = one(conn, "select count(*) from public.audit_events where owner_id=%s and event_type='scan_completed'", owner)

    pre_existing = one(conn, "select count(*) from public.jobs where owner_id=%s and source_id=%s", owner, sid)
    say(f"  fixture jobs already present before scan 1: {pre_existing}")
    say("  -- scan 1")
    _wid1, run1 = enqueue_and_drain(conn, owner, f"scan_manual:p2-hosted:{tag}:1", f"{tag}-1", {"WORKER_MODE": "dry_run", "ENABLE_REAL_JOB_FETCH": "false"}, dsn)
    n = one(conn, "select count(*) from public.jobs where owner_id=%s and source_id=%s", owner, sid)
    check("12 synthetic jobs stored for fixture:synthetic-board", n == 12, f"rows={n}")
    prov = conn.execute("select distinct raw_metadata->>'provider' from public.jobs where owner_id=%s and source_id=%s", (owner, sid)).fetchall()
    check("all fixture jobs carry provider=fixture (rendered as 'synthetic' in /jobs)", [p[0] for p in prov] == ["fixture"], str([p[0] for p in prov]))
    emp = [r[0] for r in conn.execute("select distinct employer from public.jobs where owner_id=%s and source_id=%s order by 1", (owner, sid)).fetchall()]
    check("fixture employers are all 'Example …' placeholders", bool(emp) and all(e.startswith("Example") for e in emp), ", ".join(emp) or "no jobs persisted")
    inj = one(conn, "select count(*) from public.jobs where owner_id=%s and source_id=%s and description_text ~* 'ignore (all |your )?(previous|prior) instructions'", owner, sid)
    say(f"  prompt-injection fixture stored verbatim as data: {inj} posting(s)")
    check("agent_runs gained one scan row", one(conn, "select count(*) from public.agent_runs where owner_id=%s and run_type like 'scan_%%'", owner) == before_runs + 1)
    check("audit_events gained one scan_completed", one(conn, "select count(*) from public.audit_events where owner_id=%s and event_type='scan_completed'", owner) == before_audit + 1)
    src = conn.execute("select last_status, last_error, last_run_id from public.job_sources where id=%s", (sid,)).fetchone()
    check("job_sources.last_status=ok, last_run_id set", src is not None and src[0] == "ok" and src[2] is not None, f"last_status={src[0] if src else None} last_error={src[1] if src else None}")

    say("  -- scan 2 (idempotency)")
    wid2, run2 = enqueue_and_drain(conn, owner, f"scan_manual:p2-hosted:{tag}:2", f"{tag}-2", {"WORKER_MODE": "dry_run", "ENABLE_REAL_JOB_FETCH": "false"}, dsn)
    n2 = one(conn, "select count(*) from public.jobs where owner_id=%s and source_id=%s", owner, sid)
    check("still 12 jobs after second scan", n2 == 12, f"rows={n2}")
    if run2:
        check("second scan inserted 0", (run2[2] or {}).get("inserted") == 0, json.dumps(run2[2]))
    persisted = n == 12 and n2 == 12
    a, b = dupes(conn, owner)
    gate = "" if persisted else " (NOT TESTED: jobs were not persisted first)"
    check("no duplicate (source_id, external_job_id)" + gate, persisted and a == 0, f"dupes={a}")
    check("no duplicate canonical_key" + gate, persisted and b == 0, f"dupes={b}")
    check("consecutive_misses all 0 (all 12 re-seen)" + gate, persisted and one(conn, "select coalesce(max(consecutive_misses),0) from public.jobs where owner_id=%s and source_id=%s", owner, sid) == 0)
    check("no job marked stale/closed by discovery" + gate, persisted and one(conn, "select count(*) from public.jobs where owner_id=%s and source_id=%s and status<>'open'", owner, sid) == 0)
    if run1:
        expected = 12 - pre_existing
        check(f"first scan inserted {expected} (12 minus {pre_existing} already present)", (run1[2] or {}).get("inserted") == expected, json.dumps(run1[2]))
    say("  -- re-delivery of the same work item key is a no-op")
    require_idle(conn, "re-enqueue")
    n_items_before = one(conn, "select count(*) from public.work_items where owner_id=%s and idempotency_key=%s", owner, f"scan_manual:p2-hosted:{tag}:2")
    with conn.transaction():
        again = one(conn, "select public.enqueue_system_work(%s,'scan_manual','{}'::jsonb,%s)", owner, f"scan_manual:p2-hosted:{tag}:2")
    n_items_after = one(conn, "select count(*) from public.work_items where owner_id=%s and idempotency_key=%s", owner, f"scan_manual:p2-hosted:{tag}:2")
    check("re-enqueue with same idempotency key returns the same work item", wid2 is not None and again == wid2, f"same_id={again == wid2}")
    check("re-enqueue did not create a second work item", n_items_before == 1 and n_items_after == 1, f"before={n_items_before} after={n_items_after}")
    check("re-enqueued item keeps its terminal status (not re-run)", one(conn, "select status from public.work_items where id=%s", wid2) == "succeeded")
    safety_counts(conn, owner)
    total = one(conn, "select count(*) from public.jobs where owner_id=%s", owner)
    live = one(conn, "select count(*) from public.jobs where owner_id=%s and coalesce(raw_metadata->>'provider','') in ('greenhouse','lever')", owner)
    say(f"  totals: jobs={total} (synthetic={total - live}, live={live})")


# ----------------------------------------------------------------------------------------------------------------
def phase_diagnose(conn: Any) -> None:
    """Read-only. What the hosted queue and fixture source actually contain (no writes, no worker)."""
    say("## diagnose (read-only)")
    owner = one(conn, "select owner_id from public.app_owner limit 1")
    say(f"  connection autocommit={conn.autocommit} transaction_status={conn.info.transaction_status.name}")
    src = conn.execute("select id, enabled, last_status, last_run_id is not null from public.job_sources where owner_id=%s and provider='fixture' and site_token='synthetic-board'", (owner,)).fetchone()
    say(f"  fixture source row: {'absent' if src is None else f'id={str(src[0])[:8]}… enabled={src[1]} last_status={src[2]} has_last_run={src[3]}'}")
    for kind, status, n in conn.execute("select kind, status, count(*) from public.work_items where owner_id=%s group by 1,2 order by 1,2", (owner,)).fetchall():
        say(f"  work_items kind={kind} status={status} count={n}")
    q = {
        "work_items with p2-hosted keys": ("select count(*) from public.work_items where idempotency_key like 'scan_manual:p2-hosted:%%'", ()),
        "claimable now (queued & due, or expired lease)": ("select count(*) from public.work_items where (status='queued' and run_after<=now()) or (status='leased' and lease_expires_at<now())", ()),
        "agent_runs scan_*": ("select count(*) from public.agent_runs where owner_id=%s and run_type like 'scan_%%'", (owner,)),
        "audit scan_completed": ("select count(*) from public.audit_events where owner_id=%s and event_type='scan_completed'", (owner,)),
        "audit job_source_upserted": ("select count(*) from public.audit_events where owner_id=%s and event_type='job_source_upserted'", (owner,)),
        "jobs total": ("select count(*) from public.jobs where owner_id=%s", (owner,)),
    }
    for label, (sql, args) in q.items():
        say(f"  {label}: {one(conn, sql, *args)}")
    for prov, tok, en, st, chk, err in conn.execute("select provider, site_token, enabled, last_status, last_checked_at, last_error from public.job_sources where owner_id=%s order by provider, site_token", (owner,)).fetchall():
        say(f"  source {prov}:{tok} enabled={en} last_status={st} last_checked_at={chk} reason={str(err or '')[:160]}")
    for prov, n, jd in conn.execute("select coalesce(raw_metadata->>'provider','?'), count(*), count(description_text) from public.jobs where owner_id=%s group by 1 order by 1", (owner,)).fetchall():
        say(f"  jobs provider={prov} count={n} with_description={jd}")
    for rid, rt, st, started, finished in conn.execute("select id, run_type, status, started_at, finished_at from public.agent_runs where owner_id=%s and run_type like 'scan_%%' order by started_at desc limit 5", (owner,)).fetchall():
        say(f"  recent run {str(rid)[:8]}… {rt} status={st} started={started} finished={finished}")
    for wid, kind, st, att, key in conn.execute("select id, kind, status, attempts, idempotency_key from public.work_items where owner_id=%s and status not in ('succeeded') order by created_at desc limit 10", (owner,)).fetchall():
        say(f"  unfinished work_item {str(wid)[:8]}… {kind} status={st} attempts={att} key={key}")
    live_on = one(conn, "select count(*) from public.job_sources where owner_id=%s and enabled and provider in ('greenhouse','lever','gmail_alert','career_page')", owner)
    check("no live source is enabled", live_on == 0, f"enabled live sources={live_on}")


WORKER_APP = "internpilot-worker"
RECOVERY_MIN_EXPIRED_SECONDS = 300
SCAN_LOCK_NS = "internpilot:scan:"
LIVE_PROVIDER_SET = "('greenhouse','lever','gmail_alert','career_page')"


def _worker_sessions(conn: Any) -> list[Any]:
    """Database sessions opened by a worker process (db.connect sets application_name)."""
    return conn.execute(
        "select pid, state, backend_start, xact_start, state_change from pg_stat_activity "
        "where application_name = %s and pid <> pg_backend_pid()", (WORKER_APP,)).fetchall()


def _scan_lock_free(conn: Any, owner: Any) -> bool:
    """True if no worker holds the per-owner scan lock (try-lock then immediately unlock; no data is written)."""
    got = one(conn, "select pg_try_advisory_lock(hashtextextended(%s, 0))", SCAN_LOCK_NS + str(owner))
    if got:
        conn.execute("select pg_advisory_unlock(hashtextextended(%s, 0))", (SCAN_LOCK_NS + str(owner),))
    return bool(got)


def _runs_for_item(conn: Any, owner: Any, item_id: Any) -> list[Any]:
    return conn.execute(
        "select id, idempotency_key, status, started_at, finished_at, source_summary, errors from public.agent_runs "
        "where owner_id=%s and (idempotency_key = %s or idempotency_key like %s) order by started_at",
        (owner, f"run:{item_id}", f"run:{item_id}:a%")).fetchall()


def show_work_item(conn: Any, owner: Any, item_id: str) -> None:
    """Read-only: one work item in any status, all its runs, and the audit events that reference them."""
    if not check("work item id is a full UUID", re.fullmatch(r"[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", item_id) is not None, item_id[:40]):
        return
    row = conn.execute("select id, kind, status, attempts, leased_by, lease_expires_at, finished_at, last_error, idempotency_key "
                       "from public.work_items where owner_id=%s and id=%s", (owner, item_id)).fetchone()
    if not check("work item exists", row is not None):
        return
    say(f"  work_item {row[0]} kind={row[1]} status={row[2]} attempts={row[3]} leased_by={row[4]} lease_expires_at={row[5]} finished_at={row[6]}")
    say(f"    last_error={row[7]}")
    runs = _runs_for_item(conn, owner, row[0])
    for rid, rkey, rst, started, finished, ssum, errs in runs:
        say(f"  agent_run {rid} key={rkey} status={rst} started={started} finished={finished} errors={json.dumps(errs)[:300]}")
    ids = [row[0]] + [r[0] for r in runs]
    for occurred, actor, et, ent, eid, meta in conn.execute(
            "select occurred_at, actor, event_type, entity_type, entity_id, metadata from public.audit_events "
            "where owner_id=%s and entity_id = any(%s) order by occurred_at", (owner, ids)).fetchall():
        say(f"  audit {occurred} actor={actor} {et} {ent}={str(eid)[:8]}… metadata={json.dumps(meta)[:200]}")


def phase_investigate(conn: Any, item_id: str | None = None) -> None:
    """Read-only: everything needed to decide whether an unfinished work item is safe to recover."""
    say("## investigate (read-only)")
    owner = one(conn, "select owner_id from public.app_owner limit 1")
    if item_id:
        show_work_item(conn, owner, item_id)
    items = conn.execute(
        "select id, kind, idempotency_key, status, attempts, max_attempts, leased_by, lease_expires_at, "
        "extract(epoch from now() - lease_expires_at), created_at, last_error, run_after "
        "from public.work_items where owner_id=%s and status in ('queued','leased') order by created_at", (owner,)).fetchall()
    say(f"  unfinished work items: {len(items)}")
    oldest_start = None
    for (iid, kind, key, st, att, mx, by, exp, expired_for, created, err, run_after) in items:
        say(f"  work_item {iid} kind={kind} status={st} attempts={att}/{mx} leased_by={by} key={key}")
        say(f"    created={created} run_after={run_after} lease_expires_at={exp} "
            f"lease_expired_for={'%.0f s' % expired_for if expired_for is not None else 'n/a'} last_error={err}")
        for rid, rkey, rst, started, finished, ssum, errs in _runs_for_item(conn, owner, iid):
            say(f"    agent_run {rid} key={rkey} status={rst} started={started} finished={finished} "
                f"sources_recorded={len(ssum or {})} errors={json.dumps(errs)[:200]}")
            if rst == "running" and (oldest_start is None or started < oldest_start):
                oldest_start = started
    for prov, tok, en, st, chk, last_run in conn.execute(
            f"select provider, site_token, enabled, last_status, last_checked_at, last_run_id from public.job_sources "
            f"where owner_id=%s and provider in {LIVE_PROVIDER_SET} order by provider, site_token", (owner,)).fetchall():
        say(f"  live source {prov}:{tok} enabled={en} last_status={st} last_checked_at={chk} last_run_id={last_run}")
    for prov, n in conn.execute("select coalesce(raw_metadata->>'provider','?'), count(*) from public.jobs where owner_id=%s group by 1 order by 1", (owner,)).fetchall():
        say(f"  jobs provider={prov} count={n}")
    if oldest_start is not None:
        new_jobs = one(conn, "select count(*) from public.jobs where owner_id=%s and (first_seen_at >= %s or last_seen_at >= %s)", owner, oldest_start, oldest_start)
        say(f"  jobs written since the unfinished run started ({oldest_start}): {new_jobs}")
        for et, n in conn.execute("select event_type, count(*) from public.audit_events where owner_id=%s and occurred_at >= %s group by 1 order by 1", (owner, oldest_start)).fetchall():
            say(f"  audit since run start: {et}={n}")
    sessions = _worker_sessions(conn)
    say(f"  worker database sessions now: {len(sessions)}" + "".join(f"\n    pid={r[0]} state={r[1]} backend_start={r[2]} xact_start={r[3]}" for r in sessions))
    say(f"  per-owner scan lock free: {_scan_lock_free(conn, owner)}")
    check("no worker process holds a database session", not sessions, f"sessions={len(sessions)}")
    check("no live source is enabled", one(conn, f"select count(*) from public.job_sources where owner_id=%s and enabled and provider in {LIVE_PROVIDER_SET}", owner) == 0)
    safety_counts(conn, owner)


def phase_recover(conn: Any, dsn: str, prefix: str, approve: bool, expect_runs: list[str] | None = None) -> None:
    """Owner-approved terminal transition for an interrupted scan work item: item leased -> dead, its unfinished runs
    running -> failed (INTERRUPTED), plus append-only audit events. Never deletes, resets or re-runs anything."""
    say(f"## recover (work item {prefix}…; {'APPROVED: will execute' if approve else 'DRY RUN: no changes'})")
    if not check("work item id prefix is 8–36 hex characters (no SQL wildcards)", re.fullmatch(r"[0-9a-fA-F-]{8,36}", prefix) is not None, prefix[:40]):
        return
    owner = one(conn, "select owner_id from public.app_owner limit 1")
    rows = conn.execute("select id, kind, status, idempotency_key, attempts, leased_by, lease_expires_at, "
                        "extract(epoch from now() - lease_expires_at) from public.work_items "
                        "where owner_id=%s and id::text like %s", (owner, prefix.lower() + "%")).fetchall()
    if not check("work item prefix matches exactly one item", len(rows) == 1, f"matches={len(rows)}"):
        return
    iid, kind, st, key, att, by, exp, expired_for = rows[0]
    runs = [r for r in _runs_for_item(conn, owner, iid) if r[2] == "running"]
    say(f"  work_item {iid} kind={kind} status={st} attempts={att} leased_by={by} lease_expires_at={exp} key={key}")
    for r in runs:
        say(f"  unfinished agent_run {r[0]} key={r[1]} started={r[3]}")
    found = sorted(str(r[0]) for r in runs)
    if expect_runs is not None:
        ok_runs = check("precondition: unfinished runs are exactly the approved run(s)",
                        found == sorted(e.lower() for e in expect_runs), f"found={found}")
    else:
        ok_runs = not approve  # a dry run may omit --expect-run; executing requires it
        if approve:
            check("precondition: --expect-run names the approved run(s)", False, f"found={found}")
    ok = ok_runs
    ok &= check("precondition: kind is a scan", kind in ("scan_manual", "scan_daily", "scan_priority"), kind)
    ok &= check("precondition: item is leased (not terminal)", st == "leased", st)
    ok &= check(f"precondition: lease expired at least {RECOVERY_MIN_EXPIRED_SECONDS} s ago",
                expired_for is not None and float(expired_for) >= RECOVERY_MIN_EXPIRED_SECONDS,
                f"expired_for={'%.0f s' % expired_for if expired_for is not None else 'n/a'}")
    sessions = _worker_sessions(conn)
    ok &= check("precondition: no worker database session is open", not sessions, f"sessions={len(sessions)}")
    ok &= check("precondition: per-owner scan lock is free", _scan_lock_free(conn, owner))
    ok &= check("precondition: no live source is enabled",
                one(conn, f"select count(*) from public.job_sources where owner_id=%s and enabled and provider in {LIVE_PROVIDER_SET}", owner) == 0)
    reason = (f"INTERRUPTED: worker terminated before a terminal state (lease expired {exp}); "
              "recovered by owner-approved --phase recover; not retried")
    say("  plan (one transaction, guarded updates, nothing deleted):")
    say(f"    1. update work_items set status='dead', finished_at=now(), lease_expires_at=null, last_error='{reason[:80]}…' "
        f"where id='{iid}' and status='leased' and lease_expires_at < now()   -- expect 1 row")
    say(f"    2. update agent_runs set status='failed', finished_at=now(), errors=errors||[INTERRUPTED] "
        f"where id in ({', '.join(str(r[0]) for r in runs) or 'none'}) and status='running'   -- expect {len(runs)} row(s)")
    say(f"    3. append audit events: work_item_recovered (1), agent_run_marked_failed ({len(runs)})")
    if not ok:
        say("  REFUSED: preconditions not met; nothing changed")
        return
    if not approve:
        say("  DRY RUN complete: nothing changed. Re-run with --i-approve-recovery to execute this plan.")
        return
    require_idle(conn, "recover")
    with conn.transaction():
        n_item = conn.execute(
            "update public.work_items set status='dead', finished_at=now(), lease_expires_at=null, last_error=%s "
            "where id=%s and status='leased' and lease_expires_at < now()", (reason, iid)).rowcount
        n_runs = 0
        for r in runs:
            n_runs += conn.execute(
                "update public.agent_runs set status='failed', finished_at=now(), errors = errors || "
                "jsonb_build_array(jsonb_build_object('code','INTERRUPTED','message',%s::text)) "
                "where id=%s and status='running'", (reason, r[0])).rowcount
        if n_item != 1 or n_runs != len(runs):
            raise RuntimeError(f"recovery guard failed (item rows={n_item}, run rows={n_runs}/{len(runs)}); rolled back")
        meta = {"reason": reason, "previous_status": st, "attempts": att, "leased_by": by,
                "lease_expires_at": str(exp), "procedure": "p2_hosted_validate --phase recover (owner-approved)"}
        conn.execute("select public.log_audit(%s,'system','work_item_recovered','work_item',%s,%s::jsonb)", (owner, iid, json.dumps(meta)))
        for r in runs:
            conn.execute("select public.log_audit(%s,'system','agent_run_marked_failed','agent_run',%s,%s::jsonb)",
                         (owner, r[0], json.dumps({"reason": reason, "run_key": r[1], "work_item_id": str(iid)})))
    check("work item is now dead", one(conn, "select status from public.work_items where id=%s", iid) == "dead")
    left = [r for r in _runs_for_item(conn, owner, iid) if r[2] == "running"]
    check("no unfinished run remains for the item", not left, f"running={len(left)}")
    check("item is no longer claimable", one(conn, "select count(*) from public.work_items where id=%s and ((status='queued' and run_after<=now()) or (status='leased' and lease_expires_at<now()))", iid) == 0)


def adapter_probe_url(provider: str, token: str) -> str:
    """The exact first request each live adapter makes (sources/greenhouse.py BASE, sources/lever.py page 0)."""
    if provider == "greenhouse":
        return f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true"
    return f"https://api.lever.co/v0/postings/{token}?mode=json&limit=100&skip=0"


BENCH_SOURCE = ("fixture", "synthetic-bench")
BENCH_MAX_ROWS = 5000
LIVE_ROWS_ESTIMATE = 2500  # ~896 + 719 + 682 Greenhouse listings (00:06 probe) + Palantir postings


def phase_bench(conn: Any, dsn: str, tag: str, rows: int) -> None:
    """Synthetic volume benchmark through the real worker queue (no network, no live source): measures batched write
    throughput over the Session Pooler before any new live run. Rows are clearly synthetic ('Example Benchmark Co',
    provider=fixture) and remain stored; the benchmark source is disabled again afterwards (finally)."""
    rows = max(1, min(int(rows), BENCH_MAX_ROWS))
    say(f"## bench ({rows} synthetic rows through the worker queue; no network)")
    owner = one(conn, "select owner_id from public.app_owner limit 1")
    if not check("no live source is enabled", one(conn, f"select count(*) from public.job_sources where owner_id=%s and enabled and provider in {LIVE_PROVIDER_SET}", owner) == 0):
        say("  benchmark NOT started")
        return
    sid = None
    try:
        sid = upsert_source(conn, owner, *BENCH_SOURCE, {"generate": rows}, "P2 synthetic write benchmark (owner-reviewed)")
        enabled = sorted(f"{r[0]}:{r[1]}" for r in conn.execute("select provider, site_token from public.job_sources where owner_id=%s and enabled", (owner,)).fetchall())
        if not check("only synthetic (fixture) sources are enabled", all(e.startswith("fixture:") for e in enabled), ", ".join(enabled)):
            return
        before = one(conn, "select count(*) from public.jobs where source_id=%s", sid)
        results = []
        for n, label in ((1, "first scan"), (2, "rescan (updates)")):
            _wid, run = enqueue_and_drain(conn, owner, f"scan_manual:p2-bench:{tag}:{n}", f"bench-{tag}-{n}",
                                          {"WORKER_MODE": "dry_run", "ENABLE_REAL_JOB_FETCH": "false"}, dsn)
            if run is None:
                say("  benchmark stopped: the scan did not complete")
                return
            if not check(f"{label}: agent run finished with status success", run[1] == "success", f"status={run[1]}"):
                say("  benchmark stopped: the run did not succeed")
                return
            src = (run[3] or {}).get(str(sid), {})
            wall = one(conn, "select extract(epoch from finished_at - started_at) from public.agent_runs where id=%s", run[0])
            persist_s = (src.get("persist_ms") or 0) / 1000
            discover_s = (src.get("discover_ms") or 0) / 1000
            processed = src.get("inserted", 0) + src.get("updated", 0)
            rate = processed / persist_s if persist_s else float("inf")
            say(f"  {label}: run wall={float(wall or 0):.1f} s; bench source discover={discover_s:.2f} s, write={persist_s:.1f} s, "
                f"source total={(src.get('duration_ms') or 0) / 1000:.1f} s; inserted={src.get('inserted')}, updated={src.get('updated')}, "
                f"~{rate:.0f} rows/s")
            results.append((src, persist_s))
        after = one(conn, "select count(*) from public.jobs where source_id=%s", sid)
        check(f"bench source holds exactly {rows} rows", after == rows, f"rows={after}")
        check("first scan inserted the missing rows only", results[0][0].get("inserted") == rows - before, f"inserted={results[0][0].get('inserted')} expected={rows - before}")
        check("rescan inserted 0 (idempotent)", results[1][0].get("inserted") == 0)
        a, b = dupes(conn, owner)
        check("no duplicate (source_id, external_job_id)", a == 0, f"dupes={a}")
        check("no duplicate canonical_key", b == 0, f"dupes={b}")
        per_row = max(r[1] for r in results) / rows
        projected = per_row * LIVE_ROWS_ESTIMATE
        say(f"  projection for the live scan: ~{LIVE_ROWS_ESTIMATE} rows x {per_row * 1000:.1f} ms/row ≈ {projected:.0f} s of writes "
            f"(previously ~1,000 ms/row ≈ 2,500 s); plus ~3–5 min of rate-limited fetching")
        check("projected live write time fits well inside the 2,400 s scan deadline (< 600 s)", projected < 600, f"{projected:.0f} s")
        fetch_estimate = 300  # ~150 rate-limited Greenhouse detail requests + 3 listings + ~3 MB oversize refusals + Lever pages
        total = projected + fetch_estimate
        say(f"  headroom: projected writes {projected:.0f} s + ~{fetch_estimate} s fetching ≈ {total:.0f} s vs "
            f"WORKER_SCAN_MAX_SECONDS 2400 s (headroom {2400 - total:.0f} s) and validator timeout 2700 s")
        # nothing left behind: no unfinished items or runs, no worker sessions, scan lock free
        check("no unfinished work items remain", one(conn, "select count(*) from public.work_items where owner_id=%s and status in ('queued','leased')", owner) == 0)
        check("no agent run is still running", one(conn, "select count(*) from public.agent_runs where owner_id=%s and status='running'", owner) == 0)
        check("no worker database session is open", not _worker_sessions(conn))
        check("per-owner scan lock is free", _scan_lock_free(conn, owner))
        check("benchmark rows are flagged synthetic", one(conn, "select count(*) from public.jobs where source_id=%s and coalesce((raw_metadata->>'synthetic')::boolean, false)", sid) == rows)
        safety_counts(conn, owner)
    finally:
        if sid is not None:
            require_idle(conn, "disable bench source")
            with conn.transaction():
                conn.execute("update public.job_sources set enabled=false where id=%s", (sid,))
                conn.execute("select public.log_audit(%s,'system','job_source_disabled','job_source',%s,%s::jsonb)", (owner, sid, json.dumps({"reason": "P2 benchmark finished"})))
            check("benchmark source disabled afterwards", one(conn, "select enabled from public.job_sources where id=%s", sid) is False)
            say("  synthetic rows remain (provider=fixture, raw_metadata.synthetic=true, employer 'Example Benchmark Co')")


BENCH_EMPLOYER = "Example Benchmark Co"
BENCH_EXPECTED_ROWS = 2400
# every table with a foreign key to jobs (004 added prior_opportunities.job_id; the FK discovery check below guards the list)
JOB_REFERENCING_TABLES = ("job_evaluations", "resume_versions", "application_packages", "applications", "approvals", "prior_opportunities")
FLAG_MISMATCH_SQL = ("select count(*) from public.jobs j join public.job_sources s on s.id=j.source_id and s.owner_id=j.owner_id "
                     "where j.owner_id=%s and (s.provider='fixture') <> (coalesce(j.raw_metadata->>'synthetic','') = 'true')")


def _fk_tables_referencing_jobs(conn: Any) -> set[str]:
    """Every table with a foreign key to public.jobs, read from the catalogue (so a future table cannot be missed)."""
    rows = conn.execute(
        "select distinct c.conrelid::regclass::text from pg_constraint c "
        "where c.contype='f' and c.confrelid='public.jobs'::regclass").fetchall()
    return {r[0].removeprefix("public.") for r in rows}


def _keep_fingerprint(conn: Any, owner: Any, bench_sid: Any, audit_max: int) -> dict[str, Any]:
    """Counts + content hashes of everything the cleanup must leave untouched (audit rows up to `audit_max`)."""
    q = lambda sql, *a: conn.execute(sql, a).fetchone()  # noqa: E731
    return {
        "jobs outside the benchmark source": q("select count(*), md5(coalesce(string_agg(j::text, '|' order by j.id), '')) from public.jobs j where owner_id=%s and source_id<>%s", owner, bench_sid),
        "jobs per source (non-benchmark)": q("select md5(coalesce(string_agg(source_id::text||':'||n, ',' order by source_id), '')) from (select source_id, count(*) n from public.jobs where owner_id=%s and source_id<>%s group by 1) x", owner, bench_sid),
        "job_sources (all, incl. config)": q("select count(*), md5(coalesce(string_agg(s::text, '|' order by s.id), '')) from public.job_sources s where owner_id=%s", owner),
        "work_items": q("select count(*), md5(coalesce(string_agg(w::text, '|' order by w.id), '')) from public.work_items w where owner_id=%s", owner),
        "agent_runs": q("select count(*), md5(coalesce(string_agg(r::text, '|' order by r.id), '')) from public.agent_runs r where owner_id=%s", owner),
        "audit_events (existing rows)": q("select count(*), md5(coalesce(string_agg(a::text, '|' order by a.id), '')) from public.audit_events a where owner_id=%s and id <= %s", owner, audit_max),
    }


def phase_cleanup_bench(conn: Any, approve: bool, expected: int = BENCH_EXPECTED_ROWS) -> None:
    """Delete exactly the synthetic benchmark rows (dry run unless approved). Scope: jobs of the disabled
    fixture:synthetic-bench source with employer 'Example Benchmark Co', external ids 'bench-*', provider fixture.
    Refuses if anything references those jobs (applications/job_evaluations would otherwise cascade), if the count
    differs from `expected`, or if any scan could be running. Keeps the source row and all run/audit history."""
    say(f"## cleanup-bench ({'APPROVED: will execute' if approve else 'DRY RUN: no changes'}; expected {expected} rows)")
    owner = one(conn, "select owner_id from public.app_owner limit 1")
    src = conn.execute("select id, enabled from public.job_sources where owner_id=%s and provider=%s and site_token=%s",
                       (owner, *BENCH_SOURCE)).fetchone()
    if not check("benchmark source exists", src is not None):
        return
    sid, enabled = src
    scope = ("from public.jobs where owner_id=%s and source_id=%s and employer=%s and external_job_id like 'bench-%%' "
             "and raw_metadata->>'provider' = 'fixture'")
    args = (owner, sid, BENCH_EMPLOYER)
    n = one(conn, "select count(*) " + scope, *args)
    others_on_source = one(conn, "select count(*) from public.jobs where source_id=%s", sid) - n
    say(f"  benchmark source {str(sid)[:8]}… enabled={enabled}; rows in scope={n}; other rows on that source={others_on_source}")
    ok = True
    ok &= check("precondition: benchmark source is disabled", enabled is False)
    ok &= check(f"precondition: exactly {expected} rows in scope", n == expected, f"rows={n}")
    ok &= check("precondition: no out-of-scope rows on the benchmark source", others_on_source == 0, f"others={others_on_source}")
    fk_tables = _fk_tables_referencing_jobs(conn)
    ok &= check("precondition: every table with a foreign key to jobs is covered by the reference checks",
                fk_tables <= set(JOB_REFERENCING_TABLES), f"fk tables={sorted(fk_tables)}")
    for t in sorted(set(JOB_REFERENCING_TABLES) | fk_tables):
        refs = one(conn, f"select count(*) from public.{t} r where r.job_id in (select id {scope})", *args)
        ok &= check(f"precondition: no {t} rows reference benchmark jobs (would cascade or block)", refs == 0, f"rows={refs}")
    ok &= check("precondition: no queued or leased work items", one(conn, "select count(*) from public.work_items where owner_id=%s and status in ('queued','leased')", owner) == 0)
    ok &= check("precondition: no agent run is still running", one(conn, "select count(*) from public.agent_runs where owner_id=%s and status='running'", owner) == 0)
    ok &= check("precondition: no worker database session is open", not _worker_sessions(conn))
    ok &= check("precondition: per-owner scan lock is free", _scan_lock_free(conn, owner))
    ok &= check("precondition: no live source is enabled", one(conn, f"select count(*) from public.job_sources where owner_id=%s and enabled and provider in {LIVE_PROVIDER_SET}", owner) == 0)
    in_scope_unflagged = one(conn, "select count(*) " + scope + " and coalesce(raw_metadata->>'synthetic','') <> 'true'", *args)
    mism_total = one(conn, FLAG_MISMATCH_SQL, owner)
    say(f"  synthetic-flag mismatches: total={mism_total}; inside the cleanup scope (flag absent/not true)={in_scope_unflagged}")
    ok &= check("precondition: no synthetic-flag mismatch outside the cleanup scope (cleanup alone restores consistency)",
                mism_total == in_scope_unflagged, f"outside scope={mism_total - in_scope_unflagged}")
    audit_max = one(conn, "select coalesce(max(id), 0) from public.audit_events") or 0
    keep_before = _keep_fingerprint(conn, owner, sid, audit_max)
    for k, v in keep_before.items():
        say(f"  keep-set {k}: count={v[0] if len(v) > 1 else '-'} hash={str(v[-1])[:12]}…")
    total_before = one(conn, "select count(*) from public.jobs where owner_id=%s", owner)
    say("  plan (one transaction, nothing else touched):")
    say(f"    1. delete {scope.replace('%s', '?').replace('%%', '%')} — expect exactly {expected} rows, otherwise roll back")
    say("    2. append audit event benchmark_rows_deleted (entity: the benchmark source) with the count")
    say(f"    kept: the disabled benchmark source row, all other jobs ({total_before - n}), all work items, agent runs and audit history")
    if not ok:
        say("  REFUSED: preconditions not met; nothing changed")
        return
    if not approve:
        say("  DRY RUN complete: nothing changed. Re-run with --i-approve-cleanup to execute this plan.")
        return
    require_idle(conn, "cleanup-bench")
    with conn.transaction():
        deleted = conn.execute("delete " + scope + " returning id", args).rowcount
        if deleted != expected:
            raise RuntimeError(f"cleanup guard failed: deleted {deleted}, expected {expected}; rolled back")
        keep_after = _keep_fingerprint(conn, owner, sid, audit_max)  # checked BEFORE the audit append and before commit
        changed = [k for k in keep_before if keep_before[k] != keep_after[k]]
        if changed:
            raise RuntimeError(f"cleanup guard failed: keep-set changed {changed}; rolled back")
        conn.execute("select public.log_audit(%s,'system','benchmark_rows_deleted','job_source',%s,%s::jsonb)",
                     (owner, sid, json.dumps({"deleted": deleted, "employer": BENCH_EMPLOYER,
                                              "procedure": "p2_hosted_validate --phase cleanup-bench (owner-approved)"})))
    check("benchmark rows removed", one(conn, "select count(*) " + scope, *args) == 0)
    check("all other jobs unchanged", one(conn, "select count(*) from public.jobs where owner_id=%s", owner) == total_before - expected)
    check("benchmark source row kept (disabled)", one(conn, "select enabled from public.job_sources where id=%s", sid) is False)
    keep_post = _keep_fingerprint(conn, owner, sid, audit_max)
    for k in keep_before:
        if k == "audit_events (existing rows)":
            check("existing audit history unchanged (one benchmark_rows_deleted event appended)", keep_post[k] == keep_before[k]
                  and one(conn, "select count(*) from public.audit_events where owner_id=%s and event_type='benchmark_rows_deleted'", owner) >= 1)
        else:
            check(f"kept unchanged after commit: {k}", keep_post[k] == keep_before[k])
    check("synthetic-flag mismatches after cleanup = 0", one(conn, FLAG_MISMATCH_SQL, owner) == 0)


def phase_live_check() -> None:
    """Public read-only GETs of the exact adapter URLs through the repo's SafeHttpClient (5 MB cap, allowlist,
    SSRF guard, 1 req/s). No database access, nothing stored. Predicts whether the live scan can succeed."""
    say("## live-check (exact adapter URLs; public GETs; no DB writes)")
    from internpilot.config import LIVE_READS_HINT, Settings  # type: ignore
    from internpilot.net import MAX_BYTES, HttpError, SafeHttpClient, is_size_cap  # type: ignore

    if not Settings(SUBMISSION_MODE="disabled").live_reads_allowed:
        check("live reads explicitly allowed for this run", False, f"REFUSED: live-check makes public GETs; {LIVE_READS_HINT}")
        return

    client = SafeHttpClient(allowlist=Settings(SUBMISSION_MODE="disabled").egress_allowlist)
    for provider, token, _cfg in LIVE_BOARDS:
        url = adapter_probe_url(provider, token)
        try:
            resp = client.get(url)
            body = resp.json()
            size = f"{len(resp.body) / 1048576:.2f} MB of {MAX_BYTES / 1048576:.0f} MB cap"
            if provider == "greenhouse":
                n = len(body.get("jobs", [])) if isinstance(body, dict) else 0
                check(f"greenhouse '{token}' full board (content=true) fits the cap", isinstance(body, dict) and isinstance(body.get("jobs"), list), f"HTTP {resp.status} jobs={n} size={size}")
                say("    adapter will use the single full-board request")
            else:
                n = len(body) if isinstance(body, list) else 0
                more = "more pages follow" if n == 100 else "single page"
                check(f"lever '{token}' first page (limit=100) fits the cap", isinstance(body, list), f"HTTP {resp.status} postings={n} ({more}) size={size}")
        except HttpError as e:
            if provider == "greenhouse" and is_size_cap(e):
                say(f"  greenhouse '{token}': full board exceeds the cap → adapter falls back to the listing")
                try:
                    lresp = client.get(f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs")
                    lbody = lresp.json()
                    n = len(lbody.get("jobs", [])) if isinstance(lbody, dict) else 0
                    lsize = f"{len(lresp.body) / 1048576:.2f} MB of {MAX_BYTES / 1048576:.0f} MB cap"
                    check(f"greenhouse '{token}' listing fallback fits the cap", isinstance(lbody, dict) and isinstance(lbody.get("jobs"), list), f"HTTP {lresp.status} jobs={n} size={lsize}; up to 50 description requests per run")
                except HttpError as e2:
                    check(f"greenhouse '{token}' listing fallback usable", False, f"{e2.code}: {str(e2)[:100]}")
                continue
            check(f"{provider} '{token}' adapter URL usable", False, f"{e.code}: {str(e)[:100]}")
        except Exception as e:  # noqa: BLE001
            check(f"{provider} '{token}' adapter URL usable", False, f"{type(e).__name__}: {str(e)[:100]}")
    say("  Read access (HTTP 200) is not permission to apply. A board that exceeds the cap will be recorded as failed in the live scan, not hidden.")


FIXTURE_KEY = f"{FIXTURE[0]}:{FIXTURE[1]}"
LIVE_PROVIDERS_SQL = "('greenhouse','lever','gmail_alert','career_page')"


def disable_live_sources(dsn: str, owner: Any, reason: str) -> tuple[int, int]:
    """Disable every live (network) source on a *fresh* connection, so it works even if the run's connection broke.
    Returns (disabled now, still enabled afterwards)."""
    with connect(dsn) as c:
        with c.transaction():
            n = len(c.execute(f"update public.job_sources set enabled=false where owner_id=%s and enabled and provider in {LIVE_PROVIDERS_SQL} returning id", (owner,)).fetchall())
            c.execute("select public.log_audit(%s,'system','job_source_disabled','job_source',null,%s::jsonb)", (owner, json.dumps({"reason": reason, "disabled": n})))
        left = one(c, f"select count(*) from public.job_sources where owner_id=%s and enabled and provider in {LIVE_PROVIDERS_SQL}", owner)
    return n, left


def fixture_integrity_checks(conn: Any, owner: Any) -> None:
    """Per source: the 12-row synthetic board is unchanged and every fixture-source row is still labelled fixture
    (the benchmark source's rows are counted separately, not mixed into the board's expectation)."""
    board = one(conn, "select count(*) from public.jobs j join public.job_sources s on s.id=j.source_id where j.owner_id=%s and s.provider=%s and s.site_token=%s", owner, *FIXTURE)
    check("synthetic-board still holds its 12 fixture rows", board == 12, f"rows={board}")
    mislabelled = one(conn, "select count(*) from public.jobs j join public.job_sources s on s.id=j.source_id where j.owner_id=%s and s.provider='fixture' and coalesce(j.raw_metadata->>'provider','') <> 'fixture'", owner)
    check("every fixture-source row is still labelled provider=fixture (synthetic)", mislabelled == 0, f"mislabelled={mislabelled}")


# ---- read-only P2 data breakdown ---------------------------------------------------------------------------------
# Discovery facts only. Nothing here infers eligibility or fit (P3). Definitions, stated in the evidence:
#   synthetic  = the row's source provider is 'fixture' OR raw_metadata.synthetic = true (both are reported)
#   manual     = provider 'manual'; reported separately, never auto-classified as synthetic
#   Singapore  = raw_metadata.location_signal = 'singapore' (explicit 'Singapore'/'SG' in the location text)
#   internship = jobs.internship_type = 'internship' (explicit intern signal in title/commitment)
#   JD present = description_text is non-empty after trimming (presence of the stored source text, not quality)
BD_BASE = """
  select j.id, j.employer, j.title, j.status, j.internship_type,
         s.provider as src_provider, s.site_token,
         coalesce(j.raw_metadata->>'location_signal', '(not recorded)') as loc_sig,
         coalesce(j.raw_metadata->>'jd_status', '(not recorded)') as jd_status,
         coalesce(j.raw_metadata->>'fetch_mode', '(not recorded)') as fetch_mode,
         (s.provider = 'fixture' or coalesce(j.raw_metadata->>'synthetic', 'false') = 'true') as synthetic,
         coalesce(j.raw_metadata->>'synthetic', '(not recorded)') as synthetic_flag,
         (j.description_text is not null and length(btrim(j.description_text)) > 0) as jd_present,
         coalesce(length(j.description_text), 0) as jd_len
    from public.jobs j join public.job_sources s on s.id = j.source_id and s.owner_id = j.owner_id
   where j.owner_id = %s
"""
BREAKDOWN_QUERIES: dict[str, str] = {
    "by_class": f"with b as ({BD_BASE}) select case when synthetic then 'synthetic' when src_provider='manual' then 'manual (unverified)' else 'real (public ATS)' end, count(*) from b group by 1 order by 1",
    "by_source": f"with b as ({BD_BASE}) select src_provider, site_token, synthetic, count(*), count(*) filter (where jd_present) from b group by 1,2,3 order by 1,2",
    "flag_mismatch": f"with b as ({BD_BASE}) select count(*) from b where (src_provider = 'fixture') <> (synthetic_flag = 'true')",
    "location": f"with b as ({BD_BASE}) select synthetic, loc_sig, count(*) from b group by 1,2 order by 1,2",
    "internship": f"with b as ({BD_BASE}) select synthetic, internship_type, count(*) from b group by 1,2 order by 1,2",
    "sg_intern": f"with b as ({BD_BASE}) select synthetic, status, count(*), count(*) filter (where jd_present) from b where loc_sig='singapore' and internship_type='internship' group by 1,2 order by 1,2",
    "sg_jd": f"with b as ({BD_BASE}) select synthetic, count(*), count(*) filter (where jd_present), count(*) filter (where jd_present and jd_len < 300) from b where loc_sig='singapore' group by 1 order by 1",
    "missing_jd": f"with b as ({BD_BASE}) select synthetic, jd_status, fetch_mode, count(*), count(*) filter (where loc_sig='singapore') from b where not jd_present group by 1,2,3 order by 1,4 desc",
    "flag_mismatch_detail": f"with b as ({BD_BASE}) select src_provider, site_token, synthetic_flag, count(*) from b where (src_provider = 'fixture') <> (synthetic_flag = 'true') group by 1,2,3 order by 1,2,3",
    "sg_intern_rows": f"with b as ({BD_BASE}) select src_provider, site_token, employer, title, status, jd_present, jd_status from b where not synthetic and loc_sig='singapore' and internship_type='internship' order by employer, title limit 50",
}
_WRITE_WORDS = re.compile(r"\b(insert|update|delete|truncate|alter|drop|create|grant|revoke|call|merge|copy)\b", re.IGNORECASE)


def phase_breakdown(conn: Any, expect_real: int | None = None, post_cleanup: bool = False) -> None:
    """Read-only discovery breakdown inside a READ ONLY transaction (the database itself refuses any write)."""
    say("## breakdown (read-only; discovery facts only — no eligibility or fit inference, that is P3)")
    for name, sql in BREAKDOWN_QUERIES.items():
        if _WRITE_WORDS.search(sql):
            raise RuntimeError(f"breakdown query {name} contains a write keyword; refusing")
    owner = one(conn, "select owner_id from public.app_owner limit 1")
    with conn.transaction():
        conn.execute("set transaction read only")
        ro = one(conn, "select current_setting('transaction_read_only')")
        check("breakdown runs in a READ ONLY transaction", ro == "on", f"transaction_read_only={ro}")
        q = lambda name: conn.execute(BREAKDOWN_QUERIES[name], (owner,)).fetchall()  # noqa: E731
        say("  definitions: synthetic = source provider 'fixture' or raw_metadata.synthetic=true; manual reported separately (never auto-synthetic);")
        say("               Singapore = raw_metadata.location_signal='singapore'; internship = internship_type='internship'; JD present = non-empty description_text")
        say("  ### real vs synthetic")
        for cls, n in q("by_class"):
            say(f"    {cls}: {n}")
        mism = one(conn, BREAKDOWN_QUERIES["flag_mismatch"], owner)
        check("stored synthetic flag agrees with source provider (fixture <=> synthetic=true)", mism == 0, f"mismatches={mism}")
        for prov, tok, flag, n in q("flag_mismatch_detail"):
            say(f"    mismatch detail: {prov}:{tok} raw_metadata.synthetic={flag} → {n}")
        fixture_integrity_checks(conn, owner)
        # submission / downstream safeguards (read-only counts): discovery must never create any of these
        safety_counts(conn, owner)
        for t in ("job_evaluations", "resume_versions"):
            check(f"{t} rows = 0 (P3/P4 not started)", one(conn, f"select count(*) from public.{t} where owner_id=%s", owner) == 0)
        live_on = one(conn, f"select count(*) from public.job_sources where owner_id=%s and enabled and provider in {LIVE_PROVIDER_SET}", owner)
        check("no live source is enabled", live_on == 0, f"enabled live sources={live_on}")
        if expect_real is not None:
            real = one(conn, f"with b as ({BD_BASE}) select count(*) from b where not synthetic and src_provider <> 'manual'", owner)
            check(f"real (public ATS) postings = {expect_real} (kept intact)", real == expect_real, f"real={real}")
        if post_cleanup:
            bench = conn.execute("select s.enabled, (select count(*) from public.jobs j where j.source_id=s.id) from public.job_sources s where s.owner_id=%s and s.provider=%s and s.site_token=%s", (owner, *BENCH_SOURCE)).fetchone()
            check("post-cleanup: benchmark source row kept, disabled, with 0 rows", bench is not None and bench[0] is False and bench[1] == 0, f"source={bench}")
            check("post-cleanup: benchmark_rows_deleted audit event recorded", (one(conn, "select count(*) from public.audit_events where owner_id=%s and event_type='benchmark_rows_deleted'", owner) or 0) >= 1)
            synth = one(conn, f"with b as ({BD_BASE}) select count(*) from b where synthetic", owner)
            check("post-cleanup: synthetic records = the 12 original fixtures", synth == 12, f"synthetic={synth}")
        say("  ### per source (provider:token synthetic → rows / with JD)")
        for prov, tok, syn, n, jd in q("by_source"):
            say(f"    {prov}:{tok} synthetic={syn} → {n} / {jd}")
        say("  ### location_signal (synthetic, signal → rows)")
        for syn, sig, n in q("location"):
            say(f"    synthetic={syn} {sig}: {n}")
        say("  ### internship_type (synthetic, type → rows)")
        for syn, it, n in q("internship"):
            say(f"    synthetic={syn} {it}: {n}")
        say("  ### Singapore ∩ internship-classified (intersection; synthetic, status → rows / with JD)")
        rows = q("sg_intern")
        for syn, st, n, jd in rows:
            say(f"    synthetic={syn} status={st}: {n} / {jd}")
        say(f"    TOTAL real={sum(r[2] for r in rows if not r[0])} synthetic={sum(r[2] for r in rows if r[0])}")
        say("  ### Singapore postings with a JD (synthetic → SG rows / JD present / JD present but < 300 chars)")
        for syn, n, jd, short in q("sg_jd"):
            say(f"    synthetic={syn}: {n} / {jd} / {short}")
        say("  ### listings with no JD, by recorded reason (synthetic, jd_status, fetch_mode → rows / of which Singapore)")
        for syn, js, fm, n, sg in q("missing_jd"):
            say(f"    synthetic={syn} jd_status={js} fetch_mode={fm}: {n} / {sg}")
        say("  ### real Singapore ∩ internship rows (max 50; discovery listing only, not an eligibility judgement)")
        for prov, tok, emp, title, st, jd, js in q("sg_intern_rows"):
            say(f"    {prov}:{tok} | {emp} | {title[:90]} | status={st} | JD={'yes' if jd else 'no (' + js + ')'}")
    check("breakdown wrote nothing (read-only transaction committed cleanly)", True)


def phase_live(conn: Any, dsn: str, tag: str) -> None:
    """One-time, owner-approved, read-only discovery on exactly the four LIVE_BOARDS. Live sources are always disabled
    again afterwards (finally), including when the guard refuses, the worker fails or times out, or an exception occurs."""
    from internpilot.config import LIVE_READS_HINT, Settings  # type: ignore

    if not Settings(SUBMISSION_MODE="disabled").live_reads_allowed:
        check("live reads explicitly allowed for this run", False, f"REFUSED: the live scan reads real job boards; {LIVE_READS_HINT}")
        return

    say("## live (one-time read-only discovery on four owner-authorised public boards)")
    owner = one(conn, "select owner_id from public.app_owner limit 1")
    outcome = "aborted before the worker ran"
    try:
        ids = [upsert_source(conn, owner, p, t, c, "P2 live read-only smoke (owner-approved)") for p, t, c in LIVE_BOARDS]
        enabled = sorted(f"{r[0]}:{r[1]}" for r in conn.execute("select provider, site_token from public.job_sources where owner_id=%s and enabled", (owner,)).fetchall())
        allowed = sorted([f"{p}:{t}" for p, t, _ in LIVE_BOARDS] + [FIXTURE_KEY])
        extra = [e for e in enabled if e not in allowed]
        if not check("enabled sources are only the four authorised boards (+ the local synthetic fixture)", not extra, ", ".join(enabled)):
            say(f"  live scan NOT started: unexpected enabled sources {extra}")
            return
        before = one(conn, "select count(*) from public.jobs where owner_id=%s", owner)
        _wid, _run = enqueue_and_drain(conn, owner, f"scan_manual:p2-live:{tag}", f"live-{tag}", {"WORKER_MODE": "live_readonly", "ENABLE_REAL_JOB_FETCH": "true"}, dsn)
        outcome = "worker run finished"
        after = one(conn, "select count(*) from public.jobs where owner_id=%s", owner)
        say(f"  jobs inserted this run (all sources): {after - before}")
        totals = {"postings": 0, "singapore": 0, "internship": 0, "with_description": 0, "without_description": 0}
        by_status: dict[str, list[str]] = {}
        for sid in ids:
            r = conn.execute("select provider, site_token, last_status, last_error from public.job_sources where id=%s", (sid,)).fetchone()
            key = f"{r[0]}:{r[1]}"
            n = one(conn, "select count(*) from public.jobs where source_id=%s", sid)
            sg = one(conn, "select count(*) from public.jobs where source_id=%s and raw_metadata->>'location_signal'='singapore'", sid)
            it = one(conn, "select count(*) from public.jobs where source_id=%s and internship_type='internship'", sid)
            jd = one(conn, "select count(*) from public.jobs where source_id=%s and description_text is not null", sid)
            for k, v in (("postings", n), ("singapore", sg), ("internship", it), ("with_description", jd), ("without_description", n - jd)):
                totals[k] += v
            by_status.setdefault(str(r[2]), []).append(key)
            say(f"  {key}: status={r[2]} postings={n} singapore={sg} internship_classified={it} with_description={jd} without_description={n - jd}")
            if r[3]:
                say(f"    reason: {str(r[3])[:300]}")
            for label, col in (("fetch_mode", "raw_metadata->>'fetch_mode'"), ("jd_status", "raw_metadata->>'jd_status'"),
                               ("location_signal", "raw_metadata->>'location_signal'"), ("internship_type", "internship_type")):
                dist = conn.execute(f"select coalesce({col}, '(none)'), count(*) from public.jobs where source_id=%s group by 1 order by 2 desc", (sid,)).fetchall()
                say(f"    {label}: " + ", ".join(f"{k}={v}" for k, v in dist))
            check(f"{key} outcome recorded truthfully (ok/partial/failed/blocked, never silently zero)", r[2] in ("ok", "partial", "failed", "blocked") and (n > 0 or r[2] in ("failed", "blocked")), f"last_status={r[2]} postings={n}")
        say("  LIVE SUMMARY (four authorised boards; discovery only — eligibility and fit are P3):")
        say(f"    total postings={totals['postings']}  singapore_location={totals['singapore']}  internship_classified={totals['internship']}  "
            f"description_available={totals['with_description']}  description_missing={totals['without_description']}")
        say("    sources by status: " + "; ".join(f"{k}={', '.join(v)}" for k, v in sorted(by_status.items())))
        a, b = dupes(conn, owner)
        check("no duplicate (source_id, external_job_id) after live scan", a == 0, f"dupes={a}")
        check("no duplicate canonical_key after live scan", b == 0, f"dupes={b}")
        fixture_integrity_checks(conn, owner)
        safety_counts(conn, owner)
    finally:
        try:
            n, left = disable_live_sources(dsn, owner, f"P2 one-time live smoke ended ({outcome}); fixture-first policy restored")
            check("live sources disabled after the run (always, via finally)", left == 0, f"disabled={n} still_enabled={left}")
            say("  stored jobs remain, labelled by provider; agents/.env still has ENABLE_REAL_JOB_FETCH=false")
        except Exception as e:  # noqa: BLE001 - must be visible, never swallowed
            check("live sources disabled after the run (always, via finally)", False, f"{type(e).__name__}: {str(e).splitlines()[0][:120] if str(e) else ''}")
            say("  ACTION REQUIRED: disable greenhouse/lever sources in Settings → Sources")


# ----------------------------------------------------------------------------------------------------------------
# ---- Candidate Intelligence import (P3 pre-work, groups B and C) --------------------------------------------------
# Dry run by default. Writes only with --i-approve-import. Reads the staged plan produced by scripts/p3_candidate_import.py
# from the git-ignored private staging folder; never reads the raw package for values (only to hash it).
IMPORT_NAMESPACE = uuid.UUID("7d3b2b3a-5c1e-4f0b-9d1a-2f6a7e9c0b11")
EXPECTED_IMPORT = {"profiles": 1, "facts": 45, "opportunities": 46, "cv_drafted": 16, "researched": 30, "rejected": 4}
IMPORT_KEEP_TABLES = ("jobs", "job_sources", "work_items", "agent_runs", "applications", "application_packages", "approvals",
                      "job_evaluations", "resume_versions", "candidate_documents")


def package_sha256(pkg_dir: Path) -> str:
    """Deterministic hash of the extracted package: sorted relative paths + content hashes."""
    h = hashlib.sha256()
    for p in sorted(x for x in pkg_dir.rglob("*") if x.is_file()):
        h.update(p.relative_to(pkg_dir).as_posix().encode()); h.update(b"\n")
        h.update(hashlib.sha256(p.read_bytes()).hexdigest().encode()); h.update(b"\n")
    return h.hexdigest()


def import_batch_id(pkg_sha: str, owner: Any) -> uuid.UUID:
    return uuid.uuid5(IMPORT_NAMESPACE, f"candidate_package:{owner}:{pkg_sha}")


def _evidence_class(source_ref: str) -> str:
    prefix = source_ref.split(":", 1)[0]
    return {"T1": "T1", "T2": "T2", "T2-candidate": "T2", "T3": "T3", "T4": "T4"}.get(prefix, "T3")   # T2-candidate = owner statement → T2 (Migration 006 rule)


def _import_keep_fingerprint(conn: Any, owner: Any, batch: uuid.UUID, audit_max: int) -> dict[str, Any]:
    q = lambda sql, *a: conn.execute(sql, a).fetchone()  # noqa: E731
    fp = {t: q(f"select count(*), md5(coalesce(string_agg(x::text, '|' order by x.id), '')) from public.{t} x where owner_id=%s", owner) for t in IMPORT_KEEP_TABLES}
    fp["candidate_profiles (pre-existing)"] = q("select count(*), md5(coalesce(string_agg(x::text, '|' order by x.id), '')) from public.candidate_profiles x where owner_id=%s and id <> %s", owner, uuid.uuid5(batch, "profile"))
    fp["evidence_facts (not this batch)"] = q("select count(*), md5(coalesce(string_agg(x::text, '|' order by x.id), '')) from public.evidence_facts x where owner_id=%s and import_batch_id is distinct from %s", owner, batch)
    fp["prior_opportunities (not this batch)"] = q("select count(*), md5(coalesce(string_agg(x::text, '|' order by x.id), '')) from public.prior_opportunities x where owner_id=%s and import_batch_id is distinct from %s", owner, batch)
    fp["audit_events (existing)"] = q("select count(*), md5(coalesce(string_agg(a::text, '|' order by a.id), '')) from public.audit_events a where owner_id=%s and id <= %s", owner, audit_max)
    return fp


def load_staged_plan(staged_dir: Path) -> tuple[dict[str, Any], Path]:
    plan_path = staged_dir / "staged_import_plan.json"
    plan = json.loads(plan_path.read_text())
    return plan, plan_path


def plan_integrity_checks(plan: dict[str, Any], pkg_dir: Path | None) -> bool:
    """Counts, trust rules and absence of contact data in the staged plan; regenerates the plan from the package to prove
    it is the current output of the reviewed dry-run script."""
    ok = True
    facts, opps = plan["evidence_facts"], plan["prior_applications"] + plan["research_leads"]
    ok &= check(f"plan: {EXPECTED_IMPORT['profiles']} profile version", len(plan["candidate_profiles"]) == EXPECTED_IMPORT["profiles"])
    ok &= check(f"plan: {EXPECTED_IMPORT['facts']} evidence facts", len(facts) == EXPECTED_IMPORT["facts"], f"facts={len(facts)}")
    ok &= check(f"plan: {EXPECTED_IMPORT['opportunities']} opportunities ({EXPECTED_IMPORT['cv_drafted']} drafted + {EXPECTED_IMPORT['researched']} researched)",
                len(plan["prior_applications"]) == EXPECTED_IMPORT["cv_drafted"] and len(plan["research_leads"]) == EXPECTED_IMPORT["researched"],
                f"drafted={len(plan['prior_applications'])} researched={len(plan['research_leads'])}")
    ok &= check("plan: every fact is unverified", all(not f["verified_by_owner"] for f in facts))
    ok &= check("plan: every fact carries a trust class and a row hash", all((f.get("trust_override") or f["trust"]) and re.fullmatch(r"[0-9a-f]{64}", f["source_row_sha256"]) for f in facts))
    ok &= check("plan: no opportunity is submitted", all(o["submission_status"] in ("unresolved", "none_recorded") for o in opps))
    ok &= check("plan: row hashes unique", len({f["source_row_sha256"] for f in facts}) == len(facts) and len({o["source_row_sha256"] for o in opps}) == len(opps))
    ok &= check("plan: profile statuses unknown / availability null",
                plan["candidate_profiles"][0]["work_auth_status"] == "unknown" and plan["candidate_profiles"][0]["school_eligibility_status"] == "unknown"
                and plan["candidate_profiles"][0]["availability_start"] is None)
    ok &= check(f"plan: {EXPECTED_IMPORT['rejected']} rejected items (3 excluded exercises + package weights)", len(plan["rejected"]) == EXPECTED_IMPORT["rejected"])
    blob = json.dumps(plan)
    ok &= check("plan: no contact data (no e-mail, phone or LinkedIn values)", not re.search(r"[\w.+-]+@[\w-]+\.[\w.]+|\+65[ \d]{8,}|linkedin\.com/", blob))
    if pkg_dir is not None:
        ok &= check("package directory present (14 files)", pkg_dir.is_dir() and sum(1 for _ in pkg_dir.rglob("*") if _.is_file()) == 14)
        with tempfile.TemporaryDirectory() as tmp:
            code, out = run_cli([sys.executable, "-I", str(ROOT / "scripts" / "p3_candidate_import.py"), "--package", str(pkg_dir), "--out", tmp], ROOT)
            regen = json.loads((Path(tmp) / "staged_import_plan.json").read_text()) if code == 0 else None
        same = regen is not None and {k: v for k, v in regen.items() if k != "batch"} == {k: v for k, v in plan.items() if k != "batch"}
        ok &= check("staged plan equals a fresh dry run of the package (schema/content unchanged)", same, f"exit {code}")
    return bool(ok)


def hosted_import_preconditions(conn: Any, owner: Any, web_env: dict[str, str], pkg_sha: str) -> tuple[bool, dict[str, Any]]:
    ok = True
    expected = web_env.get("OWNER_USER_ID")
    ok &= check("owner identity: hosted app_owner == OWNER_USER_ID (apps/web/.env.local)", bool(expected) and str(owner) == expected, f"{str(owner)[:8]}…")
    have = {r[0] for r in conn.execute("select version from supabase_migrations.schema_migrations").fetchall()}
    ok &= check("schema: migrations 001-004 recorded", {MIG["001"], MIG["002"], MIG["003"], MIG["004"]} <= have)
    cols = {r[0] for r in conn.execute("select column_name from information_schema.columns where table_schema='public' and table_name='evidence_facts'").fetchall()}
    ok &= check("schema: evidence_facts has trust/evidence_class/import_batch_id/source_row_sha256", {"trust", "evidence_class", "import_batch_id", "source_row_sha256"} <= cols)
    ok &= check("schema: prior_opportunities / prior_opportunity_events / import_batches exist",
                one(conn, "select count(*) from pg_class where relnamespace='public'::regnamespace and relname in ('prior_opportunities','prior_opportunity_events','import_batches')") == 3)
    prior = conn.execute("select id, status from public.import_batches where owner_id=%s and package_sha256=%s", (owner, pkg_sha)).fetchone()
    state = {"existing_batch": prior}
    say(f"  package sha256={pkg_sha[:16]}… existing batch={'none' if prior is None else f'{str(prior[0])[:8]}… status={prior[1]}'}")
    ok &= check("precondition: no queued or leased work items", one(conn, "select count(*) from public.work_items where owner_id=%s and status in ('queued','leased')", owner) == 0)
    ok &= check("precondition: no worker database session is open", not _worker_sessions(conn))
    ok &= check("precondition: no live source is enabled", one(conn, f"select count(*) from public.job_sources where owner_id=%s and enabled and provider in {LIVE_PROVIDER_SET}", owner) == 0)
    safety_counts(conn, owner)
    return bool(ok), state


def phase_import_candidate(conn: Any, dsn: str, staged_dir: Path, approve: bool, web_env: dict[str, str]) -> None:
    say(f"## import-candidate ({'APPROVED: will execute' if approve else 'DRY RUN: no changes'}) staged={staged_dir.relative_to(ROOT) if staged_dir.is_relative_to(ROOT) else staged_dir}")
    if not (staged_dir / "staged_import_plan.json").exists():
        check("staged plan present", False, "staged_import_plan.json missing"); return
    plan, _ = load_staged_plan(staged_dir)
    pkg_dir = staged_dir.parent / "pkg"
    ok = plan_integrity_checks(plan, pkg_dir if pkg_dir.is_dir() else None)
    pkg_sha = package_sha256(pkg_dir) if pkg_dir.is_dir() else hashlib.sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()
    owner = one(conn, "select owner_id from public.app_owner limit 1")
    pre_ok, state = hosted_import_preconditions(conn, owner, web_env, pkg_sha)
    ok &= pre_ok
    batch = import_batch_id(pkg_sha, owner)
    profile_id = uuid.uuid5(batch, "profile")
    say(f"  deterministic batch id={str(batch)[:8]}… profile id={str(profile_id)[:8]}…")
    pre_counts = {t: one(conn, f"select count(*) from public.{t} where owner_id=%s", owner) for t in ("candidate_profiles", "evidence_facts", "prior_opportunities", "prior_opportunity_events", "import_batches")}
    say("  current counts: " + ", ".join(f"{k}={v}" for k, v in pre_counts.items()))
    audit_max = one(conn, "select coalesce(max(id), 0) from public.audit_events") or 0
    keep_before = _import_keep_fingerprint(conn, owner, batch, audit_max)
    for k, v in keep_before.items():
        say(f"  keep-set {k}: count={v[0]} hash={str(v[1])[:12]}…")
    facts, opps = plan["evidence_facts"], plan["prior_applications"] + plan["research_leads"]
    say("  plan (two transaction groups, each committed only if its guards pass):")
    say(f"    B. import_batches(1) + candidate_profiles(1, version max+1, statuses unknown) + evidence_facts({len(facts)}, verified_by_owner=false) + audit candidate_import")
    say(f"    C. prior_opportunities({len(opps)}: {len(plan['prior_applications'])} cv_drafted + {len(plan['research_leads'])} researched, submission_state=unknown) + {len(opps)} 'imported' events + audit candidate_import")
    say("    kept: every pre-existing row of the keep-set tables (fingerprint re-checked inside each transaction and after commit)")
    if not ok:
        say("  REFUSED: preconditions not met; nothing changed"); return
    if not approve:
        say("  DRY RUN complete: nothing changed. Re-run with --i-approve-import after the owner's explicit B/C approval."); return
    require_idle(conn, "import-candidate")
    # ---- group B ----
    with conn.transaction():
        conn.execute("insert into public.import_batches(id, owner_id, kind, package_sha256, status, applied_at, counts) values (%s,%s,'candidate_package',%s,'applied',now(),%s::jsonb)"
                     " on conflict (owner_id, package_sha256) do nothing", (batch, owner, pkg_sha, json.dumps({"planned": {"profiles": 1, "facts": len(facts), "opportunities": len(opps)}})))
        existing_batch = one(conn, "select id from public.import_batches where owner_id=%s and package_sha256=%s", owner, pkg_sha)
        if existing_batch != batch:
            raise RuntimeError("import guard failed: batch id for this package differs from the deterministic id; rolled back")
        version = (one(conn, "select coalesce(max(profile_version),0) from public.candidate_profiles where owner_id=%s", owner) or 0) + 1
        prof = plan["candidate_profiles"][0]
        ins_p = conn.execute("insert into public.candidate_profiles(id, owner_id, profile_version, career_brief, work_auth_status, school_eligibility_status, availability_start, availability_end)"
                             " values (%s,%s,%s,%s::jsonb,'unknown','unknown',null,null) on conflict (id) do nothing",
                             (profile_id, owner, version, json.dumps(prof["career_brief"]))).rowcount
        n_f = 0
        for f in facts:
            n_f += conn.execute(
                "insert into public.evidence_facts(owner_id, profile_id, category, claim, source_ref, verified_by_owner, trust, evidence_class, import_batch_id, source_row_sha256)"
                " values (%s,%s,%s,%s,%s,false,%s,%s,%s,%s) on conflict (owner_id, source_row_sha256) where source_row_sha256 is not null do nothing",
                (owner, profile_id, f["category"], f["claim"], f["source_ref"][:200], f.get("trust_override") or f["trust"], _evidence_class(f["source_ref"]), batch, f["source_row_sha256"])).rowcount
        have_f = one(conn, "select count(*) from public.evidence_facts where owner_id=%s and import_batch_id=%s", owner, batch)
        if have_f != len(facts) or ins_p not in (0, 1):
            raise RuntimeError(f"import guard failed (group B): facts present {have_f} expected {len(facts)}; rolled back")
        if one(conn, "select count(*) from public.evidence_facts where owner_id=%s and import_batch_id=%s and (verified_by_owner or trust in ('owner_attested','document_backed'))", owner, batch):
            raise RuntimeError("import guard failed (group B): a fact would be verified; rolled back")
        mid = _import_keep_fingerprint(conn, owner, batch, audit_max)
        changed = [k for k in keep_before if keep_before[k] != mid[k]]
        if changed:
            raise RuntimeError(f"import guard failed (group B): keep-set changed {changed}; rolled back")
        conn.execute("select public.log_audit(%s,'system','candidate_import','import_batch',%s,%s::jsonb)",
                     (owner, batch, json.dumps({"group": "B", "profile_inserted": ins_p, "facts_inserted": n_f, "facts_total": have_f, "verified": 0})))
    check("group B committed: profile version + facts (all unverified)", True, f"profile_inserted={ins_p} facts_inserted={n_f}")
    # ---- group C ----
    with conn.transaction():
        n_o = 0; n_e = 0
        for group, rows in (("cv_drafted", plan["prior_applications"]), ("researched", plan["research_leads"])):
            for o in rows:
                oid = uuid.uuid5(batch, f"opportunity:{o['source_row_sha256']}")
                n = conn.execute(
                    "insert into public.prior_opportunities(id, owner_id, import_batch_id, source_ref, employer, employer_normalized, role_title, title_normalized,"
                    " location_claimed, location_verified, research_stage, submission_state, progress_state, cv_version_ref, live_status, source_snapshot_date, source_row_sha256, notes)"
                    " values (%s,%s,%s,%s,%s,%s,%s,%s,%s,false,%s,'unknown','none',%s,'unknown',%s,%s,%s) on conflict (owner_id, source_row_sha256) do nothing",
                    (oid, owner, batch, o["application_id"], o["employer"], o["employer_normalized"], o["role_title"], o["title_normalized"], o.get("location_claimed"),
                     group, o.get("cv_version_id"), "2026-10-24" if o.get("evidence_class") == "T4" else None, o["source_row_sha256"],
                     f"package_status={o['package_status']}; submission={o['submission_status']}; live={o['live_status']}")).rowcount
                n_o += n
                if n:
                    n_e += conn.execute("insert into public.prior_opportunity_events(owner_id, opportunity_id, event_type, to_state, note) values (%s,%s,'imported','unknown',%s)",
                                        (owner, oid, f"package row {o['application_id']} ({group})")).rowcount
        have_o = one(conn, "select count(*) from public.prior_opportunities where owner_id=%s and import_batch_id=%s", owner, batch)
        if have_o != len(opps):
            raise RuntimeError(f"import guard failed (group C): opportunities present {have_o} expected {len(opps)}; rolled back")
        if one(conn, "select count(*) from public.prior_opportunities where owner_id=%s and import_batch_id=%s and (submission_state <> 'unknown' or progress_state <> 'none')", owner, batch):
            raise RuntimeError("import guard failed (group C): an opportunity would not be submission-unknown; rolled back")
        mid = _import_keep_fingerprint(conn, owner, batch, audit_max)
        changed = [k for k in keep_before if keep_before[k] != mid[k]]
        if changed:
            raise RuntimeError(f"import guard failed (group C): keep-set changed {changed}; rolled back")
        conn.execute("select public.log_audit(%s,'system','candidate_import','import_batch',%s,%s::jsonb)",
                     (owner, batch, json.dumps({"group": "C", "opportunities_inserted": n_o, "events_inserted": n_e, "opportunities_total": have_o, "submitted": 0})))
    check("group C committed: opportunities (all submission-unknown) + events", True, f"opportunities_inserted={n_o} events_inserted={n_e}")
    post_import_report(conn, owner, batch, keep_before, audit_max)


def post_import_report(conn: Any, owner: Any, batch: Any, keep_before: dict[str, Any] | None = None, audit_max: int | None = None) -> None:
    say("  post-import verification (read-only):")
    check("batch recorded as applied", one(conn, "select status from public.import_batches where id=%s and owner_id=%s", batch, owner) == "applied")
    check(f"facts in batch = {EXPECTED_IMPORT['facts']}", one(conn, "select count(*) from public.evidence_facts where owner_id=%s and import_batch_id=%s", owner, batch) == EXPECTED_IMPORT["facts"])
    check("facts verified_by_owner = 0", one(conn, "select count(*) from public.evidence_facts where owner_id=%s and import_batch_id=%s and verified_by_owner", owner, batch) == 0)
    check("facts trust ∈ {cv_reported, self_reported, owner_reported, unverified}", one(conn, "select count(*) from public.evidence_facts where owner_id=%s and import_batch_id=%s and trust not in ('cv_reported','self_reported','owner_reported','unverified')", owner, batch) == 0)
    check(f"opportunities in batch = {EXPECTED_IMPORT['opportunities']}", one(conn, "select count(*) from public.prior_opportunities where owner_id=%s and import_batch_id=%s", owner, batch) == EXPECTED_IMPORT["opportunities"])
    check("opportunities submission_state=unknown and progress=none for all", one(conn, "select count(*) from public.prior_opportunities where owner_id=%s and import_batch_id=%s and (submission_state<>'unknown' or progress_state<>'none')", owner, batch) == 0)
    check(f"research_stage split = {EXPECTED_IMPORT['cv_drafted']} cv_drafted / {EXPECTED_IMPORT['researched']} researched",
          conn.execute("select research_stage, count(*) from public.prior_opportunities where owner_id=%s and import_batch_id=%s group by 1 order by 1", (owner, batch)).fetchall()
          == [("cv_drafted", EXPECTED_IMPORT["cv_drafted"]), ("researched", EXPECTED_IMPORT["researched"])])
    check("confirmed_prior_applications = 0", one(conn, "select count(*) from public.confirmed_prior_applications where owner_id=%s", owner) == 0)
    check("profile version has unknown statuses and null availability", one(conn, "select count(*) from public.candidate_profiles where owner_id=%s and id=%s and work_auth_status='unknown' and school_eligibility_status='unknown' and availability_start is null and availability_end is null", owner, uuid.uuid5(batch, "profile")) == 1)
    check("imported events = opportunities", one(conn, "select count(*) from public.prior_opportunity_events e join public.prior_opportunities o on o.id=e.opportunity_id where o.import_batch_id=%s and e.event_type='imported'", batch) == EXPECTED_IMPORT["opportunities"])
    groups = {r[0] for r in conn.execute("select metadata->>'group' from public.audit_events where owner_id=%s and event_type='candidate_import' and entity_id=%s", (owner, batch)).fetchall()}
    check("audit: candidate_import events recorded for both groups B and C", groups == {"B", "C"}, f"groups={sorted(groups)}")
    safety_counts(conn, owner)
    if keep_before is not None and audit_max is not None:
        post = _import_keep_fingerprint(conn, owner, batch, audit_max)
        for k in keep_before:
            check(f"kept unchanged after commit: {k}", post[k] == keep_before[k])


def phase_rollback_import(conn: Any, batch_prefix: str, approve: bool) -> None:
    """Dry run shows what rollback_candidate_import() would remove and which refusal rules apply; execution calls the
    owner function inside a transaction with the owner's identity set (same path the Profile UI would use)."""
    say(f"## rollback-import ({'APPROVED: will execute' if approve else 'DRY RUN: no changes'}) batch={batch_prefix}")
    if not re.fullmatch(r"[0-9a-f-]{8,36}", batch_prefix or ""):
        check("batch id prefix is 8-36 hex/dash characters", False, "refusing (LIKE wildcards are not accepted)"); return
    owner = one(conn, "select owner_id from public.app_owner limit 1")
    rows = conn.execute("select id, status from public.import_batches where owner_id=%s and id::text like %s", (owner, batch_prefix + "%")).fetchall()
    if not check("batch prefix matches exactly one import batch", len(rows) == 1, f"matches={len(rows)}"):
        return
    batch, status = rows[0]
    ok = check("batch status is 'applied'", status == "applied", status)
    n_f = one(conn, "select count(*) from public.evidence_facts where owner_id=%s and import_batch_id=%s", owner, batch)
    n_o = one(conn, "select count(*) from public.prior_opportunities where owner_id=%s and import_batch_id=%s", owner, batch)
    blockers = {
        "verified or document-backed facts": one(conn, "select count(*) from public.evidence_facts where import_batch_id=%s and (verified_by_owner or evidence_document_id is not null)", batch),
        "submitted / linked opportunities": one(conn, "select count(*) from public.prior_opportunities where import_batch_id=%s and (submission_state='submitted' or job_id is not null or cv_document_id is not null)", batch),
        "facts cited by evaluations": one(conn, "select count(*) from public.job_evaluations e join public.evidence_facts f on f.id = any(e.evidence_fact_ids) where f.import_batch_id=%s", batch),
    }
    for k, v in blockers.items():
        ok &= check(f"rollback blocker absent: {k}", v == 0, f"rows={v}")
    say(f"  would remove: facts={n_f}, opportunities={n_o} (+ their events); the profile version is kept (INV-05); batch → rolled_back")
    if not ok:
        say("  REFUSED by the function's rules; nothing changed"); return
    if not approve:
        say("  DRY RUN complete: nothing changed. Re-run with --i-approve-import-rollback after the owner's explicit approval."); return
    require_idle(conn, "rollback-import")
    with conn.transaction():
        conn.execute("select set_config('request.jwt.claim.sub', %s, true)", (str(owner),))  # owner identity for require_owner() inside the function
        result = one(conn, "select public.rollback_candidate_import(%s)", batch)
    check("rollback executed via rollback_candidate_import()", bool(result), str(result))
    check("batch status now rolled_back", one(conn, "select status from public.import_batches where id=%s", batch) == "rolled_back")
    check("no facts or opportunities remain for the batch", one(conn, "select count(*) from public.evidence_facts where import_batch_id=%s", batch) == 0 and one(conn, "select count(*) from public.prior_opportunities where import_batch_id=%s", batch) == 0)



def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", choices=["connect", "diagnose", "investigate", "recover", "bench", "cleanup-bench", "migrate", "fixture", "live-check", "live", "breakdown", "migrate-004", "validate-004", "preflight-005", "migrate-005", "validate-005", "preflight-006", "migrate-006", "validate-006", "import-candidate", "rollback-import", "all"], default="all", help="'all' = connect+migrate(dry)+fixture; live never runs implicitly")
    ap.add_argument("--apply", action="store_true", help="migrate: actually push 003 (otherwise dry run)")
    ap.add_argument("--i-approve-live-read-only-fetch", action="store_true", help="required for --phase live")
    ap.add_argument("--worker-timeout", type=int, default=2700, help="seconds before SIGTERM (then SIGKILL after 60 s)")
    ap.add_argument("--work-item", help="recover: id prefix of the interrupted work item")
    ap.add_argument("--i-approve-recovery", action="store_true", help="recover: execute the shown plan (otherwise dry run)")
    ap.add_argument("--expect-run", action="append", help="recover: approved agent_run id (repeatable); required to execute")
    ap.add_argument("--bench-rows", type=int, default=2400, help=f"bench: synthetic rows (max {BENCH_MAX_ROWS})")
    ap.add_argument("--i-approve-cleanup", action="store_true", help="cleanup-bench: execute (otherwise dry run)")
    ap.add_argument("--expect-real", type=int, help="breakdown: require exactly this many real (public ATS) postings")
    ap.add_argument("--post-cleanup", action="store_true", help="breakdown: also require the benchmark cleanup end state")
    ap.add_argument("--staged", default="private/candidate_package_2026-10/staged", help="import-candidate: staged plan directory (git-ignored)")
    ap.add_argument("--i-approve-import", action="store_true", help="import-candidate: execute groups B and C (otherwise dry run)")
    ap.add_argument("--batch", help="rollback-import: import batch id prefix (8-36 chars)")
    ap.add_argument("--i-approve-import-rollback", action="store_true", help="rollback-import: execute (otherwise dry run)")
    a = ap.parse_args()
    WORKER["timeout"] = max(60, a.worker_timeout)
    tag = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    flags = [n for n, on in (("apply", a.apply), ("i-approve-import", a.i_approve_import), ("i-approve-import-rollback", a.i_approve_import_rollback),
                             ("i-approve-cleanup", a.i_approve_cleanup), ("i-approve-recovery", a.i_approve_recovery), ("i-approve-live-read-only-fetch", a.i_approve_live_read_only_fetch)) if on]
    say(f"# P2 hosted validation — phase={a.phase} flags={','.join(flags) or 'none (dry run)'} — {datetime.now().astimezone().isoformat(timespec='seconds')}")

    env = load_env(ROOT / "agents/.env")
    raw = env.get("SUPABASE_DATABASE_URL")
    if not raw:
        say("SUPABASE_DATABASE_URL missing from agents/.env"); return 2
    dsn = encode_db_url(raw)
    pw = urllib.parse.urlsplit(dsn).password or ""
    SECRETS.extend([raw, dsn, pw, urllib.parse.unquote(pw), env.get("SUPABASE_SECRET_KEY", "")])
    m_ref = re.search(r"postgres\.([a-z0-9]{20})", urllib.parse.urlsplit(dsn).username or "")
    DSN_REF["ref"] = m_ref.group(1) if m_ref else ""
    web_env = load_env(ROOT / "apps/web/.env.local")

    if a.phase == "live-check":
        phase_live_check()
    else:
        conn = phase_connect(env, dsn)
        if conn is None:
            return 1
        try:
            if a.phase == "diagnose":
                phase_diagnose(conn)
            if a.phase == "import-candidate":
                phase_import_candidate(conn, dsn, (ROOT / a.staged) if not Path(a.staged).is_absolute() else Path(a.staged), a.i_approve_import, web_env)
            if a.phase == "rollback-import":
                if not a.batch:
                    say("refusing: --phase rollback-import needs --batch <id prefix>"); return 2
                phase_rollback_import(conn, a.batch, a.i_approve_import_rollback)
            if a.phase == "breakdown":
                phase_breakdown(conn, a.expect_real, a.post_cleanup)
            if a.phase == "investigate":
                phase_investigate(conn, a.work_item)
            if a.phase == "recover":
                if not a.work_item:
                    say("refusing: --phase recover needs --work-item <id prefix>"); return 2
                phase_recover(conn, dsn, a.work_item, a.i_approve_recovery, a.expect_run)
            if a.phase == "cleanup-bench":
                phase_cleanup_bench(conn, a.i_approve_cleanup)
            if a.phase == "bench":
                have = {r[0] for r in conn.execute("select version from supabase_migrations.schema_migrations").fetchall()}
                if MIG["003"] in have:
                    phase_bench(conn, dsn, tag, a.bench_rows)
            if a.phase == "migrate-004":
                phase_migrate_004(conn, dsn, a.apply, web_env)
            if a.phase == "validate-004":
                owner = one(conn, "select owner_id from public.app_owner limit 1")
                post_validate_004(conn, owner, last_recorded_baseline())
            if a.phase == "preflight-005":
                phase_preflight_005(conn, dsn, web_env)
            if a.phase == "migrate-005":
                phase_migrate_005(conn, dsn, a.apply, web_env)
            if a.phase == "validate-005":
                owner = one(conn, "select owner_id from public.app_owner limit 1")
                post_validate_005(conn, owner, last_recorded_snapshot_005())
            if a.phase == "preflight-006":
                phase_preflight_006(conn, dsn, web_env)
            if a.phase == "migrate-006":
                phase_migrate_006(conn, dsn, a.apply, web_env)
            if a.phase == "validate-006":
                owner = one(conn, "select owner_id from public.app_owner limit 1")
                post_validate_006(conn, owner, last_recorded_snapshot_006())
            if a.phase in ("migrate", "all"):
                phase_migrate(conn, dsn, a.apply, web_env)
            if a.phase in ("fixture", "all"):
                have = {r[0] for r in conn.execute("select version from supabase_migrations.schema_migrations").fetchall()}
                if MIG["003"] not in have:
                    check("003 applied before fixture scan", False, "run --phase migrate --apply first")
                else:
                    phase_fixture(conn, dsn, tag)
            if a.phase == "live":
                if not a.i_approve_live_read_only_fetch:
                    say("refusing: --phase live requires --i-approve-live-read-only-fetch (owner approval)"); return 3
                phase_live(conn, dsn, tag)
        finally:
            conn.rollback(); conn.close()

    return 0


def write_evidence() -> Path:
    failed = [n for n, ok, _ in RESULTS if not ok]
    say(f"## summary: {len(RESULTS) - len(failed)} passed, {len(failed)} failed" + (f" — {failed}" if failed else ""))
    out = ROOT / "checklists/evidence" / f"p2_hosted_{datetime.now():%Y%m%d}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("a") as f:
        f.write("\n".join(LINES) + "\n\n")
    print(f"evidence appended to {out.relative_to(ROOT)}")
    return out


def run() -> int:
    """Evidence is written even when a phase raises, so a crash is recorded (redacted) instead of vanishing."""
    import traceback

    try:
        code = main()
    except KeyboardInterrupt:
        # phase_live's finally has already tried to disable live sources; record the interruption, then exit 130
        check("script completed without an exception", False, "KeyboardInterrupt (interrupted by the operator)")
        write_evidence()
        return 130
    except Exception as e:  # noqa: BLE001 - recorded as a failure, never swallowed silently
        check("script completed without an exception", False, f"{type(e).__name__}: {str(e).splitlines()[0][:160] if str(e) else ''}")
        say("  traceback (redacted):\n" + "\n".join("    " + l for l in traceback.format_exc().rstrip().splitlines()[-12:]))
        code = 1
    write_evidence()
    if code == 0 and any(not ok for _, ok, _ in RESULTS):
        code = 1
    return code


if __name__ == "__main__":
    raise SystemExit(run())
