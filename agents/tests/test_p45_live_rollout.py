"""P4.5 (docs/v2/31, sections 6 to 8): the live tool's refusals before any connection, the owner's typed phrase, the
reference records and the helpers that need no database. Offline, on a fictional repository: every test fails if a
database connection is opened where none may be.

Fictional identifiers only: production ref `prodprodprodprodprod`, fake keys and passwords.
"""

from __future__ import annotations

import io
import json
import os
import signal
import subprocess
import sys
import time
from contextlib import redirect_stdout
from pathlib import Path

import psycopg
import pytest

from internpilot import live_target as lt
from internpilot import livecheck, release
from internpilot import targets as t
from internpilot.targets import TargetRefused

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts"))
import live_rollout as lr
import staging_validate as sv

PROD_REF, STAG_REF = "prodprodprodprodprod", "stagstagstagstagstag"
PROD_PW = "Prod-Secret-Pw-91"
PROD_HOST = "aws-0-ap-southeast-2.pooler.supabase.com"
PROD_DSN = f"postgresql://postgres.{PROD_REF}:{PROD_PW}@{PROD_HOST}:5432/postgres"
CA_REL = "private/internpilot2/live/prod-ca.crt"
FAKE_CA = "-----BEGIN CERTIFICATE-----\nMIIBfakeSupabaseRootCaForTestsOnly\n-----END CERTIFICATE-----\n"
PUB = "sb_publishable_LIVEFAKEFAKEFAKE00"
SECRET_STRINGS = (PROD_PW, PUB)
FP, OTHER_FP, SHA = "ab" * 32, "cd" * 32, "ef" * 32


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    """A fictional checkout with an approved live target whose server fingerprint is bound."""
    root = tmp_path / "checkout"
    root.mkdir()
    git = ["git", "-C", str(root), "-c", "user.name=T", "-c", "user.email=t@example.test", "-c", "commit.gpgsign=false"]
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    write(root / ".gitignore", "private/\n")
    subprocess.run([*git, "add", ".gitignore"], check=True)
    subprocess.run([*git, "commit", "-q", "-m", "init"], check=True)
    (root / "agents").mkdir()
    (root / "supabase" / "migrations").mkdir(parents=True)
    write(root / "agents/.env", f"SUPABASE_DATABASE_URL={PROD_DSN}\nSUPABASE_URL=https://{PROD_REF}.supabase.co\n")
    write(root / t.DENYLIST_FILE, json.dumps({"project_refs": [PROD_REF], "hosts": []}))
    write(root / CA_REL, FAKE_CA)
    env = write(root / lt.LIVE_ENV_FILE, f"LIVE_PROJECT_REF={PROD_REF}\nLIVE_DATABASE_URL={PROD_DSN}?sslmode=verify-full\n"
                                         f"LIVE_SSLROOTCERT={CA_REL}\nLIVE_SUPABASE_URL=https://{PROD_REF}.supabase.co\n"
                                         f"LIVE_PUBLISHABLE_KEY={PUB}\n")
    os.chmod(env, 0o600)
    root = root.resolve()
    target = lt.load_live(root / lt.LIVE_ENV_FILE, root)
    lt.write_live_approval(target, root, confirm_ref=PROD_REF)
    lt.bind_fingerprint(target, root, fingerprint=FP, source="live-connect_test.json")
    return root


@pytest.fixture()
def no_connection(monkeypatch):
    """Any attempt to open a database connection fails the test."""
    calls: list[str] = []

    def connect(*args, **kwargs):
        calls.append("connect")
        raise AssertionError("a database connection was opened where none may be")

    monkeypatch.setattr(lr.psycopg, "connect", connect)
    return calls


def run(argv: list[str], **kw) -> tuple[int, str]:
    kw.setdefault("interactive", True)                    # the owner's terminal; a test that means "no terminal" says so
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = lr.main(argv, **kw)
    out = buf.getvalue()
    for s in SECRET_STRINGS:
        assert s not in out, "no output may carry a secret"
    assert "postgresql://" not in out
    return rc, out


def live(repo: Path, *extra: str) -> list[str]:
    return ["--repo-root", str(repo), "--live-env", str(repo / lt.LIVE_ENV_FILE), "--expect-ref", PROD_REF, *extra]


# ---- the target ----------------------------------------------------------------------------------------------------
def test_no_target_two_targets_and_a_remote_rehearsal_are_refused(repo, no_connection, tmp_path):
    rc, out = run(["--phase", "connect"])
    assert rc == 2 and "no target" in out
    rc, out = run([*live(repo), "--local-dsn", "host=127.0.0.1 dbname=x", "--phase", "connect"])
    assert rc == 2 and "not both" in out
    rc, out = run(["--local-dsn", f"postgresql://postgres:x@db.{STAG_REF}.supabase.co:5432/postgres", "--phase", "connect",
                   "--evidence-dir", str(tmp_path / "ev")])
    assert rc == 2 and "not a database on this machine" in out
    rc, out = run(["--local-dsn", "host=127.0.0.1 dbname=x", "--phase", "connect", "--expect-ref", PROD_REF,
                   "--evidence-dir", str(tmp_path / "ev")])
    assert rc == 2 and "--expect-ref belongs to --live-env" in out
    rc, out = run(["--local-dsn", "host=127.0.0.1 dbname=x", "--phase", "connect"])
    assert rc == 2 and "its own --evidence-dir" in out
    rc, out = run([*live(repo), "--phase", "connect", "--evidence-dir", str(tmp_path / "ev")])
    assert rc == 2 and "--evidence-dir belongs to a local rehearsal" in out
    assert not no_connection and not (repo / lt.LIVE_EVIDENCE_DIR).exists()


def test_the_live_target_must_be_approved_named_and_on_the_denylist(repo, no_connection):
    rc, out = run(["--repo-root", str(repo), "--live-env", str(repo / lt.LIVE_ENV_FILE), "--phase", "connect"])
    assert rc == 2 and "--expect-ref" in out
    rc, out = run(["--repo-root", str(repo), "--live-env", str(repo / lt.LIVE_ENV_FILE), "--expect-ref", STAG_REF, "--phase", "connect"])
    assert rc == 2 and "different project" in out
    rc, out = run(["--repo-root", str(repo), "--live-env", str(repo / "agents/.env"), "--expect-ref", PROD_REF, "--phase", "connect"])
    assert rc == 2 and "production env file" in out
    (repo / lt.LIVE_APPROVAL_FILE).unlink()
    rc, out = run([*live(repo), "--phase", "connect"])
    assert rc == 2 and "not approved" in out
    lt.write_live_approval(lt.load_live(repo / lt.LIVE_ENV_FILE, repo), repo, confirm_ref=PROD_REF)
    write(repo / t.DENYLIST_FILE, json.dumps({"project_refs": [STAG_REF], "hosts": []}))
    rc, out = run([*live(repo), "--phase", "connect"])
    assert rc == 2 and "not on the production denylist" in out
    assert not no_connection


def test_every_phase_after_connect_needs_the_fingerprint_the_approval_binds(repo, no_connection):
    rc, out = run([*live(repo), "--phase", "inventory"])
    assert rc == 2 and "--expect-server-fingerprint" in out
    rc, out = run([*live(repo), "--phase", "inventory", "--expect-server-fingerprint", OTHER_FP])
    assert rc == 2 and "[FAIL] the expected fingerprint is the one the owner bound into the approval" in out
    assert "no connection was opened" in out
    record = json.loads(max((repo / lt.LIVE_EVIDENCE_DIR).glob("live-inventory_*.json")).read_text())
    assert record["refused"] == "pre-connection verification failed" and not any(s in json.dumps(record) for s in SECRET_STRINGS)
    target = lt.load_live(repo / lt.LIVE_ENV_FILE, repo)
    lt.write_live_approval(target, repo, confirm_ref=PROD_REF, replace=True)       # the same target: the binding stays
    approval = json.loads((repo / lt.LIVE_APPROVAL_FILE).read_text())
    approval.pop("server_fingerprint")
    write(repo / lt.LIVE_APPROVAL_FILE, json.dumps(approval))
    rc, out = run([*live(repo), "--phase", "inventory", "--expect-server-fingerprint", FP])
    assert rc == 2 and "not bound yet" in out
    assert not no_connection


def test_flags_that_do_not_belong_are_refused_before_anything_is_contacted(repo, no_connection):
    fp = ["--expect-server-fingerprint", FP]
    cases = [
        (["--phase", "migrate-009", *fp], "--reference"),
        (["--phase", "inventory", *fp, "--reference", "x.json"], "--reference does not belong"),
        (["--phase", "migrate-007", *fp, "--reference", "x.json", "--execute-009"], "--execute-009 does not belong"),
        (["--phase", "migrate-008", *fp, "--reference", "x.json", "--execute-revert-008"], "--execute-revert-008 does not belong"),
        (["--phase", "revert-007", *fp, "--reference", "x.json"], "--revert-version"),
        (["--phase", "migrate-007", *fp, "--reference", "x.json", "--revert-version", "20270101000000"], "--revert-version does not belong"),
        (["--phase", "migrate-009", *fp, "--reference", "x.json", "--execute-009"], "--rollback-sha256"),
        (["--phase", "migrate-009", *fp, "--reference", "x.json", "--execute-009", "--rollback-sha256", "short"], "--rollback-sha256"),
        (["--phase", "revert-009", *fp, "--reference", "x.json", "--revert-version", "20270101000000"], "--rollback-sha256"),
        (["--phase", "migrate-007", *fp, "--reference", "x.json", "--rollback-sha256", SHA], "--rollback-sha256 does not belong"),
        (["--phase", "migrate-007", *fp, "--reference", "x.json", "--rehearsal-phrase", "EXECUTE 007 ON LIVE"], "--rehearsal-phrase belongs"),
        (["--phase", "connect", "--rehearsal-phrase", "x"], "--rehearsal-phrase belongs"),
        (["--phase", "migrate-009", *fp, "--reference", "x.json"], "--app-checkout"),
        (["--phase", "migrate-009", *fp, "--reference", "x.json", "--execute-009", "--rollback-sha256", SHA, "--app-checkout", "/x"],
         "--backup-record"),
        (["--phase", "migrate-007", *fp, "--reference", "x.json", "--execute-007"], "--backup-record"),
        (["--phase", "revert-008", *fp, "--reference", "x.json", "--revert-version", "20270101000000", "--execute-revert-008"],
         "--backup-record"),
        (["--phase", "validate-007", *fp, "--reference", "x.json", "--backup-record", "b.json"], "--backup-record does not belong"),
        (["--phase", "inventory", *fp, "--backup-record", "b.json"], "--backup-record does not belong"),
        (["--phase", "migrate-009", *fp, "--reference", "x.json", "--execute-009", "--rollback-sha256", SHA], "--app-checkout"),
        (["--phase", "migrate-007", *fp, "--reference", "x.json", "--app-checkout", "/x"], "--app-checkout does not belong"),
        (["--phase", "preflight-009", *fp, "--reference", "x.json", "--app-checkout", "/x"], "--app-checkout does not belong"),
        (["--phase", "revert-009", *fp, "--reference", "x.json", "--revert-version", "20270101000000", "--rollback-sha256", SHA,
          "--app-checkout", "/x"], "--app-checkout does not belong"),
    ]
    for argv, word in cases:
        rc, out = run([*live(repo), *argv])
        assert rc == 2 and "REFUSED" in out and word in out, (argv, out)
    rc, out = run(["--live-env", str(repo / lt.LIVE_ENV_FILE), "--expect-ref", PROD_REF, "--phase", "connect"])
    assert rc == 2 and "--repo-root <your checkout> is required with --live-env" in out    # never the tools' own folder
    assert not no_connection


def test_nothing_on_the_live_project_runs_without_a_terminal_not_even_a_read(repo, no_connection, monkeypatch):
    monkeypatch.setattr(lr.lt, "resolve_live", lambda *a, **k: pytest.fail("the live configuration was read without a terminal"))
    for phase in lr.PHASES:
        rc, out = run([*live(repo), "--phase", phase, "--expect-server-fingerprint", FP, "--reference", "x.json"], interactive=False)
        assert rc == 2 and "REFUSED: run this in a terminal" in out and "nothing was read" in out, phase
    rc, out = run(["--live-env", "/no/such/file", "--expect-ref", PROD_REF, "--phase", "connect"], interactive=False)
    assert rc == 2 and "run this in a terminal" in out and "does not exist" not in out
    assert not no_connection and not (repo / lt.LIVE_EVIDENCE_DIR).exists()
    # a rehearsal on this machine is not the live project: it needs no terminal, and is refused for its own reasons
    rc, out = run(["--local-dsn", "host=127.0.0.1 dbname=x", "--phase", "connect"], interactive=False)
    assert rc == 2 and "its own --evidence-dir" in out


# ---- the owner's phrase ----------------------------------------------------------------------------------------------
def test_the_phrase_is_typed_at_the_tools_own_prompt_exactly(repo):
    phrase = lt.INSTRUCTIONS["009"]
    target = lt.resolve_live(repo / lt.LIVE_ENV_FILE, repo, expect_ref=PROD_REF)
    ns = lr.argparse.Namespace(rehearsal_phrase=None)
    piped = "run this in a terminal: the owner's instruction is typed at the prompt, never piped"
    assert lr.typed_instruction(target, phrase, ns, None, False) == (False, piped)
    asked: list[str] = []
    for typed, matched in (("", False), ("yes", False), ("execute 009 on live", False), ("EXECUTE 007 ON LIVE", False),
                           ("EXECUTE REVERT 009 ON LIVE", False), (" EXECUTE 009 ON LIVE \n", True)):
        assert lr.typed_instruction(target, phrase, ns, lambda p, v=typed: asked.append(p) or v, True)[0] is matched, typed
    assert all(p.startswith("Every check above passed.") and "WRITES to the live project prod…" in p and PROD_REF not in p
               for p in asked)
    ns.rehearsal_phrase = phrase
    assert "belongs to a local rehearsal" in lr.typed_instruction(target, phrase, ns, lambda _: phrase, True)[1]
    local = lr.resolve_local("host=127.0.0.1 dbname=x")
    assert lr.typed_instruction(local, phrase, ns, None, None) == (True, "not the phrase")
    ns.rehearsal_phrase = None
    assert lr.typed_instruction(local, phrase, ns, None, None)[0] is False


def test_an_execution_asks_for_the_phrase_only_after_its_own_checks(repo, monkeypatch):
    opened: list[dict] = []

    def connect(dsn, **kwargs):
        opened.append(kwargs)
        raise psycopg.OperationalError("connection blocked by the test")

    monkeypatch.setattr(lr.psycopg, "connect", connect)
    execute = [*live(repo), "--phase", "revert-008", "--expect-server-fingerprint", FP, "--reference", "x.json",
               "--revert-version", "20270101000000", "--backup-record", "b.json", "--execute-revert-008"]
    rc, out = run(execute, prompt=lambda _: pytest.fail("the phrase was asked before this run's own checks"))
    assert rc == 1 and len(opened) == 1 and opened[0]["application_name"] == "internpilot-live-rollout"
    record = json.loads(max((repo / lt.LIVE_EVIDENCE_DIR).glob("live-revert-008_*.json")).read_text())
    assert "instruction" not in record and len(record["preconnect"]) == 7 and all(c["ok"] for c in record["preconnect"])

    monkeypatch.setattr(lr.psycopg, "connect", lambda *a, **k: _FakeConnection())
    answers: list[bool] = []

    def checks_passed_then_ask(conn, target, ev, gate, a, fp, stamp, *, execute, confirm):
        assert execute is True
        answers.append(confirm())                         # where the phase asks: after its checks, before the push

    monkeypatch.setattr(lr, "phase_revert", checks_passed_then_ask)
    for typed in ("no", " EXECUTE REVERT 008 ON LIVE "):
        rc, out = run(execute, prompt=lambda _, v=typed: v)
    assert answers == [False, True]
    assert "REFUSED: without the owner's instruction nothing is written; nothing was pushed" in out or answers[-1]
    records = [json.loads(p.read_text()) for p in sorted((repo / lt.LIVE_EVIDENCE_DIR).glob("live-revert-008_*.json"),
                                                          key=lambda p: p.stat().st_mtime)]
    assert [r["instruction"]["matched"] for r in records[-2:]] == [False, True]
    assert not any(s in json.dumps(records) for s in SECRET_STRINGS)


def test_a_read_only_run_asks_for_no_phrase(repo, monkeypatch):
    def connect(dsn, **kwargs):
        raise psycopg.OperationalError("connection blocked by the test")

    monkeypatch.setattr(lr.psycopg, "connect", connect)
    rc, out = run([*live(repo), "--phase", "migrate-007", "--expect-server-fingerprint", FP, "--reference", "x.json"],
                  prompt=lambda _: pytest.fail("a dry run must not ask for the phrase"))
    assert rc == 1 and "the owner's instruction" not in out


# ---- the web app in use (docs/v2/31, section 8.1) ----------------------------------------------------------------------
APP_OK = ('export const jobs = async () => await supabase.from("jobs").select("id, title").limit(5);\n'
          'export const fact = async (c: string) => await supabase.from("evidence_facts").update({ claim: c }).eq("id", 1);\n')
APP_OUTSIDE = 'export const all = async () => await supabase.from("applications").select("*");\n'


def test_009_goes_ahead_only_with_the_app_in_use_inside_its_matrix_read_from_git(tmp_path):
    app = tmp_path / "app"
    git = ["git", "-C", str(app), "-c", "user.name=T", "-c", "user.email=t@example.test", "-c", "commit.gpgsign=false"]
    source = write(app / "apps/web/src/lib/db/jobs.ts", APP_OK)
    subprocess.run(["git", "init", "-q", str(app)], check=True)
    subprocess.run([*git, "add", "-A"], check=True)
    subprocess.run([*git, "commit", "-q", "-m", "app"], check=True)
    ev = sv.Evidence(tmp_path / "ev", "live-migrate-009")

    def decided(save_as: str | None) -> tuple[bool, str]:
        sv.RESULTS.clear()
        buf = io.StringIO()
        with redirect_stdout(buf):
            ok = lr.app_in_use(ev, str(app), save_as)
        return ok, buf.getvalue()

    ok, out = decided("live-app-check_x.json")
    assert ok and "[FAIL]" not in out and "app in use: every relation the app reads is readable" in out
    saved = json.loads((tmp_path / "ev" / "live-app-check_x.json").read_text())
    assert saved["failed"] == 0 and saved["matrix"] == "009" and saved["relations_read"] == ["evidence_facts", "jobs"]
    assert ev.data["app_in_use"]["commit"] == saved["commit"] and ev.data["app_in_use"]["writes"] == ["update evidence_facts (claim)"]

    source.write_text(APP_OK + "// edited after the check\n", encoding="utf-8")          # the app is no longer what git holds
    ok, out = decided(None)
    assert not ok and "[FAIL] app in use: it has no changed or untracked file under apps/web" in out
    source.write_text(APP_OK + APP_OUTSIDE, encoding="utf-8")
    subprocess.run([*git, "commit", "-q", "-am", "the app now reads applications"], check=True)
    ok, out = decided(None)
    assert not ok and "[FAIL] app in use: every relation the app reads is readable" in out and "may not read applications" in out
    assert json.loads((tmp_path / "ev" / "live-app-check_x.json").read_text()) == saved, "a repeat never rewrites the record"

    for nowhere in (str(tmp_path / "no-such-checkout"), None):
        sv.RESULTS.clear()
        with redirect_stdout(io.StringIO()):
            assert lr.app_in_use(ev, nowhere, None) is False


# ---- that day's backup (docs/v2/31, section 3) -------------------------------------------------------------------------
DATA = {"records": {"jobs": [1, "a" * 32]}, "rows": {"jobs": 1}, "auth_users": [[1]],
        "storage_objects": [["candidate-originals", 2, "d" * 32]]}


def backup_file(ev_dir: Path, name: str, **changes) -> str:
    rec = {"phase": "live-backup-restore", "passed": 12, "failed": 0, "server_fingerprint": FP,
           "dump": {"sha256": SHA, "bytes": 10, "finished_at": "2026-11-24T10:00:00+08:00"},
           "data": json.loads(json.dumps(DATA)), "files": {"checked": True, "failed": 0}}
    for k, v in changes.items():
        if v is None:
            rec.pop(k)
        else:
            rec[k] = v
    write(ev_dir / name, json.dumps(rec))
    return name


def _decider(ev: sv.Evidence, *, need_files: bool):
    import datetime as dt

    def decided(name: str | None) -> tuple[bool, str]:
        sv.RESULTS.clear()
        buf = io.StringIO()
        with redirect_stdout(buf):
            ok = lr.backup_of_today(None, ev, name, FP, need_files=need_files, today=dt.date(2026, 11, 24))
        return ok, buf.getvalue()
    return decided


def test_no_execution_without_a_passing_backup_record_of_today_from_this_server(tmp_path, monkeypatch):
    ev = sv.Evidence(tmp_path / "ev", "live-migrate-007")
    monkeypatch.setattr(lr.livecheck, "data_record", lambda conn: json.loads(json.dumps(DATA)))
    decided = _decider(ev, need_files=False)
    assert decided(backup_file(ev.dir, "ok.json"))[0] is True
    assert ev.data["backup"] == {"record": "ok.json", "dump_sha256": SHA, "taken_on": "2026-11-24", "files_checked": True}
    refused = {
        "failed.json": {"failed": 1}, "refused.json": {"refused": "x"}, "other.json": {"server_fingerprint": OTHER_FP},
        "dump.json": {"phase": "live-backup"}, "nodump.json": {"dump": None}, "nodata.json": {"data": None},
        "halfdata.json": {"data": {"storage_objects": []}},
    }
    for name, change in refused.items():
        ok, out = decided(backup_file(ev.dir, name, **change))
        assert not ok and "[FAIL] the record of a backup of this server is on file" in out, name
    for name in (None, "missing.json", "../ok.json", str(ev.dir / "ok.json")):
        assert decided(name)[0] is False
    yesterday = backup_file(ev.dir, "old.json", dump={"sha256": SHA, "finished_at": "2026-11-23T23:59:00+08:00"})
    ok, out = decided(yesterday)
    assert not ok and "[FAIL] that backup was taken today" in out
    ok, out = decided(backup_file(ev.dir, "nodate.json", dump={"sha256": SHA, "finished_at": "soon"}))
    assert not ok and "[FAIL] that backup was taken today" in out


def test_the_backup_must_hold_exactly_the_data_there_is_now(tmp_path, monkeypatch):
    ev = sv.Evidence(tmp_path / "ev", "live-migrate-008")
    now = json.loads(json.dumps(DATA))
    monkeypatch.setattr(lr.livecheck, "data_record", lambda conn: now)
    decided = _decider(ev, need_files=False)
    backup_file(ev.dir, "ok.json")
    assert decided("ok.json")[0] is True
    for part, value, word in (("rows", {"jobs": 2}, "row count of jobs: 1 -> 2"), ("records", {"jobs": [1, "b" * 32]}, "records of jobs"),
                              ("auth_users", [[2]], "Auth users changed"),
                              ("storage_objects", [["candidate-originals", 3, "e" * 32]], "stored-object records changed")):
        now.clear()
        now.update(json.loads(json.dumps(DATA)) | {part: value})               # a row written, a user signed up, a file stored
        ok, out = decided("ok.json")
        assert not ok and "[FAIL] that backup holds exactly the data there is now" in out and word in out, part
    now.clear()
    now.update(json.loads(json.dumps(DATA)) | {"storage_objects": {"error": "permission denied"}, "rows": {"jobs": None}})
    backup_file(ev.dir, "unreadable.json", data=json.loads(json.dumps(DATA)) | {"storage_objects": {"error": "permission denied"},
                                                                                 "rows": {"jobs": None}})
    ok, out = decided("unreadable.json")                                     # unreadable on both sides is never "equal"
    assert not ok and "could not be read" in out


def test_008_also_needs_a_checked_copy_of_the_stored_files(tmp_path, monkeypatch):
    ev = sv.Evidence(tmp_path / "ev", "live-migrate-008")
    monkeypatch.setattr(lr.livecheck, "data_record", lambda conn: json.loads(json.dumps(DATA)))
    decided = _decider(ev, need_files=True)
    ok, out = decided(backup_file(ev.dir, "ok.json"))
    assert ok and "(so the owner's copy of the stored files is current too)" in out
    ok, out = decided(backup_file(ev.dir, "nofiles.json", files={"checked": False, "reason": "--no-files"}))
    assert not ok and "[FAIL] its restore test checked the owner's copy of the stored files" in out and "--no-files" in out
    ok, out = decided(backup_file(ev.dir, "badfiles.json", files={"checked": True, "failed": 1}))
    assert not ok and "[FAIL] its restore test checked the owner's copy" in out


# ---- a record whatever happens (the interim review, point 1) -------------------------------------------------------
class _FakeConnection:
    """Stands for an open connection: the phases that would use it are replaced in these tests."""

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _execute_007(tmp_path: Path) -> list[str]:
    return ["--local-dsn", "host=127.0.0.1 dbname=x", "--evidence-dir", str(tmp_path / "ev"), "--expect-server-fingerprint", FP,
            "--phase", "migrate-007", "--reference", "x.json", "--backup-record", "b.json", "--execute-007",
            "--rehearsal-phrase", lt.INSTRUCTIONS["007"]]


def _records(tmp_path: Path) -> list[dict]:
    return [json.loads(p.read_text()) for p in sorted((tmp_path / "ev").glob("live-migrate-007_*.json"), key=lambda p: p.stat().st_mtime)]


def test_a_run_cut_off_after_its_push_started_still_writes_its_record_and_says_stop(tmp_path, monkeypatch):
    monkeypatch.setattr(lr.psycopg, "connect", lambda *a, **k: _FakeConnection())

    def cut_off_after_the_push_started(conn, target, ev, gate, a, fp, stamp, **kw):
        ev.data.update(push_started="now", outcome="unknown", intent_record=f"live-intent-migrate-{gate}_{stamp}.json")
        raise KeyboardInterrupt

    monkeypatch.setattr(lr, "phase_migrate", cut_off_after_the_push_started)
    rc, out = run(_execute_007(tmp_path))
    assert rc == 3 and "STOP: the push may or may not have been committed. Do not run it again." in out
    assert "intent record: live-intent-migrate-007_" in out
    record = _records(tmp_path)[-1]
    assert record["outcome"] == "unknown" and record["interrupted"] == "KeyboardInterrupt"
    assert [r["ok"] for r in record["results"] if r["check"] == "the run reached its end"] == [False]

    def an_error_before_any_push(conn, target, ev, gate, a, fp, stamp, **kw):
        raise RuntimeError("a check could not run")

    monkeypatch.setattr(lr, "phase_migrate", an_error_before_any_push)
    rc, out = run(_execute_007(tmp_path))
    assert rc == 1 and "STOP" not in out and _records(tmp_path)[-1]["interrupted"] == "RuntimeError"

    def refused_after_the_push_started(conn, target, ev, gate, a, fp, stamp, **kw):
        ev.data.update(push_started="now", outcome="unknown")
        raise TargetRefused("the connected server changed")

    monkeypatch.setattr(lr, "phase_migrate", refused_after_the_push_started)
    rc, out = run(_execute_007(tmp_path))
    assert rc == 3 and "STOP" in out and _records(tmp_path)[-1]["refused"] == "the connected server changed"


def test_a_closed_terminal_ends_the_run_like_ctrl_c_and_the_signal_handlers_are_put_back(tmp_path, monkeypatch):
    monkeypatch.setattr(lr.psycopg, "connect", lambda *a, **k: _FakeConnection())

    def terminal_closed(conn, target, ev, gate, a, fp, stamp, **kw):
        ev.data.update(push_started="now", outcome="unknown")
        os.kill(os.getpid(), signal.SIGHUP)
        time.sleep(2)
        pytest.fail("the signal did not end the run")

    monkeypatch.setattr(lr, "phase_migrate", terminal_closed)
    def harmless(signum, frame):                          # stands in for the default action, which would end the test run
        return None

    previous = signal.signal(signal.SIGHUP, harmless)
    try:
        rc, out = run(_execute_007(tmp_path))
        assert rc == 3 and "STOP" in out and _records(tmp_path)[-1]["interrupted"] == "Interrupted"
        assert signal.getsignal(signal.SIGHUP) is harmless                     # what was there before the run is back
    finally:
        signal.signal(signal.SIGHUP, previous)


def test_a_push_of_unknown_outcome_is_an_execution_to_validate_and_one_not_committed_is_not(tmp_path):
    ev = sv.Evidence(tmp_path / "ev", "live-validate-007")
    st = state([["20261121090000", "009_least_privilege", "x"]])
    (ev.dir / "s.json").write_text(json.dumps(st))
    base = {"phase": "live-migrate-007", "server_fingerprint": FP, "before_state": {"file": "s.json", "digests": livecheck.state_digests(st)}}
    for name, extra, counts in (("done.json", {"executed": True, "outcome": "committed"}, True),
                                ("unknown.json", {"push_started": "t", "outcome": "unknown"}, True),
                                ("intent.json", {"intent": True, "push_started": "t", "outcome": "unknown"}, True),
                                ("not.json", {"push_started": "t", "outcome": "not committed"}, False),
                                ("dry.json", {}, False)):
        (ev.dir / name).write_text(json.dumps(base | extra))
        rec, before, after, why = lr.executed_record(ev, "007", name, FP)
        assert (rec is not None) == counts, (name, why)
        if counts:
            assert before == st and after is None
        else:
            assert "not the execution of 007" in why
    assert lr.revert_name("009") == "009_rollback_live" and lr.revert_name("008") == "008_rollback"


# ---- a push never waits long, and nothing it started keeps running (the interim review, point 2) ---------------------
def _fake_cli(tmp_path: Path) -> tuple[Path, Path]:
    """A stand-in for npx: it starts a child that would keep running, as the CLI binary would, and waits for it."""
    pid_file = tmp_path / "child.pid"
    script = tmp_path / "fake-cli.sh"
    script.write_text(f"#!/bin/sh\nsleep 300 &\necho $! > '{pid_file}'\necho started\nwait\n", encoding="utf-8")
    script.chmod(0o755)
    return script, pid_file


def _gone(pid: int, seconds: float = 5) -> bool:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        time.sleep(0.1)
    return False


def _child(pid_file: Path) -> int:
    end = time.monotonic() + 5
    while time.monotonic() < end and not (pid_file.exists() and pid_file.read_text().strip()):
        time.sleep(0.05)
    return int(pid_file.read_text())


def test_a_timeout_stops_the_cli_and_every_process_it_started(tmp_path, monkeypatch):
    script, pid_file = _fake_cli(tmp_path)
    monkeypatch.setattr(lr.sv, "cli_base", lambda: [str(script)])
    code, out = lr.run_cli(["db", "push"], timeout=1)
    assert code == 124 and "started" in out and "it and every process it started were stopped" in out
    assert "no step to end its server session was given" in out, "without on_stop it must not claim the server was handled"
    assert _gone(_child(pid_file)), "the CLI's child kept running after the timeout"


def test_ctrl_c_while_the_cli_works_stops_it_too(tmp_path, monkeypatch):
    script, pid_file = _fake_cli(tmp_path)
    monkeypatch.setattr(lr.sv, "cli_base", lambda: [str(script)])

    def ctrl_c() -> None:
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        lr.run_cli(["db", "push"], watch=ctrl_c)
    assert _gone(_child(pid_file)), "the CLI's child kept running after Ctrl-C"


class _Rows:
    def __init__(self, rows):
        self.rows = rows

    def fetchall(self):
        return self.rows

    def fetchone(self):
        return self.rows[0]


class _Watched:
    """A connection that reports sessions waiting for a lock and busy sessions of the role, and records which ones were
    cancelled or ended."""

    def __init__(self, waiting, busy=()):
        self.waiting, self.busy, self.cancelled, self.terminated = waiting, list(busy), [], []

    def execute(self, sql, params=None):
        if "pg_stat_clear_snapshot" in sql:
            return _Rows([(None,)])
        if "pg_cancel_backend" in sql:
            self.cancelled.append(params[0])
            return _Rows([(True,)])
        if "pg_terminate_backend" in sql:
            self.terminated.append(params[0])
            self.busy = [b for b in self.busy if b[0] != params[0]]
            return _Rows([(True,)])
        if "pg_locks" in sql:
            return _Rows(self.waiting)
        return _Rows(self.busy)                           # the busy sessions of the connecting role


PUSHED = "-- 1. Remove every privilege\nrevoke all on table public.jobs,\n    public.app_owner from anon;\n"


def test_the_watchdog_cancels_only_a_statement_of_the_pushed_file_that_waited_too_long(tmp_path):
    pushed = tmp_path / "20261121090000_009_least_privilege.sql"
    pushed.write_text(PUSHED, encoding="utf-8")
    ev = sv.Evidence(tmp_path / "ev", "live-migrate-009")
    conn = _Watched([(11, 99.0, "select pg_sleep(1000) -- someone else's statement, waiting as long as it likes"),
                     (12, 5.0, "revoke all on table public.jobs,   public.app_owner from anon;"),
                     (13, 31.0, "revoke all on table public.jobs,\n public.app_owner from anon;"),
                     (14, 99.0, "revoke"), (15, None, "-- 1. Remove every privilege revoke all on table public.jobs,")])
    sessions = lr.PushSessions(conn, pushed, ev, 30)
    buf = io.StringIO()
    with redirect_stdout(buf):
        sessions.watch()
        sessions.watch()
    assert conn.cancelled == [13], "only the statement of the pushed file that waited longer than the limit is cancelled, once"
    assert ev.data["lock_wait_cancelled"] == {"after_seconds": 31.0, "limit_seconds": 30, "cancelled": True}
    assert "waited 31 s for a lock (limit 30 s)" in buf.getvalue()


def test_ending_the_push_ends_its_own_server_sessions_and_nothing_else(tmp_path):
    pushed = tmp_path / "20261121090000_009_least_privilege.sql"
    pushed.write_text(PUSHED, encoding="utf-8")
    ev = sv.Evidence(tmp_path / "ev", "live-migrate-009")
    conn = _Watched([], busy=[(13, "active", "revoke all on table public.jobs, public.app_owner from anon;"),
                              (30, "idle in transaction", "insert into supabase_migrations.schema_migrations values (1)")])
    sessions = lr.PushSessions(conn, pushed, ev, 30)
    with redirect_stdout(io.StringIO()):
        sessions.watch()                                  # seen while it runs a statement of the file
    conn.busy = [(13, "active", "revoke all on table public.jobs, public.app_owner from anon;"),
                 (21, "active", "select count(*) from public.jobs -- the owner, in the dashboard"),
                 (40, "idle in transaction", "insert into supabase_migrations.schema_migrations values (1)")]
    sessions.seen.add(40)                                 # the push's session after it moved on to the history row
    buf = io.StringIO()
    with redirect_stdout(buf):
        ended = sessions.end()
    assert ended == [13, 40] and conn.terminated == [13, 40], "only the push's sessions are ended, never someone else's"
    assert ev.data["push_sessions_ended"] == [13, 40] and "nothing it was sent can commit later" in buf.getvalue()
    with redirect_stdout(io.StringIO()):
        assert sessions.end() == []                       # nothing of the push is left


class _Gone:
    """The tool's own connection after it has dropped."""

    def execute(self, sql, params=None):
        raise psycopg.OperationalError("the connection is gone")


class _Fresh(_Watched):
    closed = False

    def close(self):
        self.closed = True


def test_when_the_tools_own_connection_is_gone_a_new_one_ends_the_push_or_the_outcome_stays_unknown(tmp_path):
    pushed = tmp_path / "20261121090000_009_least_privilege.sql"
    pushed.write_text(PUSHED, encoding="utf-8")
    ev = sv.Evidence(tmp_path / "ev", "live-migrate-009")
    fresh = _Fresh([], busy=[(13, "active", "revoke all on table public.jobs, public.app_owner from anon;")])
    opened: list[str] = []

    def reconnect():
        opened.append("new connection")
        return fresh

    sessions = lr.PushSessions(_Gone(), pushed, ev, 30, reconnect=reconnect)
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert sessions.end() == [13]
    assert opened == ["new connection"] and fresh.terminated == [13] and fresh.closed
    assert ev.data["push_sessions_ended_over_a_new_connection"] is True and "a new one, proven to reach the same server" in buf.getvalue()

    def unreachable():
        raise psycopg.OperationalError("the server cannot be reached")

    ev2 = sv.Evidence(tmp_path / "ev2", "live-migrate-009")
    for broken in (lr.PushSessions(_Gone(), pushed, ev2, 30, reconnect=unreachable), lr.PushSessions(_Gone(), pushed, ev2, 30)):
        with redirect_stdout(io.StringIO()) as out:
            assert broken.end() == []
        assert "the outcome stays unknown" in out.getvalue() and ev2.data["push_sessions_end_failed"]

    def another_server():
        raise TargetRefused("the server's fingerprint is not the one the owner's approval binds")

    ev3 = sv.Evidence(tmp_path / "ev3", "live-migrate-009")
    with redirect_stdout(io.StringIO()):
        assert lr.PushSessions(_Gone(), pushed, ev3, 30, reconnect=another_server).end() == []   # never another server
    assert ev3.data["push_sessions_end_failed"] == "TargetRefused"


def test_a_revert_dry_run_does_not_read_pending_as_not_committed_while_a_session_of_the_role_is_busy(tmp_path):
    sv.RESULTS.clear()
    waiting_revert = (21, "active", 'revoke all on table public.jobs from public, "anon", "authenticated", "service_role";')
    ev = sv.Evidence(tmp_path / "ev", "live-revert-009")
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert lr.revert_reading_settled(_Watched([], busy=[waiting_revert]), ev, "009") is False
    name, ok, detail = sv.RESULTS[-1]
    assert not ok and "what the history says about revert-009 is final" in name and "pid 21 active" in detail
    assert ev.data["outcome"].startswith("not settled yet") and "Run this dry run again once it has ended" in buf.getvalue()
    quiet = sv.Evidence(tmp_path / "quiet", "live-revert-009")
    with redirect_stdout(io.StringIO()):
        assert lr.revert_reading_settled(_Watched([]), quiet, "009") is True
    assert sv.RESULTS[-1][1] is True and "outcome" not in quiet.data, "with nobody busy the history is final"


def test_a_stopped_cli_has_its_server_work_ended_first_and_its_processes_stopped_whatever_happens(tmp_path, monkeypatch):
    script, pid_file = _fake_cli(tmp_path)
    monkeypatch.setattr(lr.sv, "cli_base", lambda: [str(script)])
    order: list[str] = []

    def on_stop() -> None:
        order.append("server session ended" if not _gone(_child(pid_file), 0) else "too late")

    code, out = lr.run_cli(["db", "push"], timeout=1, on_stop=on_stop)
    assert code == 124 and order == ["server session ended"] and _gone(_child(pid_file))
    assert "the step that ends its server session ran first" in out and "no step to end" not in out

    (tmp_path / "again").mkdir()
    script, pid_file = _fake_cli(tmp_path / "again")
    monkeypatch.setattr(lr.sv, "cli_base", lambda: [str(script)])

    def failing_on_stop() -> None:
        raise RuntimeError("the database could not be reached")

    def ctrl_c() -> None:
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):                # the original interruption is what the caller sees
        lr.run_cli(["db", "push"], watch=ctrl_c, on_stop=failing_on_stop)
    assert _gone(_child(pid_file)), "a failing on_stop kept the CLI's processes running"


def test_which_runs_write():
    ns = lr.argparse.Namespace(**{f"execute_{g}": False for g in lr.GATES}, **{f"execute_revert_{g}": False for g in lr.GATES})
    assert [lr.instruction_for(p, ns) for p in lr.GATE_PHASES] == [None] * len(lr.GATE_PHASES)
    ns.execute_008, ns.execute_revert_007 = True, True
    assert lr.instruction_for("migrate-008", ns) == "EXECUTE 008 ON LIVE"
    assert lr.instruction_for("revert-007", ns) == "EXECUTE REVERT 007 ON LIVE"
    assert lr.instruction_for("validate-008", ns) is None and lr.instruction_for("preflight-008", ns) is None
    assert lr.PHASES == ("connect", "inventory", *lr.GATE_PHASES) and len(lr.GATE_PHASES) == 12


# ---- the CLI ---------------------------------------------------------------------------------------------------------
def test_the_cli_gets_no_password_argument_keeps_verify_full_and_has_telemetry_off(repo, monkeypatch):
    target = lt.resolve_live(repo / lt.LIVE_ENV_FILE, repo, expect_ref=PROD_REF)
    checks = lr.cli_url_checks(target)
    assert len(checks) == 2 and all(ok for _, ok, _ in checks)
    seen: dict = {}

    class FakePopen:                                      # the CLI as the tool starts it: its own process group, no stdin
        def __init__(self, cmd, **kwargs):
            seen.update(cmd=cmd, env=kwargs["env"], new_session=kwargs.get("start_new_session"), stdin=kwargs.get("stdin"))
            self.pid, self.returncode = 0, 0

        def communicate(self, timeout=None):
            return "2.122.0\n", None

    monkeypatch.setattr(lr.subprocess, "Popen", FakePopen)
    monkeypatch.setenv("SUPABASE_ACCESS_TOKEN", "sbp_should_never_reach_the_cli")
    monkeypatch.setenv("PGHOST", "elsewhere.example")
    sv.SECRETS.clear()
    sv.SECRETS.extend(target.secrets())
    code, _ = lr.push(target.dsn, Path("/nonexistent"), dry_run=True)
    assert code == 0 and "--dry-run" in seen["cmd"] and "--yes" not in seen["cmd"]
    assert not any(PROD_PW in str(a) for a in seen["cmd"]) and seen["env"]["PGPASSWORD"] == PROD_PW
    assert seen["env"]["DO_NOT_TRACK"] == "1" and seen["new_session"] is True and seen["stdin"] == subprocess.DEVNULL
    assert not any(k.startswith(("SUPABASE_", "PGHOST", "INTERNPILOT_")) for k in seen["env"])
    url = seen["cmd"][seen["cmd"].index("--db-url") + 1]
    assert "sslmode=verify-full" in url and "sslrootcert=" in url and PROD_HOST in url
    seen.clear()
    with pytest.raises(ValueError, match="needs the step that ends its server session"):
        lr.push(target.dsn, Path("/nonexistent"), dry_run=False)      # a push that writes never runs without on_stop
    assert not seen, "the CLI was started although the push had no way to end its server session"
    lr.push(target.dsn, Path("/nonexistent"), dry_run=False, on_stop=lambda: None)
    assert "--yes" in seen["cmd"] and not {"reset", "repair", "--include-all", "--force"} & set(seen["cmd"])


def test_the_signup_read_goes_to_this_projects_host_only_and_follows_no_redirect(repo, monkeypatch):
    target = lt.resolve_live(repo / lt.LIVE_ENV_FILE, repo, expect_ref=PROD_REF, need_api=True)
    seen: dict = {}

    class Reply:
        status = 200

        def read(self):
            return json.dumps({"disable_signup": True, "external": {}}).encode()

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    class Opener:
        def open(self, req, timeout):
            seen.update(url=req.full_url, method=req.get_method(), headers=dict(req.header_items()), timeout=timeout)
            return Reply()

    def build_opener(*handlers):
        seen["handlers"] = handlers
        return Opener()

    monkeypatch.setattr(lr.urllib.request, "build_opener", build_opener)
    got = lr.auth_settings(target)
    assert got == {"status": 200, "disable_signup": True}
    assert seen["url"] == f"https://{PROD_REF}.supabase.co/auth/v1/settings" and seen["method"] == "GET"
    assert seen["headers"] == {"Apikey": PUB}                                  # the publishable key, and no bearer token
    handler = seen["handlers"][0]()
    assert handler.redirect_request(None, None, 302, "Found", {}, "https://elsewhere.example/") is None


# ---- reference records ---------------------------------------------------------------------------------------------
def state(history: list[list[str]]) -> dict:
    return {"history": history, "whole": {"relations": [["public", "r", 1]]}, "catalogue": {"tables": [["jobs", "r", True]]},
            "acl": [], "default_acl": [], "outside": {"schemas": []}, "buckets": [], "owners": [], "storage_triggers": [],
            "roles": {"current_user": "postgres"}}


def test_a_reference_is_a_passing_record_of_this_server_with_an_untouched_state_file(tmp_path):
    ev = tmp_path
    st = state([["20261025000000", "001_initial", "d1"]])
    write(ev / "live-state_inventory_1.json", json.dumps(st))
    good = {"phase": "live-inventory", "passed": 16, "failed": 0, "server_fingerprint": FP,
            "reference_state": {"file": "live-state_inventory_1.json", "digests": livecheck.state_digests(st)}}
    write(ev / "live-inventory_1.json", json.dumps(good))
    rec, got, why = lr.load_reference(ev, "live-inventory_1.json", FP, phases=("live-inventory",))
    assert rec is not None and got == st and why == ""
    for name, change, word in (
            ("a.json", {"failed": 1}, "did not pass"), ("b.json", {"refused": "x"}, "did not pass"),
            ("c.json", {"server_fingerprint": OTHER_FP}, "another server"), ("d.json", {"phase": "live-connect"}, "not a record of"),
            ("e.json", {"reference_state": None}, "no recorded state"),
            ("f.json", {"reference_state": {"file": "missing.json", "digests": {}}}, "missing or unreadable")):
        write(ev / name, json.dumps(good | change))
        assert word in lr.load_reference(ev, name, FP, phases=("live-inventory",))[2]
    assert "bare name" in lr.load_reference(ev, "../live-inventory_1.json", FP, phases=("live-inventory",))[2]
    assert "bare name" in lr.load_reference(ev, None, FP, phases=("live-inventory",))[2]
    assert "not a readable record" in lr.load_reference(ev, "nope.json", FP, phases=("live-inventory",))[2]
    write(ev / "live-state_inventory_1.json", json.dumps(state([["20261025000000", "001_initial", "CHANGED"]])))
    assert "no longer has the digests" in lr.load_reference(ev, "live-inventory_1.json", FP, phases=("live-inventory",))[2]


def test_two_runs_in_one_second_never_share_their_state_files(tmp_path):
    first = lr.unique_stamp(tmp_path)
    write(tmp_path / f"live-state_inventory_{first}.json", "{}")
    second = lr.unique_stamp(tmp_path)
    assert second != first and second.startswith(first[:15])


def test_state_differences_name_the_part_that_moved():
    a = state([["20261025000000", "001_initial", "d1"]])
    assert livecheck.state_differences(a, json.loads(json.dumps(a))) == []
    b = json.loads(json.dumps(a))
    b["catalogue"]["tables"].append(["live_drift", "r", False])
    b["owners"].append(["relation r", "live_drift", "supabase_admin"])
    diffs = livecheck.state_differences(a, b)
    assert any(d.startswith("catalogue:") and "live_drift" in d for d in diffs) and any(d.startswith("owners:") for d in diffs)
    assert livecheck.state_differences(a, b, ("history", "acl")) == []
    assert set(livecheck.state_digests(a)) == set(livecheck.STATE_PARTS)


# ---- what 009 leaves of the default privileges -----------------------------------------------------------------------
def test_default_privileges_after_009_are_computed_from_the_entries_as_read():
    older = [["postgres", "public", "r", "{postgres=arwdDxtm/postgres,anon=arwdDxtm/postgres,authenticated=arwdDxtm/postgres,service_role=arwdDxtm/postgres}"],
             ["postgres", "public", "S", "{anon=rwU/postgres,authenticated=rwU/postgres,service_role=rwU/postgres}"],
             ["postgres", "public", "f", "{=X/postgres,postgres=X/postgres,anon=X/postgres}"],
             ["postgres", "storage", "r", "{anon=r/postgres}"],
             ["supabase_admin", "public", "r", "{anon=arwdDxtm/supabase_admin}"],
             ["postgres", "", "r", "{anon=r/postgres}"]]
    after = livecheck.default_acl_after_009(older)
    assert ["postgres", "public", "r", "{postgres=arwdDxtm/postgres}"] in after
    assert not any(r[:3] == ["postgres", "public", "S"] for r in after)          # nobody is named any more: no entry
    assert ["postgres", "public", "f", "{=X/postgres,postgres=X/postgres}"] in after       # PUBLIC is not touched by 009
    assert [r for r in after if r[0] != "postgres" or r[1] != "public"] == sorted(older[3:])  # every other entry as it was
    changes = livecheck.default_acl_changes(older, after)
    assert len(changes["removed"]) == 3 and len(changes["added"]) == 2
    measured = json.loads(sv.MEASURED_2026.read_text())["default_acl"]            # the staging project, as measured
    assert livecheck.default_acl_after_009(measured) == [list(r) for r in sv.expected_default_acl(True)]
    assert livecheck.acl_items("{=X/postgres,anon=arw/postgres}") == [("", "X", "postgres"), ("anon", "arw", "postgres")]


def test_the_generated_rollback_is_deterministic_and_checks_the_recorded_picture():
    before = [["table", "public.jobs", "authenticated", "SELECT", False], ["table", "public.jobs", "authenticated", "TRUNCATE", False],
              ["default:r", "postgres", "anon", "SELECT", False]]
    after = [["table", "public.jobs", "authenticated", "SELECT", False]]
    probes = [["authenticated", "public.jobs", "SELECT", True], ["authenticated", "public.jobs", "TRUNCATE", True],
              ["anon", "public.jobs", "SELECT", False]]
    text = livecheck.rollback_009_sql(before, after, probes)
    assert text == livecheck.rollback_009_sql(list(reversed(before)), after, probes)
    assert "grant SELECT, TRUNCATE on table public.jobs to \"authenticated\";" in text
    assert "alter default privileges for role \"postgres\" in schema public grant SELECT on tables to \"anon\";" in text
    assert "if not has_table_privilege('authenticated', 'public.jobs', 'TRUNCATE') then" in text
    assert "if has_table_privilege('anon', 'public.jobs', 'SELECT') then" in text
    assert "NOT the committed 009_rollback" in text and "drop " not in text.lower() and "delete " not in text.lower()
    with pytest.raises(ValueError):
        livecheck.rollback_009_sql(before, after, [["anon", "public.jobs; drop table x", "SELECT", True]])
    plan = livecheck.plan_009(before, after)
    assert (plan["before"], plan["after"], plan["unchanged"], len(plan["revoked"]), len(plan["granted"])) == (3, 1, 1, 2, 0)


# ---- reverts ---------------------------------------------------------------------------------------------------------
def test_a_revert_stages_every_applied_file_and_then_its_own(tmp_path):
    hist = [[str(e.version), e.name, "d"] for e in release.prefix("008")]
    entries = lr.revert_entries("008", hist, "20270101000000", None, None)
    assert [e.name for e in entries] == [*[e.name for e in release.prefix("008")], "008_rollback"]
    assert entries[-1].filename == "20270101000000_008_rollback.sql" and entries[-1].sha256 == release.entry("008_rollback").sha256
    after_008_revert = [*hist, ["20270101000000", "008_rollback", "d"]]
    entries = lr.revert_entries("007", after_008_revert, "20270102000000", None, None)
    assert [e.filename for e in entries][-2:] == ["20270101000000_008_rollback.sql", "20270102000000_007_rollback.sql"]
    generated = write(tmp_path / "live-rollback-009_x.sql", "-- generated\n")
    entries = lr.revert_entries("009", [[str(e.version), e.name, "d"] for e in release.prefix("009")], "20270103000000", generated, SHA)
    assert entries[-1].name == "009_rollback_live" and entries[-1].sha256 == SHA and entries[-1].path() == generated
    with pytest.raises(TargetRefused):
        lr.revert_entries("008", [*hist, ["20270101000000", "something_else", "d"]], "20270102000000", None, None)
    with pytest.raises(TargetRefused):
        lr.revert_entries("008", [["20990101000000", "001_initial", "d"]], "20990102000000", None, None)


def test_a_restored_default_privilege_entry_may_print_its_items_in_another_order():
    a = {"default_acl": [["postgres", "public", "r", "{postgres=a/postgres,anon=r/postgres}"]], "whole": {"default_acl": []}}
    b = {"default_acl": [["postgres", "public", "r", "{anon=r/postgres,postgres=a/postgres}"]], "whole": {"default_acl": []}}
    assert lr.canonical_defaults(a)["default_acl"] == lr.canonical_defaults(b)["default_acl"]
    c = {"default_acl": [["postgres", "public", "r", "{anon=rw/postgres,postgres=a/postgres}"]], "whole": {"default_acl": []}}
    assert lr.canonical_defaults(a)["default_acl"] != lr.canonical_defaults(c)["default_acl"]
