"""P4.4 G-F (docs/v2/28): the closing tool scripts/staging_close.py. Offline, on a fictional repository: the evidence
index, the secret scan, what the archive may hold, verification, the branch bundle, the classification of what a
deleted project answers (simulated answers only), and the retirement of the local staging secrets."""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import tarfile
from contextlib import redirect_stdout
from pathlib import Path

import psycopg
import pytest

from internpilot import targets as t

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts"))
import staging_close as sc

REF, OTHER, PW = "stagstagstagstagstag", "otherotherotherother", "Stag-Secret-Pw-27"
DSN = f"postgresql://postgres.{REF}:{PW}@aws-0-ap-southeast-1.pooler.supabase.com:5432/postgres?sslmode=verify-full"
CA_REL = "private/internpilot2/staging/supabase-ca.crt"
FAKE_CA = "-----BEGIN CERTIFICATE-----\nMIIBfakeSupabaseRootCaForTestsOnly\n-----END CERTIFICATE-----\n"
PUB, SEC, SYNTH = "sb_publishable_FAKEfakeFAKE_fake01", "sb_secret_FAKEfakeFAKEfake_fake02", "SynthPw-abcdefghijklmnopqrstuv"
SECRETS = (PW, PUB, SEC, SYNTH)
NOT_FOUND = 'connection failed: connection to server at "192.0.2.1", port 5432 failed: FATAL:  Tenant or user not found'
WRONG_PW = 'connection failed: connection to server at "192.0.2.1", port 5432 failed: FATAL:  password authentication failed for user "postgres"'
NO_DNS = {"error": "URLError", "message": "[Errno 8] nodename nor servname provided, or not known"}


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    """A fictional checkout with an approved staging configuration, three evidence files, a synthetic owner's login
    file and files, and one commit on the P4.4 branch."""
    git = ["git", "-C", str(tmp_path), "-c", "user.name=T", "-c", "user.email=t@example.test", "-c", "commit.gpgsign=false"]
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    subprocess.run([*git, "checkout", "-q", "-b", sc.BRANCH], check=True)
    write(tmp_path / ".gitignore", "private/\n")
    subprocess.run([*git, "add", ".gitignore"], check=True)
    subprocess.run([*git, "commit", "-q", "-m", "init"], check=True)
    (tmp_path / "agents").mkdir()
    (tmp_path / "supabase" / "migrations").mkdir(parents=True)
    write(tmp_path / "agents/.env", "SUPABASE_URL=https://prodprodprodprodprod.supabase.co\n")
    write(tmp_path / t.DENYLIST_FILE, json.dumps({"project_refs": ["prodprodprodprodprod"], "hosts": []}))
    write(tmp_path / CA_REL, FAKE_CA)
    env = write(tmp_path / sc.ENV_FILE, f"STAGING_PROJECT_REF={REF}\nSTAGING_DATABASE_URL={DSN}\nSTAGING_SSLROOTCERT={CA_REL}\n"
                                        f"STAGING_SUPABASE_URL=https://{REF}.supabase.co\nSTAGING_PUBLISHABLE_KEY={PUB}\n"
                                        f"STAGING_SECRET_KEY={SEC}\n")
    os.chmod(env, 0o600)
    t.write_approval(t.load_staging(env, tmp_path), tmp_path, confirm_ref=REF)
    ev = tmp_path / sc.EVIDENCE
    write(ev / "connect_20261120T082019Z.json", json.dumps({"phase": "connect", "started_at": "2026-11-20T08:20:18+00:00",
                                                           "passed": 16, "failed": 0, "results": []}))
    write(ev / "S0_catalogue.json", json.dumps({"tables": [["public", "jobs"]]}))
    write(ev / "ge-status_20261124T005806Z.json", json.dumps({
        "phase": "ge-status", "started_at": "2026-11-24T00:57:43+00:00", "passed": 78, "failed": 0,
        "results": [{"check": "STAGING_SECRET_KEY is a secret key (sb_secret_...; legacy JWT keys refused)", "ok": True, "detail": "users=4"}]}))
    login = write(tmp_path / sc.STAGING / "ge_owner_login_abcd1234.json",
                  json.dumps({"email": "ge-a-abcd1234@example.test", "password": SYNTH, "user_id": "11111111-1111-4111-8111-111111111111"}))
    os.chmod(login, 0o600)
    write(tmp_path / sc.STAGING / "ge_files_abcd1234" / "valid.pdf", "%PDF-1.4 synthetic\n")
    return tmp_path


def names(repo: Path) -> list[str]:
    return sorted(p.name for p in (repo / sc.EVIDENCE).iterdir())


def members(archive: Path) -> dict[str, bytes]:
    with tarfile.open(archive, mode="r:gz") as tar:
        return {m.name: (tar.extractfile(m).read() if m.isfile() else b"") for m in tar.getmembers()}  # type: ignore[union-attr]


def _main(args: list[str], repo: Path, ref: str = REF, **kw) -> tuple[int, str]:
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = sc.main(["--repo-root", str(repo), "--expect-ref", ref, *args], **kw)
    return rc, buf.getvalue()


class FakeApi:
    def __init__(self, status: int, body: object) -> None:
        self.answer, self.calls = (status, body), []

    def call(self, method, path, body=None, *, key="publishable", token=None, headers=None):
        self.calls.append((method, path, key))
        return self.answer


class Connected:
    closed = False

    def close(self) -> None:
        self.closed = True


def refusing(text: str):
    def connect(*_a, **_k):
        raise psycopg.OperationalError(text)
    return connect


def make_gone(repo: Path) -> tuple[int, str]:
    return _main(["gone"], repo, connect=refusing(NOT_FOUND), api_factory=lambda _t: FakeApi(0, NO_DNS))


# ---- index and scan ---------------------------------------------------------------------------------------------------

def test_the_index_holds_names_sizes_hashes_and_run_counts_and_no_content(repo):
    idx = sc.build_index(repo, REF)
    assert [e["name"] for e in idx["evidence"]] == ["S0_catalogue.json", "connect_20261120T082019Z.json", "ge-status_20261124T005806Z.json"]
    for e in idx["evidence"]:
        data = (repo / sc.EVIDENCE / e["name"]).read_bytes()
        assert e["bytes"] == len(data) and e["sha256"] == sc.sha256_bytes(data)
    runs = {e["name"]: e for e in idx["evidence"] if "phase" in e}
    assert runs["ge-status_20261124T005806Z.json"]["passed"] == 78 and runs["connect_20261120T082019Z.json"]["phase"] == "connect"
    assert "phase" not in idx["evidence"][0]                                            # a snapshot, not a run record
    assert [c["name"] for c in idx["config"]] == ["APPROVED_TARGET.json", "supabase-ca.crt"]
    assert idx["totals"] == {"files": 5, "bytes": sum(e["bytes"] for e in idx["evidence"] + idx["config"]), "run_records": 2}
    text = json.dumps(idx)
    assert idx["project"] == "stag…" and REF not in text and "users=4" not in text and all(s not in text for s in SECRETS)
    assert sc.build_index(repo, REF) == idx                                              # no clock in it


def test_the_evidence_folder_must_hold_plain_json_files_only(repo):
    write(repo / sc.EVIDENCE / "notes.txt", "x")
    with pytest.raises(sc.Refused, match=r"not a plain \.json file"):
        sc.build_index(repo, REF)
    (repo / sc.EVIDENCE / "notes.txt").unlink()
    (repo / sc.EVIDENCE / "link.json").symlink_to(repo / sc.ENV_FILE)                    # a link to the env file
    with pytest.raises(sc.Refused, match=r"not a plain \.json file"):
        sc.build_index(repo, REF)


@pytest.mark.parametrize("planted, kind", [
    (PW, "the database password or connection string"),
    (SEC, "the secret key"),
    (PUB, "the publishable key"),
    (SYNTH, "a synthetic password"),
    ("sb_secret_SOMEOTHERKEY123", "a secret-key-shaped value"),
    ("postgresql://u:p@h/db", "a connection string"),
    ("eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJ4In0.c2lnbmF0dXJl", "a token-shaped value"),
])
def test_a_planted_secret_is_found_and_the_archive_is_refused_without_showing_it(repo, planted, kind):
    write(repo / sc.EVIDENCE / "ge-run_20261123T092222Z.json", json.dumps({"phase": "ge-run", "detail": f"x {planted} y"}))
    found = sc.scan_files(sc.evidence_files(repo), sc.known_secrets(repo, REF))
    assert kind in found["ge-run_20261123T092222Z.json"]
    with pytest.raises(sc.Refused) as e:
        sc.write_archive(repo, REF)
    assert "ge-run_20261123T092222Z.json" in str(e.value) and planted not in str(e.value)
    assert not (repo / sc.ARCHIVE).exists() or not list((repo / sc.ARCHIVE).iterdir())


def test_ordinary_records_are_clean_and_check_names_are_not_mistaken_for_keys(repo):
    secrets = sc.known_secrets(repo, REF)
    assert secrets is not None and {PW, SEC, PUB, SYNTH} <= set(secrets.values())
    assert sc.scan_files(sc.evidence_files(repo) + sc.config_files(repo), secrets) == {}
    assert sc.scan_text("STAGING_SECRET_KEY is a secret key (sb_secret_...; legacy JWT keys refused)", None) == []


# ---- archive, verify, bundle ------------------------------------------------------------------------------------------

def test_the_archive_holds_evidence_config_index_and_a_note_and_never_the_secrets(repo):
    path, index, how = sc.write_archive(repo, REF, when="20261124T010000Z")
    got = members(path)
    assert sorted(got) == ["INDEX.json", "README.txt", "config/APPROVED_TARGET.json", "config/supabase-ca.crt",
                           "evidence/S0_catalogue.json", "evidence/connect_20261120T082019Z.json", "evidence/ge-status_20261124T005806Z.json"]
    assert json.loads(got["INDEX.json"]) == index == sc.build_index(repo, REF) and "by value" in how
    blob = b"".join(got.values())
    assert all(s.encode() not in blob for s in SECRETS) and b"ge_owner_login" not in blob
    assert oct(path.stat().st_mode & 0o777) == "0o600" and oct(path.parent.stat().st_mode & 0o777) == "0o700"
    side = path.with_name(path.name + ".sha256")
    assert side.read_text().split() == [sc.sha256_file(path), path.name] and oct(side.stat().st_mode & 0o777) == "0o600"
    with tarfile.open(path) as tar:
        assert {(m.uname, m.gname, m.uid) for m in tar.getmembers()} == {("", "", 0)}     # no account name in the headers
    assert all(ok for _, ok, _ in sc.verify_archive(path, index))
    with pytest.raises(sc.Refused, match="never overwritten"):
        sc.write_archive(repo, REF, when="20261124T010000Z")


def test_verify_notices_a_changed_a_missing_and_an_extra_file(repo):
    path, index, _ = sc.write_archive(repo, REF, when="20261124T010000Z")

    def failing(idx: dict) -> list[str]:
        return [n for n, ok, _ in sc.verify_archive(path, idx) if not ok]

    changed = json.loads(json.dumps(index))
    changed["evidence"][0]["sha256"] = "0" * 64
    assert any(n.startswith("evidence:") for n in failing(changed))
    fewer = json.loads(json.dumps(index))
    fewer["evidence"].pop()                                                              # the archive now has an extra file
    assert any(n.startswith("evidence:") for n in failing(fewer))
    more = json.loads(json.dumps(index))
    more["config"].append({"name": "other.crt", "bytes": 1, "sha256": "1" * 64})         # the archive misses one
    assert any(n.startswith("config:") for n in failing(more))
    path.write_bytes(path.read_bytes() + b"\0")                                          # the archive itself changed
    assert f"{path.name} equals its recorded SHA-256" in failing(index)


def test_verify_refuses_an_archive_with_an_env_or_login_file(tmp_path):
    arc = tmp_path / "p44_staging_x.tar.gz"
    with tarfile.open(arc, "w:gz") as tar:
        for name in ("evidence/a.json", "config/staging.env", "evidence/ge_owner_login_abcd1234.json", "../escape.json"):
            data = b"{}"
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    failed = [n for n, ok, _ in sc.verify_archive(arc, {"evidence": [], "config": [], "totals": {}}) if not ok]
    assert "it holds no env file and no login file" in failed
    assert "it holds only evidence/, config/, INDEX.json and README.txt, as plain files" in failed


def test_the_bundle_holds_the_branch_and_git_accepts_it(repo):
    path, tip = sc.write_bundle(repo, sc.BRANCH, when="20261124T010000Z")
    assert path.name == "p44_branch_20261124T010000Z.bundle" and len(tip) == 40 and oct(path.stat().st_mode & 0o777) == "0o600"
    assert all(ok for _, ok, _ in sc.verify_bundle(repo, path))
    heads = subprocess.run(["git", "bundle", "list-heads", str(path)], capture_output=True, text=True, check=True).stdout
    assert f"{tip} refs/heads/{sc.BRANCH}" in heads
    with pytest.raises(sc.Refused, match="no branch"):
        sc.write_bundle(repo, "no/such-branch")
    assert subprocess.run(["git", "-C", str(repo), "status", "--porcelain"], capture_output=True, text=True, check=True).stdout.strip() in ("", "?? agents/", "?? agents/\n?? supabase/")


# ---- gone -----------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("error, outcome", [
    (None, "exists"),
    (WRONG_PW, "exists"),
    (NOT_FOUND, "gone"),
    (NOT_FOUND + "\n" + NOT_FOUND.replace("192.0.2.1", "192.0.2.2"), "gone"),
    ('connection failed: FATAL:  (ENOTFOUND) tenant/user postgres.stag not found', "gone"),
    ("connection timeout expired", "unproven"),
    ('could not translate host name "x" to address: nodename nor servname provided, or not known', "unproven"),
    (NOT_FOUND + "\nconnection failed: FATAL:  remaining connection slots are reserved", "unproven"),
    ("connection failed: FATAL:  Circuit breaker open: too many authentication errors", "unproven"),
    (NOT_FOUND + "\n" + WRONG_PW, "exists"),
])
def test_only_the_poolers_own_no_such_project_answer_counts_as_gone(error, outcome):
    assert sc.classify_db(error)[0] == outcome


@pytest.mark.parametrize("status, body, outcome", [
    (200, {"external": {"email": True}, "disable_signup": True}, "exists"),
    (0, NO_DNS, "gone"),
    (0, {"error": "TimeoutError", "message": "timed out"}, "unproven"),
    (404, {"message": "Not Found"}, "gone"),
    (400, {"message": "project not found"}, "gone"),
    (540, {"message": "Project paused"}, "exists"),
    (401, {"message": "Invalid API key"}, "unproven"),
    (500, b"oops", "unproven"),
    (200, b"<html>hello</html>", "unproven"),
    (200, {"message": "page not found"}, "unproven"),                                  # a 200 is never "gone"
])
def test_the_api_answer_is_classified_the_same_way(status, body, outcome):
    assert sc.classify_api(status, body)[0] == outcome


def test_gone_passes_only_when_both_endpoints_say_so_and_uses_the_publishable_key_only(repo):
    seen = []

    def connect(dsn, **kw):
        seen.append(dsn)
        raise psycopg.OperationalError(NOT_FOUND)

    api = FakeApi(0, NO_DNS)
    rc, out = _main(["gone"], repo, connect=connect, api_factory=lambda _t: api)
    rec, name = sc.newest_record(repo, sc.GONE)
    assert rc == 0 and rec is not None and rec["failed"] == 0 and name.startswith("staging-gone_")
    assert rec["db_probe"]["outcome"] == rec["api_probe"]["outcome"] == "gone" and rec["ref_sha256"] == sc.sha256_bytes(REF.encode())
    assert len(seen) == 1 and f"postgres.{REF}" in seen[0]                               # one attempt, at the staging endpoint
    assert api.calls == [("GET", "/auth/v1/settings", "publishable")]                    # one GET, never the secret key
    text = (repo / sc.EVIDENCE / name).read_text()
    assert all(s not in text and s not in out for s in SECRETS) and "deleted or paused" in rec["note"]
    assert sc.gone_record(repo, REF) == (True, name) and sc.gone_record(repo, OTHER)[0] is False


@pytest.mark.parametrize("db, api_answer, says", [
    ("connected", (200, {"external": {}, "disable_signup": True}), "it has not been deleted"),
    (WRONG_PW, (0, NO_DNS), "refused the password"),
    ("connection timeout expired", (0, NO_DNS), "no network?"),
    (NOT_FOUND, (401, {"message": "Invalid API key"}), "does not know"),
    (NOT_FOUND, (540, {"message": "Project paused"}), "paused, not deleted"),
])
def test_gone_does_not_pass_on_a_live_project_a_wrong_password_no_network_or_an_unknown_answer(repo, db, api_answer, says):
    conn = Connected()
    connect = (lambda *_a, **_k: conn) if db == "connected" else refusing(db)
    rc, out = _main(["gone"], repo, connect=connect, api_factory=lambda _t: FakeApi(*api_answer))
    rec, _ = sc.newest_record(repo, sc.GONE)
    assert rc == 1 and says in out and rec is not None and rec["failed"] >= 1 and sc.gone_record(repo, REF)[0] is False
    assert db != "connected" or conn.closed                                               # a live connection is closed at once


def test_gone_refuses_another_project_before_contacting_anything(repo):
    def no_contact(*_a, **_k):
        raise AssertionError("contacted")

    rc, out = _main(["gone"], repo, ref=OTHER, connect=no_contact, api_factory=no_contact)
    assert rc == 2 and "REFUSED" in out and not list((repo / sc.EVIDENCE).glob("staging-gone_*"))
    rc, out = _main(["gone"], repo, ref="NOT-A-REF", connect=no_contact, api_factory=no_contact)
    assert rc == 2 and "not a Supabase project ref" in out


# ---- retire ---------------------------------------------------------------------------------------------------------------

def test_retire_needs_a_gone_record_and_a_covering_archive_and_removes_nothing_before(repo):
    before = sorted(str(p.relative_to(repo)) for p in (repo / "private").rglob("*"))
    rc, out = _main(["retire", "--execute-retire"], repo)
    assert rc == 1 and "REFUSED" in out and "no staging-gone record" in out and "no archive" in out
    sc.write_archive(repo, REF, when="20261124T010000Z")
    rc, out = _main(["retire", "--execute-retire"], repo)                                 # an archive, but the project was not shown gone
    assert rc == 1 and "REFUSED" in out
    assert sorted(str(p.relative_to(repo)) for p in (repo / "private").rglob("*") if "archive" not in p.parts) == before


def test_retire_removes_exactly_the_local_secrets_and_records_what_it_scanned(repo):
    sc.write_archive(repo, REF, when="20261124T010000Z")
    assert make_gone(repo)[0] == 0
    rc, out = _main(["retire"], repo)                                                      # dry run
    assert rc == 0 and "dry run" in out and (repo / sc.ENV_FILE).exists()
    assert "staging/staging.env" in out and "staging/ge_owner_login_abcd1234.json" in out and "staging/ge_files_abcd1234/" in out
    rc, out = _main(["retire", "--execute-retire"], repo)
    left = sorted(p.name for p in (repo / sc.STAGING).iterdir())
    assert rc == 0 and left == ["APPROVED_TARGET.json", "supabase-ca.crt"]                # the approval and the certificate stay
    rec, name = sc.newest_record(repo, sc.RETIRED)
    assert rec is not None and rec["failed"] == 0
    assert rec["removed"] == ["staging/staging.env", "staging/ge_owner_login_abcd1234.json", "staging/ge_files_abcd1234/"]
    assert set(rec["scanned"]) == ({f"evidence/{n}" for n in names(repo) if n != name}
                                   | {"config/APPROVED_TARGET.json", "config/supabase-ca.crt"})   # all a later archive holds
    assert rec["archive"] == "p44_staging_20261124T010000Z.tar.gz"
    text = (repo / sc.EVIDENCE / name).read_text()
    assert all(s not in text and s not in out for s in SECRETS)
    assert sc.known_secrets(repo, REF) is None
    with pytest.raises(t.TargetRefused, match="does not exist"):
        t.resolve_staging(repo / sc.ENV_FILE, repo, expect_ref=REF)
    assert _main(["retire", "--execute-retire"], repo)[1].count("nothing to retire") == 1  # a second run finds nothing


def test_after_retirement_the_final_archive_takes_only_files_that_were_scanned_by_value(repo):
    sc.write_archive(repo, REF, when="20261124T010000Z")
    make_gone(repo)
    assert _main(["retire", "--execute-retire"], repo)[0] == 0
    path, index, how = sc.write_archive(repo, REF, when="20261124T020000Z")
    assert "when the secrets were retired" in how and all(ok for _, ok, _ in sc.verify_archive(path, index))
    assert {n for n in members(path) if "staging-gone_" in n or "staging-retired_" in n} and len(index["evidence"]) == 5
    write(repo / sc.EVIDENCE / "late_20261125T000000Z.json", json.dumps({"phase": "late"}))   # never scanned by value
    with pytest.raises(sc.Refused, match="not scanned by value"):
        sc.write_archive(repo, REF, when="20261124T030000Z")
    (repo / sc.EVIDENCE / "late_20261125T000000Z.json").unlink()
    write(repo / CA_REL, FAKE_CA + FAKE_CA)                                                # the certificate file changed since
    with pytest.raises(sc.Refused, match="supabase-ca.crt"):
        sc.write_archive(repo, REF, when="20261124T040000Z")


def test_retire_refuses_a_stale_archive_a_link_and_another_projects_record(repo):
    sc.write_archive(repo, REF, when="20261124T010000Z")
    make_gone(repo)
    original = (repo / sc.EVIDENCE / "S0_catalogue.json").read_text()
    write(repo / sc.EVIDENCE / "S0_catalogue.json", json.dumps({"tables": []}))             # changed after the archive
    rc, out = _main(["retire", "--execute-retire"], repo)
    assert rc == 1 and "changed" in out and (repo / sc.ENV_FILE).exists()
    write(repo / sc.EVIDENCE / "S0_catalogue.json", original)
    elsewhere = write(repo / "elsewhere.json", "{}")
    (repo / sc.STAGING / "ge_owner_login_link0000.json").symlink_to(elsewhere)             # a link among the targets
    rc, out = _main(["retire", "--execute-retire"], repo)
    assert rc == 1 and "a link or outside the staging folder" in out and elsewhere.exists() and (repo / sc.ENV_FILE).exists()
    (repo / sc.STAGING / "ge_owner_login_link0000.json").unlink()
    rec_path = max((repo / sc.EVIDENCE).glob("staging-gone_*.json"))
    rec = json.loads(rec_path.read_text())
    rec["ref_sha256"] = sc.sha256_bytes(OTHER.encode())                                     # a record about another project
    rec_path.write_text(json.dumps(rec))
    rc, out = _main(["retire", "--execute-retire"], repo)
    assert rc == 1 and (repo / sc.ENV_FILE).exists()


# ---- command line ---------------------------------------------------------------------------------------------------------

def test_the_commands_write_where_they_should_and_nowhere_else(repo, tmp_path):
    out_file = repo / "docs" / "v2" / "P44_EVIDENCE_INDEX.json"
    out_file.parent.mkdir(parents=True)
    rc, out = _main(["index", "--out", str(out_file)], repo)
    assert rc == 0 and json.loads(out_file.read_text()) == sc.build_index(repo, REF) and "3 files" not in out and "5 files" in out
    rc, out = _main(["index", "--out", str(repo / "private" / "index.json")], repo)
    assert rc == 2 and "not for private/" in out
    rc, out = _main(["verify", "--index", str(out_file)], repo)
    assert rc == 2 and "no archive to verify" in out
    rc, out = _main(["archive"], repo)
    assert rc == 0 and "archive written" in out and all(s not in out for s in SECRETS)
    rc, out = _main(["bundle"], repo)
    assert rc == 0 and "bundle written" in out
    rc, out = _main(["verify", "--index", str(out_file), "--bundle", "newest"], repo)
    assert rc == 0 and "FAIL" not in out
    copy = tmp_path / "copy.tar.gz"                                                         # a second copy elsewhere, without its side file
    copy.write_bytes(max((repo / sc.ARCHIVE).glob(sc.ARCHIVE_GLOB)).read_bytes())
    rc, out = _main(["verify", "--index", str(out_file), "--archive", str(copy)], repo)
    assert rc == 1 and "has its SHA-256 file next to it" in out
    rc, out = _main(["index", "--out", str(out_file)], tmp_path / "not-a-repo")
    assert rc == 2 and "REFUSED" in out
