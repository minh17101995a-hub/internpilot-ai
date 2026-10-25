#!/usr/bin/env python3
"""P2 hosted validation against the owner's Supabase project (checklists/P2_PHASE_GATE.md "Hosted record").

Run from the repo root with the agents venv (macOS Terminal):

    agents/.venv/bin/python scripts/p2_hosted_validate.py --phase connect
    agents/.venv/bin/python scripts/p2_hosted_validate.py --phase migrate            # dry run only
    agents/.venv/bin/python scripts/p2_hosted_validate.py --phase migrate --apply    # applies 003 via `supabase db push`
    agents/.venv/bin/python scripts/p2_hosted_validate.py --phase fixture            # synthetic board, two scans, no dupes
    agents/.venv/bin/python scripts/p2_hosted_validate.py --phase live-check         # public board ids, NO DB writes
    agents/.venv/bin/python scripts/p2_hosted_validate.py --phase live --i-approve-live-read-only-fetch

Policy: reads `agents/.env` but never modifies it, never prints secret values, only GETs public endpoints,
never enqueues or executes `execute_application`, never resets or drops anything. Live fetching happens only in a
child worker process whose environment carries ENABLE_REAL_JOB_FETCH=true for that one run; the live sources are
disabled again afterwards so the daily schedule stays fixture-first. Evidence (secret-free) is appended to
checklists/evidence/p2_hosted_<date>.md.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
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

MIG = {"001": "20261025000000", "002": "20261025000100", "003": "20261025000200"}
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


def say(msg: str) -> None:
    for s in SECRETS:
        if s:
            msg = msg.replace(s, "<redacted>")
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
    row = conn.execute(sql, args).fetchone()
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
        r = subprocess.run(args, cwd=cwd, capture_output=True, text=True, timeout=600, check=False, stdin=subprocess.DEVNULL)
    except FileNotFoundError as e:
        return 127, str(e)
    out = (r.stdout or "") + (r.stderr or "")
    for s in SECRETS:
        if s:
            out = out.replace(s, "<redacted>")
    return r.returncode, out


PENDING_003 = "20261025000200_003_p2_scout.sql"
MIGRATIONS_DIR = ROOT / "supabase" / "migrations"


def push_command(dsn: str, *, dry_run: bool) -> list[str]:
    """`supabase db push` against the pooler URL. The real push passes the CLI's documented `--yes` flag so the
    interactive 'Do you want to push these migrations?' prompt is answered affirmatively instead of defaulting to No
    in a non-TTY subprocess. Never `db reset`, `migration repair`, `--include-all` or any force option."""
    cmd = ["npx", "supabase", "db", "push", "--db-url", dsn]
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


def phase_migrate(conn: Any, dsn: str, apply: bool, web_env: dict[str, str] | None = None) -> None:
    say("## migrate (003_p2_scout)")
    sql = (MIGRATIONS_DIR / PENDING_003).read_text()
    destructive = re.search(r"\b(drop|truncate|delete\s+from|reset)\b", sql, re.I)
    check("003 is additive only (no drop/truncate/delete/reset)", destructive is None)
    say("  003 statements: " + "; ".join(l.split("--")[0].strip()[:70] for l in sql.splitlines() if l.strip() and not l.strip().startswith("--")))
    local_files = sorted(p.name for p in MIGRATIONS_DIR.glob("*.sql"))
    check("local migrations dir holds exactly 001, 002, 003", local_files == ["20261025000000_001_initial.sql", "20261025000100_002_p0_review.sql", PENDING_003], str(local_files))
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


def run_worker(tag: str, extra_env: dict[str, str], dsn: str) -> tuple[int, str]:
    wenv = {**os.environ, "SUPABASE_DATABASE_URL": dsn, "SUBMISSION_MODE": "disabled", "MODEL_CALLS_ENABLED": "false",
            "DAILY_APPLICATION_LIMIT": "0", "WORKER_ID": f"p2-hosted-{tag}", **extra_env}
    return _run_worker(str(ROOT / "agents/.venv/bin/python"), wenv)


def _run_worker(py: str, wenv: dict[str, str]) -> tuple[int, str]:
    r = subprocess.run([py, "-m", "internpilot.worker", "--once", "drain"], cwd=ROOT / "agents", env=wenv, capture_output=True, text=True, timeout=900, check=False)
    out = (r.stdout or "") + (r.stderr or "")
    for s in SECRETS:
        if s:
            out = out.replace(s, "<redacted>")
    return r.returncode, out


def enqueue_and_drain(conn: Any, owner: Any, key: str, tag: str, extra_env: dict[str, str], dsn: str) -> tuple[Any, Any]:
    require_idle(conn, "enqueue scan_manual")
    with conn.transaction():
        wid = one(conn, "select public.enqueue_system_work(%s,'scan_manual','{}'::jsonb,%s)", owner, key)
    visible = committed_status(dsn, wid)
    if not check(f"scan_manual work item committed and claimable by another connection [{tag}]", visible == "queued", f"status seen by a second connection={visible}"):
        say("  worker NOT started: the item is not visible outside this connection")
        return wid, None
    code, out = run_worker(tag, extra_env, dsn)
    say("  worker drain output (last lines):\n" + "\n".join("    " + l[:160] for l in out.strip().splitlines()[-6:]))
    check(f"worker drain exit 0 [{tag}]", code == 0, f"exit {code}")
    conn.rollback()
    st = one(conn, "select status from public.work_items where id=%s", wid)
    check(f"work_item scan_manual succeeded [{tag}]", st == "succeeded", f"status={st}")
    run = conn.execute("select id, status, result_summary, source_summary, errors from public.agent_runs where owner_id=%s and idempotency_key=%s", (owner, f"run:{wid}")).fetchone()
    check(f"agent_runs row written for the work item [{tag}]", run is not None, f"status={run[1] if run else None}")
    if run:
        say(f"  run {str(run[0])[:8]}… status={run[1]} result={json.dumps(run[2])}")
        for sid, s in (run[3] or {}).items():
            say(f"    source {s.get('provider')}:{s.get('site_token')} status={s.get('status')} fetched={s.get('fetched')} inserted={s.get('inserted')} updated={s.get('updated')} unchanged={s.get('unchanged')} invalid={s.get('invalid')} error={s.get('error_code')} {str(s.get('error_message') or '')[:100]}")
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


def adapter_probe_url(provider: str, token: str) -> str:
    """The exact first request each live adapter makes (sources/greenhouse.py BASE, sources/lever.py page 0)."""
    if provider == "greenhouse":
        return f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true"
    return f"https://api.lever.co/v0/postings/{token}?mode=json&limit=100&skip=0"


def phase_live_check() -> None:
    """Public read-only GETs of the exact adapter URLs through the repo's SafeHttpClient (5 MB cap, allowlist,
    SSRF guard, 1 req/s). No database access, nothing stored. Predicts whether the live scan can succeed."""
    say("## live-check (exact adapter URLs; public GETs; no DB writes)")
    from internpilot.config import Settings  # type: ignore
    from internpilot.net import MAX_BYTES, HttpError, SafeHttpClient, is_size_cap  # type: ignore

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


def phase_live(conn: Any, dsn: str, tag: str) -> None:
    """One-time, owner-approved, read-only discovery on exactly the four LIVE_BOARDS. Live sources are always disabled
    again afterwards (finally), including when the guard refuses, the worker fails or times out, or an exception occurs."""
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
        check("fixture jobs still 12 and labelled synthetic", one(conn, "select count(*) from public.jobs j join public.job_sources s on s.id=j.source_id where j.owner_id=%s and s.provider='fixture'", owner) == 12)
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
def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", choices=["connect", "diagnose", "migrate", "fixture", "live-check", "live", "all"], default="all", help="'all' = connect+migrate(dry)+fixture; live never runs implicitly")
    ap.add_argument("--apply", action="store_true", help="migrate: actually push 003 (otherwise dry run)")
    ap.add_argument("--i-approve-live-read-only-fetch", action="store_true", help="required for --phase live")
    a = ap.parse_args()
    tag = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    say(f"# P2 hosted validation — phase={a.phase} apply={a.apply} — {datetime.now().astimezone().isoformat(timespec='seconds')}")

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
