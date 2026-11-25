"""P4.4 G-E key helper (scripts/staging_keys.py): hidden input, sb_ formats only, an atomic write with mode 600, every
other setting preserved. Offline, on a fictional repository; no real key or project is used."""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
from contextlib import redirect_stdout
from pathlib import Path

import pytest

from internpilot import targets as t
from internpilot.targets import read_env_file

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts"))
import staging_keys as sk

REF, PW = "stagstagstagstagstag", "Stag-Secret-Pw-27"
DSN = f"postgresql://postgres.{REF}:{PW}@aws-0-ap-southeast-1.pooler.supabase.com:5432/postgres?sslmode=verify-full"
CA_REL = "private/internpilot2/staging/supabase-ca.crt"
FAKE_CA = "-----BEGIN CERTIFICATE-----\nMIIBfakeSupabaseRootCaForTestsOnly\n-----END CERTIFICATE-----\n"
PUB, SEC = "sb_publishable_FAKEfakeFAKE_fake01", "sb_secret_FAKEfakeFAKEfake_fake02"
BODY = ("# staging only (fictional)\n"
        f"STAGING_PROJECT_REF={REF}\n"
        f"STAGING_DATABASE_URL={DSN}\n"
        f"STAGING_SSLROOTCERT={CA_REL}\n"
        f"STAGING_SUPABASE_URL=https://{REF}.supabase.co\n"
        "STAGING_PUBLISHABLE_KEY=\n"
        "STAGING_OWNER_USER_ID=\n")


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    """A fictional checkout: private/ git-ignored, a production env file and denylist, the CA file, a staging env file
    without keys, and the owner's approval of it."""
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    write(tmp_path / ".gitignore", "private/\n")
    (tmp_path / "agents").mkdir()
    (tmp_path / "supabase" / "migrations").mkdir(parents=True)
    write(tmp_path / "agents/.env", "SUPABASE_URL=https://prodprodprodprodprod.supabase.co\n")
    write(tmp_path / t.DENYLIST_FILE, json.dumps({"project_refs": ["prodprodprodprodprod"], "hosts": []}))
    write(tmp_path / CA_REL, FAKE_CA)
    env = write(tmp_path / sk.ENV_FILE, BODY)
    os.chmod(env, 0o600)
    t.write_approval(t.load_staging(env, tmp_path), tmp_path, confirm_ref=REF)
    return tmp_path


def state(repo: Path) -> tuple[bytes, int, list[str | None]]:
    env = repo / sk.ENV_FILE
    return env.read_bytes(), env.stat().st_mtime_ns, [sk.sha256_file(repo / p) for p in (t.APPROVAL_FILE, CA_REL, t.DENYLIST_FILE)]


def test_updated_text_changes_only_the_two_key_lines():
    out = sk.updated_text(BODY, {"STAGING_PUBLISHABLE_KEY": PUB, "STAGING_SECRET_KEY": SEC})
    lines = out.splitlines()
    assert lines[5] == f"STAGING_PUBLISHABLE_KEY={PUB}"                     # replaced in place
    assert lines[-1] == f"STAGING_SECRET_KEY={SEC}"                         # appended, the one that was missing
    assert sk.other_lines(out) == sk.other_lines(BODY)                       # comments, order and every other line kept
    kept = sk.updated_text("A=1\nSTAGING_SECRET_KEY=  # filled by the owner\n# STAGING_PUBLISHABLE_KEY=old\nB=2",
                           {"STAGING_PUBLISHABLE_KEY": PUB, "STAGING_SECRET_KEY": SEC})
    assert kept.splitlines() == ["A=1", f"STAGING_SECRET_KEY={SEC}  # filled by the owner", "# STAGING_PUBLISHABLE_KEY=old", "B=2",
                                 f"STAGING_PUBLISHABLE_KEY={PUB}"]
    with pytest.raises(sk.Refused):
        sk.updated_text("STAGING_SECRET_KEY=\nSTAGING_SECRET_KEY=\n", {"STAGING_PUBLISHABLE_KEY": PUB, "STAGING_SECRET_KEY": SEC})


def test_writing_the_keys_preserves_everything_else_and_keeps_mode_600(repo):
    env = repo / sk.ENV_FILE
    before_env, _, guarded = state(repo)
    lines = sk.write_keys(env, repo, REF, PUB, SEC)
    assert read_env_file(env)["STAGING_PUBLISHABLE_KEY"] == PUB and read_env_file(env)["STAGING_SECRET_KEY"] == SEC
    assert {k: v for k, v in read_env_file(env).items() if k not in sk.KEYS} == \
        {k: v for k, v in t.read_env_file(write(repo / "before.env", before_env.decode())).items() if k not in sk.KEYS}
    assert sk.other_lines(env.read_text()) == sk.other_lines(before_env.decode())
    assert oct(env.stat().st_mode & 0o777) == "0o600"
    assert state(repo)[2] == guarded                                         # approval, CA and denylist byte for byte
    assert not list(env.parent.glob(".staging.env.*.tmp"))                    # no temporary file left behind
    assert all(PUB not in line and SEC not in line for line in lines)
    ok, report = sk.check(env, repo, REF)
    assert ok and all(PUB not in line and SEC not in line for line in report)
    t.resolve_staging(env, repo, expect_ref=REF, need_api=True)              # the G-E tools now accept the target


@pytest.mark.parametrize("pub, sec, says", [
    (SEC, PUB, "would reach the browser"),                                    # swapped
    ("eyJhbGciOiJIUzI1NiJ9.eyJyb2xlIjoiYW5vbiJ9.sig", SEC, "legacy JWT key"),
    (PUB, "eyJhbGciOiJIUzI1NiJ9.eyJyb2xlIjoic2VydmljZV9yb2xlIn0.sig", "legacy JWT key"),
    (PUB, PUB, "STAGING_SECRET_KEY is a publishable key"),
    ("sb_publishable_ab", SEC, "not a Supabase API key"),
    ("", "", "not a Supabase API key"),
])
def test_a_wrong_pair_is_refused_and_nothing_is_written(repo, pub, says, sec):
    before = state(repo)
    with pytest.raises(sk.Refused) as e:
        sk.write_keys(repo / sk.ENV_FILE, repo, REF, pub, sec)
    assert says in str(e.value) and all(v not in str(e.value) for v in (PUB, SEC) if v)
    assert state(repo) == before


def test_existing_keys_are_replaced_only_when_asked(repo):
    env = repo / sk.ENV_FILE
    sk.write_keys(env, repo, REF, PUB, SEC)
    before = state(repo)
    with pytest.raises(sk.Refused, match="already set"):
        sk.write_keys(env, repo, REF, PUB.replace("01", "03"), SEC.replace("02", "04"))
    assert state(repo) == before
    sk.write_keys(env, repo, REF, PUB.replace("01", "03"), SEC.replace("02", "04"), replace=True)
    assert read_env_file(env)["STAGING_SECRET_KEY"].endswith("04")


def test_nothing_is_written_when_the_existing_configuration_does_not_resolve(repo):
    (repo / t.APPROVAL_FILE).unlink()
    before = (repo / sk.ENV_FILE).read_bytes()
    with pytest.raises(sk.Refused, match="does not resolve"):
        sk.write_keys(repo / sk.ENV_FILE, repo, REF, PUB, SEC)
    assert (repo / sk.ENV_FILE).read_bytes() == before


def test_a_linked_env_file_is_refused(repo, tmp_path):
    env = repo / sk.ENV_FILE
    real = tmp_path / "elsewhere.env"
    real.write_bytes(env.read_bytes())
    env.unlink()
    env.symlink_to(real)
    with pytest.raises(sk.Refused, match="regular file"):
        sk.write_keys(env, repo, REF, PUB, SEC)


def _main(args: list[str], **kw) -> tuple[int, str]:
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = sk.main(args, **kw)
    return rc, buf.getvalue()


def test_the_command_reads_keys_only_from_a_terminal_and_never_prints_them(repo):
    args = ["--repo-root", str(repo), "--expect-ref", REF]
    rc, out = _main([*args, "--check-only"])
    assert rc == 1 and "missing in the staging env file: STAGING_SECRET_KEY" in out
    rc, out = _main(args, interactive=False)
    assert rc == 2 and "never read from a pipe" in out
    answers = iter([PUB, SEC])
    rc, out = _main(args, ask=lambda _p: next(answers), interactive=True)
    assert rc == 0 and "both keys are in the staging env file" in out and PUB not in out and SEC not in out
    rc, out = _main([*args, "--check-only"])
    assert rc == 0 and f"publishable, {len(PUB)} characters" in out and PUB not in out and SEC not in out
    rc, out = _main(args, ask=lambda _p: pytest.fail("no key may be asked for before the replace question"),
                    confirm=lambda _p: "no", interactive=True)
    assert rc == 2 and "existing keys were kept" in out
    answers = iter([SEC, PUB])                                               # swapped, after agreeing to replace
    rc, out = _main(args, ask=lambda _p: next(answers), confirm=lambda _p: "yes", interactive=True)
    assert rc == 2 and "nothing was written" in out and read_env_file(repo / sk.ENV_FILE)["STAGING_SECRET_KEY"] == SEC
    assert PUB not in out and SEC not in out
