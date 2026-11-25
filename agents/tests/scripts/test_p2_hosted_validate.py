"""Regression tests for the migration-apply confirmation handling in scripts/p2_hosted_validate.py.

Background (checklists/evidence/p2_hosted_20261025.md, 19:40 SGT): `supabase db push` showed an interactive
"Do you want to push these migrations?" prompt; in the non-TTY subprocess it resolved to "No" and exited 1 with
"context canceled". The fix passes the CLI's `--yes` flag on the real push only, keeps the dry run read-only, and
refuses to push unless the dry run lists exactly 003 and the connection is the P1-validated development project.
No database, network or CLI is used here: `run_cli` and the connection are faked.
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts" / "p2_hosted_validate.py"

DRY_RUN_ONLY_003 = """Finished supabase db push.
DRY RUN: migrations will *not* be pushed to the database.
Connecting to remote database...
Would push these migrations:
 • 20261025000200_003_p2_scout.sql
"""
DRY_RUN_TWO = DRY_RUN_ONLY_003 + " • 20261026000000_004_future.sql\n"
DRY_RUN_NONE = "Connecting to remote database...\nRemote database is up to date.\n"
NPM_CANCELLED = "Need to install the following packages:\nsupabase@2.122.0\nOk to proceed? (y) npm error canceled\n"
OWNER = "357b8ddf-0000-4000-8000-000000000000"
DSN = "postgresql://postgres.abcdefghijklmnopqrst:secret-pw@aws-0-ap-southeast-1.pooler.supabase.com:5432/postgres"


@pytest.fixture()
def mod():
    spec = importlib.util.spec_from_file_location("p2_hosted_validate", SCRIPT)
    assert spec and spec.loader
    m = importlib.util.module_from_spec(spec)
    sys.modules["p2_hosted_validate"] = m
    spec.loader.exec_module(m)
    m.RESULTS.clear()
    m.LINES.clear()
    m.DSN_REF["ref"] = "abcdefghijklmnopqrst"
    return m


class FakeConn:
    """Answers the handful of catalogue queries phase_migrate issues; records nothing."""

    def __init__(self, recorded: set[str], owner: str | None = OWNER):
        self.recorded = recorded
        self.owner = owner
        self.rolled_back = 0

    def execute(self, sql: str, args: Any = None):
        return _Cur(self, sql)

    def rollback(self) -> None:
        self.rolled_back += 1


class _Cur:
    def __init__(self, conn: FakeConn, sql: str):
        self.conn, self.sql = conn, sql.lower()

    def fetchall(self):
        if "schema_migrations" in self.sql:
            return [(v,) for v in sorted(self.conn.recorded)]
        if "table_name='jobs'" in self.sql:
            return [("consecutive_misses",)] if "20261025000200" in self.conn.recorded else []
        if "table_name='job_sources'" in self.sql:
            return (
                [("last_error",), ("last_run_id",)]
                if "20261025000200" in self.conn.recorded
                else []
            )
        if "pg_indexes" in self.sql:
            return (
                [("idx_jobs_owner_status_seen",), ("idx_jobs_owner_source_ext",)]
                if "20261025000200" in self.conn.recorded
                else []
            )
        return []

    def fetchone(self):
        if "app_owner" in self.sql:
            return (self.conn.owner,) if self.conn.owner else None
        if "relrowsecurity" in self.sql:
            return (0,)
        return None


def fake_cli(conn: FakeConn, dry_out: str, push_exit: int = 0):
    """A run_cli double: dry runs return `dry_out`; a real push 'applies' 003 to the fake catalogue."""
    calls: list[list[str]] = []

    def run(args: list[str], cwd: Path):
        calls.append(list(args))
        if "--dry-run" in args:
            if "20261025000200" in conn.recorded:
                return 0, DRY_RUN_NONE
            return 0, dry_out
        if "--yes" in args:
            if push_exit == 0:
                conn.recorded.add("20261025000200")
            return (
                push_exit,
                "Applying migration 20261025000200_003_p2_scout.sql...\nFinished supabase db push.\n",
            )
        raise AssertionError(f"unexpected command {args}")

    return run, calls


def failed(mod) -> list[str]:
    return [n for n, ok, _ in mod.RESULTS if not ok]


# ---- command shape -------------------------------------------------------------------------------------------------
def test_real_push_uses_yes_flag_and_nothing_destructive(mod):
    cmd = mod.push_command(DSN, dry_run=False)
    assert cmd[:4] == ["npx", "supabase@2.122.0", "db", "push"]                       # pinned CLI (P4.4 G-A), never "latest"
    assert "--yes" in cmd and "--dry-run" not in cmd
    assert "--db-url" in cmd and cmd[cmd.index("--db-url") + 1] == DSN
    forbidden = {
        "reset",
        "repair",
        "--include-all",
        "--include-roles",
        "--include-seed",
        "--force",
        "-f",
    }
    assert not forbidden & set(cmd)


def test_dry_run_is_read_only_and_never_auto_confirms(mod):
    cmd = mod.push_command(DSN, dry_run=True)
    assert "--dry-run" in cmd and "--yes" not in cmd


def test_run_cli_closes_stdin_so_prompts_cannot_be_answered_implicitly(mod, monkeypatch):
    seen: dict[str, Any] = {}

    def fake_run(args, **kw):
        seen.update(kw)

        class R:
            returncode, stdout, stderr = 0, "ok", ""

        return R()

    monkeypatch.setattr(subprocess, "run", fake_run)
    mod.SECRETS[:] = ["secret-pw"]
    code, _out = mod.run_cli(["npx", "supabase", "--version"], ROOT)
    assert code == 0 and seen["stdin"] is subprocess.DEVNULL and seen["capture_output"] is True


def test_cli_output_is_redacted(mod, monkeypatch):
    def fake_run(args, **kw):
        class R:
            returncode, stdout, stderr = 1, f"error connecting with {DSN}", "pw=secret-pw"

        return R()

    monkeypatch.setattr(subprocess, "run", fake_run)
    mod.SECRETS[:] = [DSN, "secret-pw"]
    _, out = mod.run_cli(["npx", "supabase", "db", "push"], ROOT)
    assert DSN not in out and "secret-pw" not in out and "<redacted>" in out


# ---- pending-list parsing -----------------------------------------------------------------------------------------
def test_parse_pending_exactly_003(mod):
    assert mod.parse_pending(DRY_RUN_ONLY_003) == [mod.PENDING_003]


def test_parse_pending_rejects_extra_or_missing(mod):
    assert mod.parse_pending(DRY_RUN_TWO) == [mod.PENDING_003, "20261026000000_004_future.sql"]
    assert mod.parse_pending(DRY_RUN_NONE) == []
    assert mod.parse_pending(NPM_CANCELLED) == []


# ---- end-to-end apply flow with fakes -----------------------------------------------------------------------------
def test_apply_pushes_once_with_yes_when_only_003_pending_and_project_confirmed(mod, monkeypatch):
    conn = FakeConn({"20261025000000", "20261025000100"})
    run, calls = fake_cli(conn, DRY_RUN_ONLY_003)
    monkeypatch.setattr(mod, "run_cli", run)
    mod.phase_migrate(conn, DSN, apply=True, web_env={"OWNER_USER_ID": OWNER})
    flags = [("--dry-run" if "--dry-run" in c else "--yes") for c in calls]
    assert flags == ["--dry-run", "--yes", "--dry-run"], flags
    assert "20261025000200" in conn.recorded
    assert failed(mod) == []
    assert any(n.startswith("supabase db push --yes") and ok for n, ok, _ in mod.RESULTS)


def test_apply_refused_when_pending_list_is_not_exactly_003(mod, monkeypatch):
    conn = FakeConn({"20261025000000", "20261025000100"})
    run, calls = fake_cli(conn, DRY_RUN_TWO)
    monkeypatch.setattr(mod, "run_cli", run)
    mod.phase_migrate(conn, DSN, apply=True, web_env={"OWNER_USER_ID": OWNER})
    assert all("--yes" not in c for c in calls), calls
    assert "20261025000200" not in conn.recorded
    assert "dry run lists exactly one pending migration: 003" in failed(mod)


def test_apply_refused_when_npm_prompt_cancels_dry_run(mod, monkeypatch):
    conn = FakeConn({"20261025000000", "20261025000100"})
    calls: list[list[str]] = []

    def run(args, cwd):
        calls.append(list(args))
        return 1, NPM_CANCELLED

    monkeypatch.setattr(mod, "run_cli", run)
    mod.phase_migrate(conn, DSN, apply=True, web_env={"OWNER_USER_ID": OWNER})
    assert len(calls) == 1 and "--dry-run" in calls[0]


def test_apply_refused_when_hosted_owner_differs_from_web_env(mod, monkeypatch):
    conn = FakeConn(
        {"20261025000000", "20261025000100"}, owner="11111111-2222-4333-8444-555555555555"
    )
    run, calls = fake_cli(conn, DRY_RUN_ONLY_003)
    monkeypatch.setattr(mod, "run_cli", run)
    mod.phase_migrate(conn, DSN, apply=True, web_env={"OWNER_USER_ID": OWNER})
    assert all("--yes" not in c for c in calls)
    assert "target project: hosted app_owner == OWNER_USER_ID (apps/web/.env.local)" in failed(mod)


def test_apply_refused_when_001_002_not_recorded(mod, monkeypatch):
    conn = FakeConn({"20261025000000"})
    run, calls = fake_cli(conn, DRY_RUN_ONLY_003)
    monkeypatch.setattr(mod, "run_cli", run)
    mod.phase_migrate(conn, DSN, apply=True, web_env={"OWNER_USER_ID": OWNER})
    assert all("--yes" not in c for c in calls)


def test_dry_run_mode_never_pushes(mod, monkeypatch):
    conn = FakeConn({"20261025000000", "20261025000100"})
    run, calls = fake_cli(conn, DRY_RUN_ONLY_003)
    monkeypatch.setattr(mod, "run_cli", run)
    mod.phase_migrate(conn, DSN, apply=False, web_env={"OWNER_USER_ID": OWNER})
    assert [c for c in calls if "--yes" in c] == [] and len(calls) == 1
    assert "20261025000200" not in conn.recorded


def test_push_failure_is_reported_not_hidden(mod, monkeypatch):
    conn = FakeConn({"20261025000000", "20261025000100"})
    run, _calls = fake_cli(conn, DRY_RUN_ONLY_003, push_exit=1)
    monkeypatch.setattr(mod, "run_cli", run)
    mod.phase_migrate(conn, DSN, apply=True, web_env={"OWNER_USER_ID": OWNER})
    assert "supabase db push --yes exit 0" in failed(mod)
    assert "003 recorded in schema_migrations" in failed(mod)


def test_already_applied_skips_push(mod, monkeypatch):
    conn = FakeConn({"20261025000000", "20261025000100", "20261025000200"})
    calls: list[list[str]] = []
    monkeypatch.setattr(mod, "run_cli", lambda args, cwd: calls.append(list(args)) or (0, ""))
    mod.phase_migrate(conn, DSN, apply=True, web_env={"OWNER_USER_ID": OWNER})
    assert calls == [] and failed(mod) == []


# ---- queue visibility (root cause of the 19:53 SGT hosted run: 'drained 0 item(s)', status=None) -----------------
class _Info:
    def __init__(self, status):
        self.transaction_status = status


class _TxConn:
    def __init__(self, status):
        self.info = _Info(status)


def test_validator_connection_is_autocommit(mod, monkeypatch):
    seen: dict[str, Any] = {}

    class FakePsycopg:
        @staticmethod
        def connect(dsn, **kw):
            seen.update(kw)
            return object()

    monkeypatch.setattr(mod, "psycopg", FakePsycopg)
    mod.connect(DSN)
    assert seen["autocommit"] is True, (
        "autocommit=False turns transaction() blocks into uncommitted savepoints"
    )


def test_require_idle_refuses_write_inside_open_transaction(mod):
    pq = pytest.importorskip("psycopg").pq
    mod.require_idle(_TxConn(pq.TransactionStatus.IDLE), "enqueue")  # no error
    for st in (pq.TransactionStatus.INTRANS, pq.TransactionStatus.INERROR):
        with pytest.raises(RuntimeError, match="open transaction"):
            mod.require_idle(_TxConn(st), "enqueue")


def test_worker_not_started_when_item_not_visible_to_other_connection(mod, monkeypatch):
    pq = pytest.importorskip("psycopg").pq

    class Conn(_TxConn):
        def transaction(self):
            import contextlib

            return contextlib.nullcontext()

        def execute(self, sql, args=None):
            class C:
                def fetchone(self_inner):
                    return ("11111111-1111-4111-8111-111111111111",)

            return C()

    started: list[bool] = []
    monkeypatch.setattr(mod, "committed_status", lambda dsn, wid: None)
    monkeypatch.setattr(mod, "run_worker", lambda *a, **k: started.append(True) or (0, ""))
    _wid, run = mod.enqueue_and_drain(Conn(pq.TransactionStatus.IDLE), OWNER, "k", "t", {}, DSN)
    assert started == [] and run is None
    assert any("committed and claimable" in n and not ok for n, ok, _ in mod.RESULTS)


# ---- a crash must still leave (redacted) evidence -----------------------------------------------------------------
def test_run_writes_redacted_evidence_when_a_phase_raises(mod, monkeypatch, tmp_path):
    def boom():
        mod.SECRETS[:] = [DSN, "secret-pw"]
        raise RuntimeError(f"connection failed for {DSN}")

    monkeypatch.setattr(mod, "main", boom)
    monkeypatch.setattr(mod, "ROOT", tmp_path)
    assert mod.run() == 1
    files = list((tmp_path / "checklists" / "evidence").glob("p2_hosted_*.md"))
    assert len(files) == 1
    text = files[0].read_text()
    assert "script completed without an exception" in text and "RuntimeError" in text
    assert DSN not in text and "secret-pw" not in text


def test_run_exit_code_reflects_failed_checks(mod, monkeypatch, tmp_path):
    def main_with_failure():
        mod.check("something", False)
        return 0

    monkeypatch.setattr(mod, "main", main_with_failure)
    monkeypatch.setattr(mod, "ROOT", tmp_path)
    assert mod.run() == 1


# ---- live check probes exactly what the adapters will request -----------------------------------------------------
def test_live_probe_urls_match_adapters(mod):
    gh = (ROOT / "agents/src/internpilot/sources/greenhouse.py").read_text()
    lv = (ROOT / "agents/src/internpilot/sources/lever.py").read_text()
    assert 'BOARD = "https://boards-api.greenhouse.io/v1/boards/{token}/jobs"' in gh
    assert 'BASE = BOARD + "?content=true"' in gh
    assert mod.adapter_probe_url("greenhouse", "stripe") == (
        "https://boards-api.greenhouse.io/v1/boards/stripe/jobs?content=true"
    )
    assert '"us": "https://api.lever.co/v0/postings/{site}"' in lv
    assert 'f"{base}?mode=json&limit={PAGE}&skip={page * PAGE}"' in lv and "PAGE = 100" in lv
    assert mod.adapter_probe_url("lever", "palantir") == (
        "https://api.lever.co/v0/postings/palantir?mode=json&limit=100&skip=0"
    )


def test_live_phase_requires_explicit_approval_flag():
    src = (ROOT / "scripts" / "p2_hosted_validate.py").read_text()
    assert "--i-approve-live-read-only-fetch" in src
    assert "if not a.i_approve_live_read_only_fetch:" in src
    # real fetching is enabled only in the child worker env for the approved run, never written to agents/.env
    assert '"ENABLE_REAL_JOB_FETCH": "true"' in src and 'agents/.env").write' not in src


# ---- live scope is exactly the owner's authorisation --------------------------------------------------------------
def test_live_scope_is_exactly_the_four_authorised_boards(mod):
    assert sorted((p, t) for p, t, _ in mod.LIVE_BOARDS) == [
        ("greenhouse", "anthropic"),
        ("greenhouse", "databricks"),
        ("greenhouse", "stripe"),
        ("lever", "palantir"),
    ]
    src = (ROOT / "scripts" / "p2_hosted_validate.py").read_text()
    assert "enabled sources are only the four authorised boards" in src
    assert "live scan NOT started" in src


# ---- live sources are always disabled afterwards (normal, refused, failing and exception paths) ------------------
class _GuardConn:
    """Answers the enabled-sources guard query; nothing else is expected before the worker step."""

    def __init__(self, enabled_rows):
        self.enabled_rows = enabled_rows

    def execute(self, sql, args=None):
        rows = self.enabled_rows

        class C:
            def fetchall(self_inner):
                return rows

            def fetchone(self_inner):
                return None

        return C()


def _live_harness(mod, monkeypatch, enabled_rows, drain):
    monkeypatch.setenv("WORKER_MODE", "live_readonly")                  # the operator's explicit opt-in for this run
    monkeypatch.setenv("ENABLE_REAL_JOB_FETCH", "true")
    calls = {"disable": [], "drain": 0}
    monkeypatch.setattr(mod, "one", lambda conn, sql, *a: OWNER if "app_owner" in sql else 0)
    monkeypatch.setattr(mod, "upsert_source", lambda conn, owner, p, t, c, note: f"{p}:{t}")

    def fake_drain(*a, **k):
        calls["drain"] += 1
        return drain()

    monkeypatch.setattr(mod, "enqueue_and_drain", fake_drain)
    monkeypatch.setattr(
        mod,
        "disable_live_sources",
        lambda dsn, owner, reason: calls["disable"].append(reason) or (4, 0),
    )
    return _GuardConn(enabled_rows), calls


AUTHORISED_ROWS = [
    ("greenhouse", "anthropic"),
    ("greenhouse", "databricks"),
    ("greenhouse", "stripe"),
    ("lever", "palantir"),
    ("fixture", "synthetic-board"),
]


def test_live_sources_disabled_when_worker_step_raises(mod, monkeypatch):
    def boom():
        raise RuntimeError("worker timed out")

    conn, calls = _live_harness(mod, monkeypatch, AUTHORISED_ROWS, boom)
    with pytest.raises(RuntimeError, match="worker timed out"):
        mod.phase_live(conn, DSN, "t")
    assert calls["drain"] == 1 and len(calls["disable"]) == 1
    assert "aborted before the worker ran" in calls["disable"][0]
    assert any(
        n.startswith("live sources disabled after the run") and ok for n, ok, _ in mod.RESULTS
    )


def test_live_scan_refused_and_sources_disabled_when_extra_source_enabled(mod, monkeypatch):
    rows = [*AUTHORISED_ROWS, ("greenhouse", "someothercorp")]
    conn, calls = _live_harness(mod, monkeypatch, rows, lambda: ("w", None))
    mod.phase_live(conn, DSN, "t")
    assert calls["drain"] == 0, "worker must not run when an unauthorised source is enabled"
    assert len(calls["disable"]) == 1
    assert any("only the four authorised boards" in n and not ok for n, ok, _ in mod.RESULTS)


def test_failed_disable_is_reported_not_swallowed(mod, monkeypatch):
    conn, _calls = _live_harness(
        mod, monkeypatch, [*AUTHORISED_ROWS, ("lever", "x")], lambda: ("w", None)
    )

    def broken(dsn, owner, reason):
        raise ConnectionError("pooler unreachable")

    monkeypatch.setattr(mod, "disable_live_sources", broken)
    mod.phase_live(conn, DSN, "t")
    assert any(
        n.startswith("live sources disabled after the run") and not ok for n, ok, _ in mod.RESULTS
    )
    assert any("ACTION REQUIRED" in line for line in mod.LINES)


def test_no_option_keeps_live_sources_enabled():
    src = (ROOT / "scripts" / "p2_hosted_validate.py").read_text()
    assert "--keep-live-sources-enabled" not in src and "keep_enabled" not in src


def test_ctrl_c_still_writes_evidence(mod, monkeypatch, tmp_path):
    def interrupted():
        raise KeyboardInterrupt

    monkeypatch.setattr(mod, "main", interrupted)
    monkeypatch.setattr(mod, "ROOT", tmp_path)
    assert mod.run() == 130
    text = next((tmp_path / "checklists" / "evidence").glob("p2_hosted_*.md")).read_text()
    assert "KeyboardInterrupt" in text


# ---- worker runner: streamed log, SIGTERM before SIGKILL ---------------------------------------------------------
def _py(code: str) -> list[str]:
    return [sys.executable, "-c", code]


def test_worker_runner_streams_output_and_reports_normal_exit(mod, tmp_path):
    log = tmp_path / "w.txt"
    code, outcome, tail = mod._run_worker(
        _py("print('progress 1', flush=True); print('done')"), {}, tmp_path, log, 30
    )
    assert (code, outcome) == (0, "exited") and "done" in tail and "progress 1" in log.read_text()


def test_worker_runner_sends_sigterm_first_on_timeout(mod, tmp_path):
    log = tmp_path / "w.txt"
    script = (
        "import signal, sys, time\n"
        "def h(*a):\n    print('recorded INTERRUPTED', flush=True); sys.exit(130)\n"
        "signal.signal(signal.SIGTERM, h)\nprint('started', flush=True)\ntime.sleep(30)\n"
    )
    code, outcome, _tail = mod._run_worker(_py(script), {}, tmp_path, log, 1, grace=10)
    assert outcome == "terminated" and code == 130
    assert "recorded INTERRUPTED" in log.read_text(), "progress before the timeout is preserved"


def test_worker_runner_kills_only_after_grace_period(mod, tmp_path):
    log = tmp_path / "w.txt"
    script = "import signal, time\nsignal.signal(signal.SIGTERM, signal.SIG_IGN)\nprint('stubborn', flush=True)\ntime.sleep(30)\n"
    code, outcome, _ = mod._run_worker(_py(script), {}, tmp_path, log, 1, grace=1)
    assert outcome == "killed" and code is not None and code < 0
    assert "stubborn" in log.read_text()


def test_worker_log_is_redacted(mod, tmp_path):
    log = tmp_path / "w.txt"
    mod.SECRETS[:] = ["secret-pw"]
    mod._run_worker(_py("print('dsn has secret-pw inside')"), {}, tmp_path, log, 30)
    assert "secret-pw" not in log.read_text() and "<redacted>" in log.read_text()


def test_validation_has_recovery_phases_and_no_implicit_retry():
    src = (ROOT / "scripts" / "p2_hosted_validate.py").read_text()
    assert '"investigate"' in src and '"recover"' in src and "--i-approve-recovery" in src
    assert "subprocess.run([py" not in src, (
        "the worker is no longer run with an immediate SIGKILL on timeout"
    )


# ---- concern 3: credentials are redacted at the source, even if the worker is killed -----------------------------
FAKE_DSN = "postgresql://postgres.abcdefghijklmnopqrst:S3cr3t%40pw-xyz@aws-0-ap-southeast-2.pooler.supabase.com:5432/postgres"
FAKE_KEY = "sb_secret_FAKEFAKEFAKEFAKE1234"


def test_secret_values_cover_dsn_forms():
    w = pytest.importorskip("internpilot.worker")
    vals = w.secret_values({"SUPABASE_DATABASE_URL": FAKE_DSN, "SUPABASE_SECRET_KEY": FAKE_KEY})
    assert FAKE_DSN in vals and FAKE_KEY in vals
    assert "S3cr3t%40pw-xyz" in vals and "S3cr3t@pw-xyz" in vals
    kw = w.secret_values({"SUPABASE_DATABASE_URL": "host=h user=u password=kwpass99 dbname=d"})
    assert "kwpass99" in kw


@pytest.mark.parametrize("ending", ["killed", "crashed"])
def test_worker_log_never_holds_credentials_even_without_finalization(tmp_path, ending):
    pytest.importorskip("internpilot.worker")
    log = tmp_path / "raw.txt"
    script = (
        "import logging, os, sys, time\n"
        "from internpilot.worker import install_redaction\n"
        "install_redaction()\n"
        "logging.basicConfig(stream=sys.stdout, level=logging.INFO)\n"
        "dsn = os.environ['SUPABASE_DATABASE_URL']\n"
        "print('dsn', dsn, 'pw', 'S3cr3t@pw-xyz', 'key', os.environ['SUPABASE_SECRET_KEY'], flush=True)\n"
        "logging.getLogger('t').error('connect failed for %s', dsn)\n"
        "sys.stdout.flush()\n"
        f"ending = {ending!r}\n"
        "if ending == 'crashed':\n    raise RuntimeError('boom ' + dsn)\n"
        "print('READY', flush=True)\ntime.sleep(60)\n"
    )
    env = {
        **__import__("os").environ,
        "SUPABASE_DATABASE_URL": FAKE_DSN,
        "SUPABASE_SECRET_KEY": FAKE_KEY,
    }
    with log.open("wb") as fh:
        proc = subprocess.Popen(
            [sys.executable, "-c", script], stdout=fh, stderr=subprocess.STDOUT, env=env
        )
        if ending == "killed":
            deadline = __import__("time").monotonic() + 20
            while "READY" not in log.read_text(errors="replace"):
                assert __import__("time").monotonic() < deadline, log.read_text()
                __import__("time").sleep(0.05)
            proc.kill()  # SIGKILL: no finalization step can run
        proc.wait(timeout=30)
    raw = log.read_text(errors="replace")  # read WITHOUT the validator's _finalize_log
    for secret in (FAKE_DSN, "S3cr3t%40pw-xyz", "S3cr3t@pw-xyz", FAKE_KEY):
        assert secret not in raw, (secret, raw)
    assert "<redacted>" in raw
    if ending == "crashed":
        assert "RuntimeError" in raw, "the traceback itself is kept, only the secret is removed"


def test_evidence_masks_the_local_home_directory(mod, monkeypatch):
    monkeypatch.setattr(mod, "_HOME", "/Users/alice")
    mod.say("worker log: /Users/alice/code/internpilot-ai/agents/.venv/bin/python")
    assert mod.LINES[-1] == "worker log: /Users/<user>/code/internpilot-ai/agents/.venv/bin/python"
    assert "alice" not in mod._redact("timed out: /Users/alice/x")


# ---- migration 004 phase (P3 pre-work) -----------------------------------------------------------------------------
def test_additive_check_accepts_proposal_004_and_rejects_destructive_ddl(mod):
    assert mod.additive_violations_004(mod.PROPOSAL_004.read_text()) == []
    assert mod.additive_violations_004("drop table public.jobs;") == ["drop table public.jobs"]
    assert mod.additive_violations_004("truncate public.audit_events;")
    assert mod.additive_violations_004("delete from public.jobs where true;")
    # DELETE inside a function body is fine; a bare DELETE is not
    assert mod.additive_violations_004("create function f() returns void language sql as $$ delete from public.x; $$;") == []
    assert mod.additive_violations_004("alter table public.candidate_documents drop constraint if exists candidate_documents_kind_check;") == []
    assert mod.additive_violations_004("alter table public.jobs drop constraint if exists jobs_x;") != []


def test_migrate_004_dry_run_never_pushes_and_refuses_without_staged_file(mod, monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(mod, "run_cli", lambda args, cwd: (calls.append(args), (0, DRY_RUN_NONE))[1])
    monkeypatch.setattr(mod, "MIGRATIONS_DIR", tmp_path)
    for n in ("20261025000000_001_initial.sql", "20261025000100_002_p0_review.sql", mod.PENDING_003):
        (tmp_path / n).write_text("-- x")
    class Conn:
        def execute(self, sql, args=None):
            class R:
                def fetchall(_):
                    if "schema_migrations" in sql: return [(mod.MIG["001"],), (mod.MIG["002"],), (mod.MIG["003"],)]
                    if "pg_stat_activity" in sql: return []
                    return []
                def fetchone(_):
                    if "app_owner" in sql: return (OWNER,)
                    if "from public.jobs where" in sql: return (2619,)
                    return (0,)
            return R()
        def rollback(self): pass
    mod.phase_migrate_004(Conn(), DSN, apply=True, web_env={})
    assert calls == []  # no CLI call at all: the migration file is not staged, so even --apply does nothing
    failed = [n for n, ok, _ in mod.RESULTS if not ok]
    assert failed == ["migration file in place (required for push)"]


def test_no_sql_literal_mixes_percent_with_parameters(mod):
    """Hosted post-validation of 004 crashed on `like '%...%'` passed through psycopg's parameter path.
    Every `one(conn, sql, *args)` call that passes args must not contain a bare '%' that is not a placeholder."""
    import ast
    src = (mod.ROOT / "scripts" / "p2_hosted_validate.py").read_text()
    tree = ast.parse(src)
    offenders = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "one" and len(node.args) >= 2:
            sql_node = node.args[1]
            if isinstance(sql_node, ast.Constant) and isinstance(sql_node.value, str) and len(node.args) > 2:
                stripped = sql_node.value.replace("%s", "").replace("%%", "")
                if "%" in stripped:
                    offenders.append(sql_node.value[:80])
    assert offenders == []


def test_one_sends_sql_verbatim_when_no_args(mod):
    calls = []
    class C:
        def execute(self, sql, *a):
            calls.append(a)
            class R:
                def fetchone(_): return (1,)
            return R()
    assert mod.one(C(), "select 1 where 'a' like '%a%'") == 1
    assert calls == [()]
    assert mod.one(C(), "select %s", 5) == 1
    assert calls[-1] == ((5,),)


def test_last_recorded_baseline_parses_the_pre_push_snapshot(mod, monkeypatch, tmp_path):
    monkeypatch.setattr(mod, "ROOT", tmp_path)
    (tmp_path / "checklists/evidence").mkdir(parents=True)
    f = tmp_path / "checklists/evidence" / f"p2_hosted_{mod.datetime.now():%Y%m%d}.md"
    f.write_text("  baseline row counts (owner-scoped): jobs=1, job_sources=2, evidence_facts=0, candidate_profiles=0, candidate_documents=0, "
                 "work_items=8, agent_runs=9, audit_events=38, applications=0, application_packages=0, approvals=0, job_evaluations=0, resume_versions=0\n"
                 "  baseline row counts (owner-scoped): jobs=2619, job_sources=6, evidence_facts=0, candidate_profiles=0, candidate_documents=0, "
                 "work_items=8, agent_runs=9, audit_events=38, applications=0, application_packages=0, approvals=0, job_evaluations=0, resume_versions=0\n")
    pre = mod.last_recorded_baseline()
    assert pre["jobs"] == 2619 and pre["job_sources"] == 6 and len(pre) == 13
    f.write_text("nothing here\n")
    assert mod.last_recorded_baseline() is None


# ---- migrations directory rule (regression after 004 and 005 were applied) -----------------------------------------
def test_migrations_dir_must_be_an_approved_prefix_of_001_to_005(mod):
    seq = mod.APPROVED_MIGRATION_FILES
    assert seq[-3:] == [mod.PENDING_004, mod.PENDING_005, mod.PENDING_006]
    for n in range(1, len(seq) + 1):  # every historical state of the directory is accepted ...
        assert mod.migrations_dir_is_approved_prefix(seq[:n])
    assert mod.migrations_dir_is_approved_prefix(seq, mod.PENDING_003)
    # ... but nothing unknown, out of order, or skipped
    assert not mod.migrations_dir_is_approved_prefix(seq + ["20261030000000_007_anything.sql"])
    assert not mod.migrations_dir_is_approved_prefix(seq[:3] + [mod.PENDING_005])          # 005 without 004
    assert not mod.migrations_dir_is_approved_prefix([seq[0], seq[2]])                       # gap
    assert not mod.migrations_dir_is_approved_prefix(seq[:2] + ["20261025000200_003_p2_scout_edited.sql"])
    assert not mod.migrations_dir_is_approved_prefix(seq[:2], mod.PENDING_003)               # phase needs its own file present
    # the live directory of this checkout satisfies the rule
    local = sorted(p.name for p in mod.MIGRATIONS_DIR.glob("*.sql"))
    assert mod.migrations_dir_is_approved_prefix(local), local


def test_already_applied_skips_push_with_full_history(mod, monkeypatch):
    """Hosted at 001-005 (today's state): the P2 migrate phase must neither push nor fail on the fuller directory."""
    conn = FakeConn({"20261025000000", "20261025000100", "20261025000200", "20261027000000", "20261028000000"})
    calls: list[list[str]] = []
    monkeypatch.setattr(mod, "run_cli", lambda args, cwd: calls.append(list(args)) or (0, ""))
    mod.phase_migrate(conn, DSN, apply=True, web_env={"OWNER_USER_ID": OWNER})
    assert calls == [] and failed(mod) == []


def test_evidence_class_maps_t2_candidate_to_t2(mod):
    """Migration 006 follow-up: 'T2-candidate' provenance is an owner statement → class T2, never T3."""
    ec = mod._evidence_class
    assert ec("T2-candidate:Conversation and user confirmations") == "T2"
    assert ec("T2:Conversation") == "T2"
    assert ec("T1:CV") == "T1" and ec("T3:university Resume V3") == "T3" and ec("T4:Research snapshot") == "T4"
    assert ec("uat note") == "T3" and ec("T9:unknown") == "T3"


@pytest.mark.parametrize(("worker_mode", "fetch"), [("dry_run", "false"), ("live_readonly", "false"), ("dry_run", "true")])
def test_live_phases_refuse_without_both_switches(mod, monkeypatch, worker_mode, fetch):
    """P4.2: the same live-read rule as the scan and the daily run. Nothing is read or written when it is not met."""
    monkeypatch.setenv("WORKER_MODE", worker_mode)
    monkeypatch.setenv("ENABLE_REAL_JOB_FETCH", fetch)
    mod.RESULTS.clear()
    touched = []
    monkeypatch.setattr(mod, "one", lambda *a, **k: touched.append("db") or 0)
    monkeypatch.setattr(mod, "LIVE_BOARDS", [("greenhouse", "examplecorp", {})])
    mod.phase_live(object(), DSN, "t")
    mod.phase_live_check()
    refused = [n for n, ok, _ in mod.RESULTS if n == "live reads explicitly allowed for this run" and not ok]
    assert len(refused) == 2 and touched == []
