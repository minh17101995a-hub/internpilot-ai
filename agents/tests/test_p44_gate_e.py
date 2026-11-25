"""P4.4 G-E (docs/v2/25): the G-E commands' refusals before any connection, the helpers that need no database, the
synthetic files and the local web launcher's rules. Offline; the database and API parts are rehearsed by
scripts/ge_rehearsal.py on a staging-like PostgreSQL 17 cluster."""

from __future__ import annotations

import io
import json
import os
import struct
import sys
import zipfile
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace

import pytest

from internpilot import api_keys, dbcheck, ge_files, privileges

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts"))
import ge_validate as ge
import staging_web as web

FP = "a" * 64


def _run(args: list[str], **kw) -> tuple[int, str]:
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = ge.main(args, **kw)
    return rc, buf.getvalue()


@pytest.mark.parametrize("args, says", [
    (["--phase", "ge-preflight"], "--expect-server-fingerprint"),
    (["--phase", "ge-run", "--execute-ge"], "--expect-server-fingerprint"),
    (["--phase", "ge-status", "--expect-server-fingerprint", "1234"], "--expect-server-fingerprint"),
    (["--phase", "ge-run", "--expect-server-fingerprint", FP], "needs --execute-ge"),
    (["--phase", "ge-preflight", "--expect-server-fingerprint", FP, "--execute-ge"], "does not belong"),
    (["--phase", "ge-status", "--expect-server-fingerprint", FP, "--execute-ge"], "does not belong"),
    (["--phase", "ge-preflight", "--expect-server-fingerprint", FP], "only the rehearsal"),
])
def test_g_e_commands_refuse_bad_invocations_before_connecting(args, says, tmp_path, monkeypatch):
    def no_connect(*_a, **_k):
        raise AssertionError("a connection was attempted")

    monkeypatch.setattr(ge.psycopg, "connect", no_connect)
    rc, out = _run([*args, "--local-dsn", "host=localhost dbname=postgres", "--evidence-dir", str(tmp_path)])
    assert rc == 2 and says in out


def test_files_dir_is_for_the_rehearsal_only(tmp_path, monkeypatch):
    monkeypatch.setattr(ge.psycopg, "connect", lambda *_a, **_k: (_ for _ in ()).throw(AssertionError("connected")))
    rc, out = _run(["--phase", "ge-preflight", "--expect-server-fingerprint", FP, "--staging-env", str(tmp_path / "x.env"),
                    "--expect-ref", "abcdefghijklmnopqrst", "--files-dir", str(tmp_path)])
    assert rc == 2 and "--files-dir is for the offline rehearsal only" in out
    rc, out = _run(["--phase", "ge-preflight", "--expect-server-fingerprint", FP, "--local-dsn", "host=localhost dbname=postgres",
                    "--staging-env", str(tmp_path / "x.env"), "--files-dir", str(tmp_path)], api_factory=lambda t: None)
    assert rc == 2 and "not both" in out


def _target(url: str, ref: str = "fhesnztfbkaadowriabk") -> SimpleNamespace:
    return SimpleNamespace(api_url=url, project_ref=ref)


@pytest.mark.parametrize("url, ok", [
    ("https://fhesnztfbkaadowriabk.supabase.co", True),
    ("https://fhesnztfbkaadowriabk.supabase.co/", True),
    ("http://fhesnztfbkaadowriabk.supabase.co", False),                  # no TLS
    ("https://zvgcotherprojectrefxx.supabase.co", False),               # another project
    ("https://fhesnztfbkaadowriabk.supabase.co.evil.test", False),
    ("https://fhesnztfbkaadowriabk.supabase.co/rest/v1", False),        # a path
    ("https://fhesnztfbkaadowriabk.supabase.co:8443", False),           # a port
    ("https://fhesnztfbkaadowriabk.supabase.co/?x=1", False),
])
def test_the_api_url_must_be_exactly_this_project_over_https(url, ok):
    assert ge.api_url_check(_target(url))[1] is ok


def test_keys_go_in_the_apikey_header_only_and_only_a_session_is_a_bearer_token():
    api = ge.Api("https://x.supabase.co", "sb_publishable_abcdefgh", "sb_secret_abcdefgh")
    assert api.headers("publishable", None) == {"apikey": "sb_publishable_abcdefgh"}
    assert api.headers("secret", None) == {"apikey": "sb_secret_abcdefgh"}
    assert api.headers("publishable", "user.jwt.token") == {"apikey": "sb_publishable_abcdefgh", "Authorization": "Bearer user.jwt.token"}


def test_refusals_are_recognised_in_the_documented_forms_only():
    assert ge.too_large(413, b"") and ge.too_large(400, {"statusCode": "413", "error": "Payload too large"})
    assert ge.too_large(400, {"message": "The object exceeded the maximum allowed size"})
    assert not ge.too_large(400, {"statusCode": "403", "message": "new row violates row-level security policy"})
    assert not ge.too_large(200, {})
    assert ge.wrong_type(415, b"") and ge.wrong_type(400, {"statusCode": "415", "error": "invalid_mime_type"})
    assert not ge.wrong_type(400, {"statusCode": "404", "error": "not_found"})
    assert ge.permission_refused(401, {"code": "42501"}) and ge.permission_refused(403, {"code": "42501"})
    assert not ge.permission_refused(403, {"code": "P0001", "message": "NOT_OWNER"})     # a function's own refusal is another check
    assert not ge.permission_refused(200, {"code": "42501"})
    assert all(ge.denied(s) for s in (400, 401, 403, 404)) and not ge.denied(200) and not ge.denied(500)


def test_upload_tokens_are_read_from_either_answer_shape():
    assert ge.upload_token({"token": "t1", "url": "/object/upload/sign/b/k?token=t2"}) == "t1"
    assert ge.upload_token({"url": "/object/upload/sign/b/k?token=t2"}) == "t2"
    assert ge.upload_token({"url": "/object/upload/sign/b/k"}) is None
    assert ge.upload_token(b"") is None


def test_the_matrix_lists_come_from_the_reviewed_target():
    assert ge.READ_TABLES == sorted(privileges.TARGET_008["tables"]["authenticated"]) and len(ge.READ_TABLES) == 21
    assert ge.REFERENCE_TABLE in ge.READ_TABLES
    assert set(ge.SERVICE_READS) <= set(ge.READ_TABLES) and len(ge.SERVICE_READS) == 3
    assert ge.LIMIT == dbcheck.UPLOAD_LIMIT_BYTES == 10 * 1024 * 1024


def test_evidence_lookups_take_only_what_happened(tmp_path):
    assert ge.recorded_008_evidence(tmp_path) == (None, "no passing 008 execute evidence found")
    good = {"phase": "migrate-008", "failed": 0, "cli_push_output": "Applying migration ...", "S2_digest": "b" * 64,
            "snapshot_digest_after": "c" * 64}
    (tmp_path / "migrate-008_20261123T073046Z.json").write_text(json.dumps({"phase": "migrate-008", "failed": 0}))   # the dry run
    (tmp_path / "migrate-008_20261123T075011Z.json").write_text(json.dumps(good))
    (tmp_path / "migrate-008_20261123T080000Z.json").write_text(json.dumps({**good, "failed": 2}))
    assert ge.recorded_008_evidence(tmp_path)[1] == "migrate-008_20261123T075011Z.json"
    assert ge.recorded_ge_runs(tmp_path) == []
    (tmp_path / "ge-run_20261124T010000Z.json").write_text(json.dumps({"phase": "ge-run", "created": {"users": {}}}))  # refused
    run = {"phase": "ge-run", "failed": 1, "created": {"users": {"A": {"id": "11111111-1111-4111-8111-111111111111"}}}}
    (tmp_path / "ge-run_20261124T020000Z.json").write_text(json.dumps(run))                                          # stopped late
    assert [n for n, _ in ge.recorded_ge_runs(tmp_path)] == ["ge-run_20261124T020000Z.json"]
    assert ge.ge_user_ids(ge.recorded_ge_runs(tmp_path)) == {"11111111-1111-4111-8111-111111111111"}


def test_synthetic_files_have_the_structure_the_web_check_expects():
    pdf = ge_files.pdf()
    assert pdf.startswith(b"%PDF-1.4") and b"%%EOF" in pdf[-2048:] and len(pdf) >= 64 and b"/Encrypt" not in pdf
    xref = int(pdf.rsplit(b"startxref\n", 1)[1].split(b"\n")[0])
    offsets = [int(line[:10]) for line in pdf[xref:].split(b"\n")[3:8]]
    assert all(pdf[o:].startswith(b"%d 0 obj" % (i + 1)) for i, o in enumerate(offsets))
    assert ge_files.broken_pdf().startswith(b"%PDF-1.4") and b"%%EOF" not in ge_files.broken_pdf()
    big = ge_files.sized_pdf(ge.LIMIT + 1)
    assert len(big) == ge.LIMIT + 1 and big.startswith(b"%PDF-1.4") and big.endswith(b"%%EOF\n")
    with pytest.raises(ValueError):
        ge_files.sized_pdf(10)
    z = zipfile.ZipFile(io.BytesIO(ge_files.docx()))
    assert {"[Content_Types].xml", "word/document.xml"} <= set(z.namelist()) and "word/vbaProject.bin" not in z.namelist()
    assert all(not (i.flag_bits & 1) for i in z.infolist()) and ge_files.docx() == ge_files.docx()
    png = ge_files.png()
    assert png.startswith(b"\x89PNG\r\n\x1a\n") and png[12:16] == b"IHDR" and png[-8:-4] == b"IEND"
    assert struct.unpack(">II", png[16:24]) == (1, 1)
    jpg = ge_files.jpeg()
    assert jpg[:3] == b"\xff\xd8\xff" and jpg[-2:] == b"\xff\xd9"
    files = ge_files.browser_set()
    assert sorted(files) == ["broken.pdf", "receipt.jpg", "receipt.png", "valid.docx", "valid.pdf"]
    assert all(ge_files.NOTE.encode() in data or name.startswith("receipt") or name == "broken.pdf"
               for name, (data, _) in files.items() if name != "valid.docx")


def _tree(tmp_path: Path, *, git: bool = False, env_file: str | None = None, next_version: str | None = "16.4.6") -> Path:
    tree = tmp_path / "export"
    (tree / "apps" / "web").mkdir(parents=True)
    (tree / "apps" / "web" / "package.json").write_text(json.dumps({"dependencies": {"next": "16.4.6"}}))
    if git:
        (tree / ".git").mkdir()
    if env_file:
        (tree / "apps" / "web" / env_file).write_text("X=1\n")
    if next_version:
        (tree / "node_modules" / "next").mkdir(parents=True)
        (tree / "node_modules" / "next" / "package.json").write_text(json.dumps({"version": next_version}))
    return tree


@pytest.mark.parametrize("kw, failing", [
    ({}, []),
    ({"git": True}, ["this tree is an export, not a git checkout (no .git)"]),
    ({"env_file": ".env.local"}, ["the app folder holds no .env* file for Next.js to load"]),
    ({"env_file": ".env"}, ["the app folder holds no .env* file for Next.js to load"]),
    ({"next_version": None}, ["Next.js 16.4.6 is installed in this tree (npm ci)"]),
    ({"next_version": "16.4.3"}, ["Next.js 16.4.6 is installed in this tree (npm ci)"]),       # the main checkout's p3 packages
])
def test_the_web_launcher_runs_only_from_an_export_with_its_own_packages_and_no_env_file(tmp_path, kw, failing):
    assert [n for n, ok, _ in web.tree_checks(_tree(tmp_path, **kw)) if not ok] == failing


def test_the_owner_login_must_be_private_mode_600_and_synthetic(tmp_path):
    private = tmp_path / "private" / "internpilot2" / "staging"
    private.mkdir(parents=True)
    login = private / "ge_owner_login_abcd1234.json"
    login.write_text(json.dumps({"email": "ge-a-abcd1234@example.test", "user_id": "11111111-1111-4111-8111-111111111111"}))
    os.chmod(login, 0o600)
    checks, uid = web.login_checks(login, tmp_path)
    assert all(ok for _, ok, _ in checks) and uid == "11111111-1111-4111-8111-111111111111"
    os.chmod(login, 0o644)
    assert not all(ok for _, ok, _ in web.login_checks(login, tmp_path)[0])
    os.chmod(login, 0o600)
    login.write_text(json.dumps({"email": "someone@gmail.com", "user_id": "11111111-1111-4111-8111-111111111111"}))
    assert not all(ok for _, ok, _ in web.login_checks(login, tmp_path)[0])
    outside = tmp_path / "elsewhere.json"
    outside.write_text(json.dumps({"email": "ge-a@example.test", "user_id": "11111111-1111-4111-8111-111111111111"}))
    os.chmod(outside, 0o600)
    assert not all(ok for _, ok, _ in web.login_checks(outside, tmp_path)[0])


def test_the_web_app_gets_only_the_browser_safe_settings():
    t = SimpleNamespace(api_url="https://fhesnztfbkaadowriabk.supabase.co", publishable_key="sb_publishable_x", secret_key="sb_secret_y",
                        dsn="postgresql://postgres.x:pw@host:5432/postgres")
    env = web.web_env(t, "11111111-1111-4111-8111-111111111111", 3000)  # type: ignore[arg-type]
    assert set(env) == {"PATH", "HOME", "LANG", *web.PASSED_ON}
    assert "sb_secret_y" not in json.dumps(env) and "pw@host" not in json.dumps(env)
    assert env["SUBMISSION_MODE"] == "disabled" and env["APP_BASE_URL"] == "http://127.0.0.1:3000"
    assert env["NEXT_TELEMETRY_DISABLED"] == "1"



def _jwt(claims: dict) -> str:
    import base64
    enc = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip("=")
    return f"{enc({'alg': 'HS256', 'typ': 'JWT'})}.{enc(claims)}.signature"


@pytest.mark.parametrize("key, kind", [
    ("sb_publishable_abc12345", "publishable"),
    ("sb_secret_abc12345", "secret"),
    ("sb_secret_abc", "unknown"),                                                                       # too short
    ("sb_secret_abc 12345", "unknown"),                                                                 # whitespace inside
    (_jwt({"iss": "supabase", "ref": "fhesnztfbkaadowriabk", "role": "anon"}), "legacy"),             # even this project's
    (_jwt({"iss": "supabase", "ref": "fhesnztfbkaadowriabk", "role": "service_role"}), "legacy"),
    ("", "unknown"),
])
def test_api_keys_are_classified_offline_and_legacy_keys_are_never_accepted(key, kind):
    assert api_keys.key_kind(key) == kind


def test_a_swapped_legacy_or_foreign_key_pair_is_refused_before_any_contact():
    ok = SimpleNamespace(project_ref="fhesnztfbkaadowriabk", publishable_key="sb_publishable_xxxxxxxx", secret_key="sb_secret_yyyyyyyy")
    assert all(c[1] for c in ge.api_key_checks(ok))
    swapped = SimpleNamespace(project_ref="fhesnztfbkaadowriabk", publishable_key="sb_secret_yyyyyyyy", secret_key="sb_publishable_xxxxxxxx")
    assert [c[1] for c in ge.api_key_checks(swapped)] == [False, False]
    legacy = SimpleNamespace(project_ref="fhesnztfbkaadowriabk", publishable_key=_jwt({"ref": "fhesnztfbkaadowriabk", "role": "anon"}),
                             secret_key=_jwt({"ref": "fhesnztfbkaadowriabk", "role": "service_role"}))
    assert [c[1] for c in ge.api_key_checks(legacy)] == [False, False]
    assert all("sb_" not in c[2] and "eyJ" not in c[2] for c in ge.api_key_checks(swapped) + ge.api_key_checks(legacy))
    assert "would reach the browser" in " ".join(api_keys.pair_problems("sb_secret_yyyyyyyy", "sb_publishable_xxxxxxxx"))
    assert api_keys.pair_problems("sb_publishable_xxxxxxxx", "sb_secret_yyyyyyyy") == []


def test_no_secret_can_reach_the_browser_bundle():
    """Next.js puts into the browser bundle only NEXT_PUBLIC_ variables and next.config's `env`. The web source reads
    two public settings; secret names appear only in its forbidden lists; next.config maps nothing; the launcher gives
    the app no secret, and refuses a secret-format value in a public variable."""
    import re as _re
    names: set[str] = set()
    for f in (REPO / "apps/web/src").rglob("*.ts*"):
        text = f.read_text(encoding="utf-8")
        names |= set(_re.findall(r"process\.env\.([A-Z0-9_]+)", text))
        for line in text.splitlines():
            if _re.search(r"SUPABASE_SECRET_KEY|SERVICE_ROLE|SUPABASE_DATABASE_URL", line):
                assert "FORBIDDEN" in line, f"{f.name}: {line.strip()[:80]}"
    assert {n for n in names if n.startswith("NEXT_PUBLIC_")} == {"NEXT_PUBLIC_SUPABASE_URL", "NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY"}
    assert names <= {"NEXT_PUBLIC_SUPABASE_URL", "NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY", "NODE_ENV", "SUBMISSION_MODE", "VERCEL_GIT_COMMIT_SHA"}
    config = (REPO / "apps/web/next.config.ts").read_text(encoding="utf-8")
    assert "env:" not in config and "process.env" not in config
    t = SimpleNamespace(api_url="https://fhesnztfbkaadowriabk.supabase.co", publishable_key="sb_publishable_xxxxxxxx",
                        secret_key="sb_secret_yyyyyyyy")
    env = web.web_env(t, "11111111-1111-4111-8111-111111111111", 3000)  # type: ignore[arg-type]
    assert all(ok for _, ok, _ in web.env_checks(env, t))  # type: ignore[arg-type]
    leaked = {**env, "NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY": "sb_secret_yyyyyyyy"}
    assert [ok for _, ok, _ in web.env_checks(leaked, t)] == [False, False]  # type: ignore[arg-type]
