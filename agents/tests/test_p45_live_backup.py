"""P4.5 (docs/v2/31, section 3): the backup helper's refusals before any connection, how the password reaches
pg_dump, where a backup may be written, what a dump lists, and the check of the owner's copy of the stored files.

Offline: every test fails if a database connection is opened. The dump and the restore themselves are driven by
scripts/live_rehearsal.py on a throwaway cluster with synthetic rows. Fictional values only.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import subprocess
import sys
from contextlib import redirect_stdout
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts"))
import live_backup as lb

PW = "Dump-Secret-Pw-73"
DSN = f"postgresql://postgres.prodprodprodprodprod:{PW}@aws-0-ap-southeast-2.pooler.supabase.com:5432/postgres?sslmode=verify-full&sslrootcert=/x/ca.crt"
FP = "ab" * 32
LOCAL = "host=127.0.0.1 port=5999 user=postgres dbname=postgres"


@pytest.fixture()
def no_connection(monkeypatch):
    calls: list[str] = []

    def connect(*args, **kwargs):
        calls.append("connect")
        raise AssertionError("a database connection was opened where none may be")

    monkeypatch.setattr(lb.psycopg, "connect", connect)
    return calls


def fake_bin(folder: Path, **versions: str) -> Path:
    """A bin folder whose programs only print a version line."""
    folder.mkdir(parents=True)
    for name, version in versions.items():
        p = folder / name
        p.write_text(f'#!/bin/sh\necho "{name} (PostgreSQL) {version}"\n', encoding="utf-8")
        p.chmod(0o755)
    return folder


def run(argv: list[str], **kw) -> tuple[int, str]:
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = lb.main(argv, **kw)
    out = buf.getvalue()
    assert PW not in out and "postgresql://" not in out
    return rc, out


# ---- the password and the tools ----------------------------------------------------------------------------------------
def test_the_password_reaches_pg_dump_in_its_environment_and_never_in_an_argument(monkeypatch):
    monkeypatch.setenv("PGSERVICE", "someone-elses-service")
    monkeypatch.setenv("PGPASSWORD", "the-shells-own")
    monkeypatch.setenv("PGHOST", "elsewhere.example.test")
    env = lb.libpq_env(DSN)
    assert env["PGPASSWORD"] == PW and env["PGSSLMODE"] == "verify-full" and env["PGSSLROOTCERT"] == "/x/ca.crt"
    assert (env["PGHOST"], env["PGPORT"], env["PGUSER"], env["PGDATABASE"]) == (
        "aws-0-ap-southeast-2.pooler.supabase.com", "5432", "postgres.prodprodprodprodprod", "postgres")
    assert "PGSERVICE" not in env and not Path(env["PGPASSFILE"]).exists() and not Path(env["PGSERVICEFILE"]).exists()
    assert set(env) <= {"PATH", "LC_ALL", "PGPASSFILE", "PGSERVICEFILE", "PGAPPNAME", "PGCONNECT_TIMEOUT", "PGHOST", "PGPORT",
                        "PGUSER", "PGPASSWORD", "PGDATABASE", "PGSSLMODE", "PGSSLROOTCERT"}

    args = lb.dump_command(Path("/pg/bin/pg_dump"), Path("/b/database.dump"), "00000003-0000001B-1")
    assert not any(PW in a or "pooler" in a or "postgres." in a for a in args)
    assert args[:6] == ["/pg/bin/pg_dump", "--format=custom", "--file=/b/database.dump", "--strict-names", "--no-password",
                        "--lock-wait-timeout=30s"]
    assert "--snapshot=00000003-0000001B-1" in args
    assert [a for a in args if a.startswith("--schema=")] == [
        "--schema=public", "--schema=supabase_migrations", "--schema=auth", "--schema=storage"]
    forbidden = ("--clean", "--create", "--data-only", "--exclude", "--no-acl", "--no-owner", "--dbname")
    assert not any(a.startswith(forbidden) for a in args)
    assert not any(a.startswith("--snapshot") for a in lb.dump_command(Path("pg_dump"), Path("x"), None))


def test_only_named_tables_of_auth_and_storage_can_be_left_out_and_each_exactly(tmp_path, no_connection):
    assert lb.exclusions(None) == [] and lb.exclusions([" storage.buckets_vectors", "storage.buckets_vectors", "auth.flow_state"]) == [
        "auth.flow_state", "storage.buckets_vectors"]
    for bad, word in (("public.jobs", "only tables of auth and storage"), ("supabase_migrations.schema_migrations", "only tables"),
                      ("auth.users", "never left out"), ("storage.objects", "never left out"), ("storage.buckets", "never left out"),
                      ("storage", "<schema>.<table>"), ("storage.*", "<schema>.<table>"), ("Storage.Objects", "<schema>.<table>"),
                      ('storage."x"', "<schema>.<table>")):
        with pytest.raises(lb.TargetRefused) as e:
            lb.exclusions([bad])
        assert word in str(e.value), bad
    args = lb.dump_command(Path("/pg/bin/pg_dump"), Path("/b/database.dump"), None, lb.SCHEMAS, ["storage.buckets_vectors"])
    assert args[-1] == '--exclude-table="storage"."buckets_vectors"'                # quoted: exactly that table, no pattern
    assert [a for a in args if a.startswith("--schema=")] == [f"--schema={s}" for s in lb.SCHEMAS]
    rc, text = run(["dump", "--local-dsn", LOCAL, "--pg-bin", str(tmp_path), "--out", str(tmp_path / "b"), "--evidence-dir",
                    str(tmp_path / "ev"), "--expect-server-fingerprint", FP, "--exclude-table", "public.jobs"])
    assert rc == 2 and "only tables of auth and storage" in text and not no_connection


def test_a_table_left_out_is_left_out_of_every_comparison_and_its_columns_too():
    assert lb._kept("storage.objects", ["storage.buckets_vectors"]) is True
    assert lb._kept("storage.buckets_vectors", ["storage.buckets_vectors"]) is False
    assert lb._kept("storage.buckets_vectors.id", ["storage.buckets_vectors"]) is False
    assert lb._kept("storage.buckets_vectors_other", ["storage.buckets_vectors"]) is True


def test_a_tool_is_known_by_the_version_it_prints(tmp_path):
    bin17 = fake_bin(tmp_path / "17", pg_dump="17.12 (Homebrew)", pg_restore="17.12 (Homebrew)")
    path, text, major = lb.tool(bin17, "pg_dump")
    assert (path, text, major) == (bin17 / "pg_dump", "pg_dump (PostgreSQL) 17.12 (Homebrew)", 17)
    assert lb.tool(bin17, "initdb")[2] is None                       # not there
    (bin17 / "pg_ctl").write_text("#!/bin/sh\nexit 3\n", encoding="utf-8")
    (bin17 / "pg_ctl").chmod(0o755)
    assert lb.tool(bin17, "pg_ctl")[2] is None                       # does not run


# ---- where a backup may be written -------------------------------------------------------------------------------------
def test_a_backup_never_overwrites_and_never_lands_where_git_could_pick_it_up(tmp_path):
    assert lb.output_refusal(tmp_path / "new-folder") is None
    (tmp_path / "empty").mkdir()
    assert lb.output_refusal(tmp_path / "empty") is None
    (tmp_path / "full").mkdir()
    (tmp_path / "full" / "x").write_text("x")
    assert "not empty" in lb.output_refusal(tmp_path / "full")
    assert "not empty" in lb.output_refusal(tmp_path / "full" / "x")                # a file is not a folder to fill
    (tmp_path / "link").symlink_to(tmp_path / "empty")
    assert "symbolic link" in lb.output_refusal(tmp_path / "link")
    assert "does not exist" in lb.output_refusal(tmp_path / "no" / "such" / "parent")

    repo = tmp_path / "checkout"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    assert "git" in lb.output_refusal(repo / "backup")
    (repo / ".gitignore").write_text("private/\n")
    (repo / "private").mkdir()
    assert lb.output_refusal(repo / "private" / "backup-2026-11-24") is None       # ignored there: git cannot pick it up
    assert "git" in lb.output_refusal(repo / "docs-backup")


# ---- what a dump lists -------------------------------------------------------------------------------------------------
TOC = """;
; Archive created at 2026-11-24 12:00:00 +08
;     dbname: postgres
;
; Selected TOC Entries:
;
7; 2615 2200 SCHEMA - public postgres
3601; 0 0 ACL - SCHEMA public postgres
230; 1259 16500 TABLE public jobs postgres
231; 1259 16520 TABLE auth users postgres
3590; 0 16500 TABLE DATA public jobs postgres
3591; 0 16520 TABLE DATA auth users postgres
3592; 0 16530 TABLE DATA storage objects postgres
3460; 3256 16700 POLICY public jobs owner_select postgres
3461; 3256 16701 POLICY storage objects owner_read postgres
3450; 0 16500 ROW SECURITY public jobs postgres
3602; 0 0 ACL public TABLE jobs postgres
2110; 826 16800 DEFAULT ACL public DEFAULT PRIVILEGES FOR TABLES postgres
3600; 0 0 SEQUENCE SET public audit_events_id_seq postgres
"""


def test_what_a_dump_lists_is_read_from_its_table_of_contents():
    toc = lb.toc_summary(TOC)
    assert toc["table_data"] == [["auth", "users"], ["public", "jobs"], ["storage", "objects"]]
    assert toc["entries"] == {"ACL": 2, "DEFAULT ACL": 1, "POLICY": 2, "ROW SECURITY": 1, "SCHEMA": 1, "SEQUENCE SET": 1,
                              "TABLE": 2, "TABLE DATA": 3}
    assert lb.toc_summary("") == {"table_data": [], "entries": {}}


def test_structure_is_compared_as_facts_whatever_their_order():
    recorded = {"catalogue": {"columns": [["jobs", "id"], ["jobs", "title"]], "functions": [["f()", "abc"]]},
                "acl": [["jobs", "authenticated", "SELECT"], ["jobs", "service_role", "SELECT"]],
                "default_acl": [["postgres", "public", "r", "{postgres=arwdDxtm/postgres,service_role=r/postgres}"]],
                "buckets": [["candidate-originals", False, None, None]], "owners": [["relation r", "jobs", "postgres"]],
                "policies": [["public", "jobs", "owner_select", "PERMISSIVE", "{authenticated}", "SELECT", "(owner_id = auth.uid())", ""]]}
    restored = json.loads(json.dumps(recorded))
    restored["acl"].reverse()                                                        # another collation sorts names differently
    restored["catalogue"]["columns"].reverse()
    restored["default_acl"][0][3] = "{service_role=r/postgres,postgres=arwdDxtm/postgres}"
    assert lb.structure_differences(recorded, restored) == []

    restored["acl"].append(["jobs", "anon", "SELECT"])
    restored["policies"] = []
    restored["catalogue"]["functions"] = [["f()", "other body"]]
    assert lb.structure_differences(recorded, restored) == [
        "catalogue.functions: 1 recorded entries are missing after the restore, 1 are new",
        "acl: 0 recorded entries are missing after the restore, 1 are new",
        "policies: 1 recorded entries are missing after the restore, 0 are new"]


def test_a_restore_error_is_counted_and_named_by_its_statement_never_by_its_text():
    stderr = ('pg_restore: error: could not execute query: ERROR:  schema "public" already exists\n'
              'Command was: CREATE SCHEMA public;\n\n\n'
              'pg_restore: error: COPY failed for table "users": ERROR:  duplicate key value violates unique constraint "users_pkey"\n'
              'DETAIL:  Key (email)=(someone@example.test) already exists.\n'
              'CONTEXT:  COPY users, line 1: "aaaa someone@example.test"\n'
              'Command was: COPY auth.users (id, email) FROM stdin;\n'
              'pg_restore: warning: errors ignored on restore: 2\n')
    errors, commands = lb.restore_errors(stderr)
    assert errors == 2 and commands == [lb.PUBLIC_EXISTS, "COPY auth.users (id, email) FROM stdin;"]
    assert "example.test" not in json.dumps(commands)
    assert lb.restore_errors("") == (0, [])
    assert lb.restore_errors("pg_restore: error: could not connect\n") == (1, [])


# ---- the owner's copy of the stored files ------------------------------------------------------------------------------
CV, RECEIPT, OTHER = b"%PDF synthetic cv " * 40, b"%PDF synthetic receipt " * 30, b"%PDF another file " * 40
OWNER = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa1"


def sha(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def downloads(root: Path) -> Path:
    files = root / "files"
    (files / "candidate-originals" / OWNER).mkdir(parents=True)
    (files / "application-receipts").mkdir()
    (files / "candidate-originals" / OWNER / "My CV final.pdf").write_bytes(CV)
    (files / "candidate-originals" / "second upload.pdf").write_bytes(OTHER)
    (files / "application-receipts" / "receipt.pdf").write_bytes(RECEIPT)
    (files / ".DS_Store").write_bytes(b"finder")
    (files / "candidate-originals" / ".DS_Store").write_bytes(b"finder")
    return files


def expected(**changes) -> dict:
    base = {"counts": {"candidate-originals": 2, "application-receipts": 1},
            "sizes": {"candidate-originals": sorted([len(CV), len(OTHER)]), "application-receipts": [len(RECEIPT)]},
            "documents": [["candidate-originals", sha(CV), len(CV)], ["application-receipts", sha(RECEIPT), len(RECEIPT)]]}
    return {**base, **changes}


def verdict(expect: dict, files: Path) -> tuple[list[str], dict]:
    checks, record = lb.compare_files(expect, *lb.local_files(files))
    return [name for name, ok, _ in checks if not ok], record


def test_a_complete_copy_passes_and_its_record_holds_sizes_and_digests_but_no_name(tmp_path):
    files = downloads(tmp_path)
    failed, record = verdict(expected(), files)
    assert failed == []
    assert record["checked"] is True and (record["documents_matched"], record["documents_expected"]) == (2, 2)
    assert record["buckets"] == {"application-receipts": {"files": 1, "stored_object_records": 1},
                                 "candidate-originals": {"files": 2, "stored_object_records": 2},
                                 "tailored-resumes": {"files": 0, "stored_object_records": 0}}
    assert sorted((f["bucket"], f["bytes"], f["sha256"]) for f in record["files"]) == sorted([
        ("application-receipts", len(RECEIPT), sha(RECEIPT)), ("candidate-originals", len(CV), sha(CV)),
        ("candidate-originals", len(OTHER), sha(OTHER))])
    text = json.dumps(record)
    assert not any(word in text for word in ("My CV", "second upload", "receipt.pdf", OWNER, "DS_Store"))
    assert all(len(f["path_digest"]) == 64 for f in record["files"])


def test_a_missing_file_a_wrong_file_and_an_extra_file_each_fail(tmp_path):
    files = downloads(tmp_path)
    (files / "candidate-originals" / "second upload.pdf").unlink()
    failed, _ = verdict(expected(), files)
    assert failed == ["per bucket there are as many downloaded files as stored-object records",
                      "the downloaded files have the sizes the stored-object records hold"]

    files = downloads(tmp_path / "b")
    (files / "candidate-originals" / OWNER / "My CV final.pdf").write_bytes(CV[:-1] + b"X")       # same size, other content
    failed, record = verdict(expected(), files)
    assert len(failed) == 1 and failed[0].startswith("every document that still has a stored file") and record["documents_matched"] == 1

    files = downloads(tmp_path / "c")
    (files / "application-receipts" / "one too many.pdf").write_bytes(b"x")
    failed, _ = verdict(expected(), files)
    assert failed[0].startswith("per bucket there are as many")

    files = downloads(tmp_path / "d")                                    # the receipt was saved into the wrong bucket folder
    (files / "application-receipts" / "receipt.pdf").rename(files / "candidate-originals" / "receipt.pdf")
    failed, _ = verdict(expected(), files)
    assert len(failed) == 3


def test_two_documents_with_the_same_content_need_two_files(tmp_path):
    files = downloads(tmp_path)
    twice = expected(documents=[["candidate-originals", sha(CV), len(CV)], ["candidate-originals", sha(CV), len(CV)]])
    failed, record = verdict(twice, files)
    assert len(failed) == 1 and record["documents_matched"] == 1
    (files / "candidate-originals" / "second upload.pdf").write_bytes(CV)
    failed, record = verdict({**twice, "sizes": {}}, files)
    assert failed == [] and record["documents_matched"] == 2


def test_only_bucket_folders_with_plain_files_count_and_a_link_is_never_followed(tmp_path):
    files = downloads(tmp_path)
    (files / "holiday-photos").mkdir()
    (files / "holiday-photos" / "x.jpg").write_bytes(b"x")
    failed, _ = verdict(expected(), files)
    assert failed == ["the copy holds bucket folders only, and plain files only in them"]

    files = downloads(tmp_path / "b")
    (files / "loose.pdf").write_bytes(CV)
    assert verdict(expected(), files)[0] == ["the copy holds bucket folders only, and plain files only in them"]

    files = downloads(tmp_path / "c")
    outside = tmp_path / "elsewhere.pdf"
    outside.write_bytes(OTHER)
    (files / "candidate-originals" / "second upload.pdf").unlink()
    (files / "candidate-originals" / "second upload.pdf").symlink_to(outside)
    found, problems = lb.local_files(files)
    assert problems == ["an entry in candidate-originals that is not a plain file"] and len(found["candidate-originals"]) == 1
    (files / "candidate-originals" / "linked-folder").symlink_to(tmp_path, target_is_directory=True)
    assert "a symbolic link in candidate-originals" in lb.local_files(files)[1]


# ---- refusals before any connection ------------------------------------------------------------------------------------
def test_a_dump_is_refused_before_connecting_when_anything_is_missing(tmp_path, no_connection):
    bin17 = fake_bin(tmp_path / "17", pg_dump="17.12", pg_restore="17.12")
    mixed = fake_bin(tmp_path / "mixed", pg_dump="17.12", pg_restore="16.15")
    ev, out = str(tmp_path / "ev"), str(tmp_path / "backup")
    full = tmp_path / "full"
    full.mkdir()
    (full / "x").write_text("x")
    base = ["dump", "--local-dsn", LOCAL, "--pg-bin", str(bin17)]
    cases = [
        (["dump", "--pg-bin", str(bin17), "--out", out], "no target"),
        ([*base, "--out", out, "--expect-server-fingerprint", FP], "its own --evidence-dir"),
        ([*base, "--out", out, "--evidence-dir", ev], "--expect-server-fingerprint"),
        ([*base, "--out", out, "--evidence-dir", ev, "--expect-server-fingerprint", "short"], "--expect-server-fingerprint"),
        ([*base, "--out", str(full), "--evidence-dir", ev, "--expect-server-fingerprint", FP], "not empty"),
        (["dump", "--local-dsn", LOCAL, "--pg-bin", str(mixed), "--out", out, "--evidence-dir", ev, "--expect-server-fingerprint", FP],
         "one PostgreSQL version"),
        (["dump", "--local-dsn", LOCAL, "--pg-bin", str(tmp_path / "nowhere"), "--out", out, "--evidence-dir", ev,
          "--expect-server-fingerprint", FP], "one PostgreSQL version"),
        (["dump", "--local-dsn", "postgresql://postgres:x@db.stagstagstagstagstag.supabase.co:5432/postgres", "--pg-bin", str(bin17),
          "--out", out, "--evidence-dir", ev, "--expect-server-fingerprint", FP], "not a database on this machine"),
        ([*base, "--out", out, "--evidence-dir", ev, "--expect-server-fingerprint", FP, "--expect-ref", "prodprodprodprodprod"],
         "--expect-ref belongs to --live-env"),
    ]
    for argv, word in cases:
        rc, text = run(argv)
        assert rc == 2 and "REFUSED" in text and word in text, (argv, text)
    assert not no_connection and not Path(out).exists() and not Path(ev).exists()


def test_a_backup_of_the_live_project_is_made_and_tested_at_a_terminal_only(tmp_path, no_connection, monkeypatch):
    monkeypatch.setattr(lb.lr, "resolve_target", lambda *a, **k: pytest.fail("the live configuration was read without a terminal"))
    monkeypatch.setattr(lb, "checked_repo_root", lambda *a, **k: pytest.fail("the checkout was read without a terminal"))
    bin17 = fake_bin(tmp_path / "17", pg_dump="17.12", pg_restore="17.12", initdb="17.12", pg_ctl="17.12")
    dump = ["dump", "--repo-root", str(tmp_path), "--live-env", str(tmp_path / "live.env"), "--expect-ref", "prodprodprodprodprod",
            "--expect-server-fingerprint", FP, "--pg-bin", str(bin17), "--out", str(tmp_path / "backup")]
    restore = ["restore-test", "--repo-root", str(tmp_path), "--backup", str(backup_folder(tmp_path / "b", target="live")),
               "--pg-bin", str(bin17)]
    for argv in (dump, restore):
        for kw in ({}, {"interactive": False}):                       # pytest's own stdin is not a terminal either
            rc, text = run(argv, **kw)
            assert rc == 2 and "REFUSED: run this in a terminal" in text and "nothing was read" in text
    rc, text = run([a for a in dump if a not in ("--repo-root", str(tmp_path))], interactive=True)   # refused before both
    assert rc == 2 and "--repo-root <your checkout> is required with --live-env" in text
    assert not no_connection and not (tmp_path / "backup").exists()


def backup_folder(root: Path, **changes) -> Path:
    folder = root / "backup"
    folder.mkdir(parents=True)
    (folder / lb.DUMP_FILE).write_bytes(b"not a real dump")
    record = {"kind": "live-backup", "target": "local", "server_fingerprint": FP, "pg_major": 17, "failed": 0,
              "dump": {"file": lb.DUMP_FILE, "bytes": 15, "sha256": sha(b"not a real dump"), "finished_at": "2026-11-24T10:00:00+08:00"},
              "tables": [], "data": {"rows": {}, "records": {}}, "history": [], "structure": {}, "roles": [], "extensions": [],
              "settings": {}}
    record.update(changes)
    (folder / lb.RECORD_FILE).write_text(json.dumps(record), encoding="utf-8")
    return folder


def test_a_restore_test_is_refused_when_the_folder_is_not_a_passed_dump_of_this_kind(tmp_path, no_connection):
    bin17 = fake_bin(tmp_path / "17", pg_restore="17.12", initdb="17.12", pg_ctl="17.12")
    bin16 = fake_bin(tmp_path / "16", pg_restore="16.15", initdb="16.15", pg_ctl="16.15")
    ev = ["--evidence-dir", str(tmp_path / "ev")]
    empty = tmp_path / "empty"
    empty.mkdir()
    good = backup_folder(tmp_path / "good")
    cases = [
        (["--backup", str(empty), "--pg-bin", str(bin17), *ev], "not a folder this tool wrote"),
        (["--backup", str(backup_folder(tmp_path / "failed", failed=1)), "--pg-bin", str(bin17), *ev], "did not pass its own checks"),
        (["--backup", str(backup_folder(tmp_path / "nodump", dump=None)), "--pg-bin", str(bin17), *ev], "did not pass its own checks"),
        (["--backup", str(good), "--pg-bin", str(bin17)], "its own --evidence-dir"),
        (["--backup", str(backup_folder(tmp_path / "live", target="live")), "--pg-bin", str(bin17), *ev], "needs --repo-root"),
        (["--backup", str(good), "--pg-bin", str(bin17), *ev, "--no-files", "--files", str(tmp_path)], "either --files or --no-files"),
        (["--backup", str(good), "--pg-bin", str(bin16), *ev], "must hold PostgreSQL 17"),
        (["--backup", str(good), "--pg-bin", str(tmp_path / "17-without-initdb"), *ev], "must hold PostgreSQL 17"),
    ]
    for argv, word in cases:
        rc, text = run(["restore-test", *argv])
        assert rc == 2 and "REFUSED" in text and word in text, (argv, text)
    assert not no_connection and not (tmp_path / "ev").exists()


def test_what_a_cut_off_restore_test_left_behind_stops_the_next_one_until_it_is_cleared(tmp_path, monkeypatch, no_connection):
    temp = tmp_path / "temp"
    (temp / "ipb-earlier" / "data").mkdir(parents=True)
    (temp / "ipb-earlier" / "data" / "base").write_text("restored rows")
    (temp / "something-else").mkdir()
    monkeypatch.setattr(lb.tempfile, "tempdir", str(temp))
    bin17 = fake_bin(tmp_path / "17", pg_restore="17.12", initdb="17.12", pg_ctl="17.12")
    folder = backup_folder(tmp_path)
    (folder / lb.DUMP_FILE).write_bytes(b"not a real dump!")                       # so that the run stops right after the check
    argv = ["restore-test", "--backup", str(folder), "--pg-bin", str(bin17), "--evidence-dir", str(tmp_path / "ev")]
    rc, text = run(argv)
    assert rc == 2 and "REFUSED: 1 folder(s) of an earlier restore test" in text and "--clear-leftovers" in text
    assert (temp / "ipb-earlier").is_dir() and not (tmp_path / "ev").exists()
    rc, text = run([*argv, "--clear-leftovers"])
    assert rc == 1 and "REFUSED" not in text                                       # cleared, then on to the dump check
    assert not (temp / "ipb-earlier").exists() and (temp / "something-else").is_dir()


def test_a_dump_that_changed_after_it_was_recorded_is_not_restored(tmp_path, no_connection):
    bin17 = fake_bin(tmp_path / "17", pg_restore="17.12", initdb="17.12", pg_ctl="17.12")
    folder = backup_folder(tmp_path)
    (folder / lb.DUMP_FILE).write_bytes(b"not a real dump!")
    rc, text = run(["restore-test", "--backup", str(folder), "--pg-bin", str(bin17), "--evidence-dir", str(tmp_path / "ev")])
    assert rc == 1 and "[FAIL] the dump file is the one the record describes" in text and "throwaway" not in text
    record = json.loads(max((tmp_path / "ev").glob("live-backup-restore_*.json")).read_text())
    assert record["failed"] == 1 and record["files"] == {"checked": False, "reason": "not reached"}
    assert json.loads((folder / lb.RESTORE_RECORD).read_text())["failed"] == 1
    assert oct((folder / lb.RESTORE_RECORD).stat().st_mode & 0o777) == "0o600"
    assert not no_connection and not [p for p in Path(os.environ.get("TMPDIR", "/tmp")).glob("ipb-*")]
