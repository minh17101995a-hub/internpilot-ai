"""P4.5 (docs/v2/31, section 6): the live target and its owner commands. Offline, on a fictional repository: no
database, no network. The rule under test is the inverse of the staging rule: the live tool accepts only what is on
the production denylist, and the staging tools keep refusing exactly that.

Fictional identifiers only: production ref `prodprodprodprodprod`, staging ref `stagstagstagstagstag`, fake keys.
"""

from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
import typing
from pathlib import Path

import pytest
from psycopg.conninfo import conninfo_to_dict

from internpilot import live_target as lt
from internpilot import targets as t
from internpilot.targets import TargetRefused

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts"))
import live_target as cli  # the owner script, not the package module

PROD_REF, STAG_REF, OTHER_REF = "prodprodprodprodprod", "stagstagstagstagstag", "otherotherotherother"
PROD_PW, STAG_PW = "Prod-Secret-Pw-91", "Stag-Secret-Pw-27"
PROD_HOST = "aws-0-ap-southeast-2.pooler.supabase.com"
PROD_DSN = f"postgresql://postgres.{PROD_REF}:{PROD_PW}@{PROD_HOST}:5432/postgres"
LIVE_DSN = PROD_DSN + "?sslmode=verify-full"
STAG_DSN = f"postgresql://postgres.{STAG_REF}:{STAG_PW}@aws-0-ap-southeast-1.pooler.supabase.com:5432/postgres?sslmode=verify-full"
CA_REL = "private/internpilot2/live/prod-ca.crt"
FAKE_CA = "-----BEGIN CERTIFICATE-----\nMIIBfakeSupabaseRootCaForTestsOnly\n-----END CERTIFICATE-----\n"
OTHER_CA = "-----BEGIN CERTIFICATE-----\nMIIBanotherFakeRootCaForTestsOnly\n-----END CERTIFICATE-----\n"
PUB, SEC, LEGACY = "sb_publishable_LIVEFAKEFAKEFAKE00", "sb_secret_LIVEFAKEFAKEFAKEFAKE00", "eyJhbGciOiJIUzI1NiJ9.eyJmYWtlIjoxfQ.fakesig"
TYPED_PW = "T@ped #pw:with/odd%chars"
SECRET_STRINGS = (PROD_PW, STAG_PW, PUB, SEC, LEGACY, TYPED_PW, "sb_secret_PRODFAKEFAKEFAKEFAKE00")
FP = "ab" * 32


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def live_env(root: Path, **over: str | None) -> Path:
    vals: dict[str, str | None] = {"LIVE_PROJECT_REF": PROD_REF, "LIVE_DATABASE_URL": LIVE_DSN, "LIVE_SSLROOTCERT": CA_REL,
                                   "LIVE_SUPABASE_URL": f"https://{PROD_REF}.supabase.co"}
    vals.update(over)
    body = "".join(f"{k}={v}\n" for k, v in vals.items() if v is not None and v != "")
    path = write(root / lt.LIVE_ENV_FILE, body)
    os.chmod(path, 0o600)
    return path


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    """A fictional checkout: production env files, the owner's denylist, a CA certificate and a valid live env file."""
    root = tmp_path / "checkout"
    root.mkdir()
    git = ["git", "-C", str(root), "-c", "user.name=T", "-c", "user.email=t@example.test", "-c", "commit.gpgsign=false"]
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    write(root / ".gitignore", "private/\n")
    subprocess.run([*git, "add", ".gitignore"], check=True)
    subprocess.run([*git, "commit", "-q", "-m", "init"], check=True)
    (root / "agents").mkdir()
    (root / "supabase" / "migrations").mkdir(parents=True)
    write(root / "agents/.env", f"SUPABASE_DATABASE_URL={PROD_DSN}\nSUPABASE_URL=https://{PROD_REF}.supabase.co\n"
                                "SUPABASE_SECRET_KEY=sb_secret_PRODFAKEFAKEFAKEFAKE00\nSUBMISSION_MODE=disabled\n")
    write(root / "apps/web/.env.local", f"NEXT_PUBLIC_SUPABASE_URL=https://{PROD_REF}.supabase.co\n")
    write(root / t.DENYLIST_FILE, json.dumps({"project_refs": [PROD_REF], "hosts": []}))
    write(root / CA_REL, FAKE_CA)
    live_env(root)
    return root.resolve()


def refused(fn, *args, **kw) -> str:
    with pytest.raises(TargetRefused) as e:
        fn(*args, **kw)
    msg = str(e.value)
    for s in SECRET_STRINGS:
        assert s not in msg, "a refusal message must never carry a secret"
    assert "postgresql://" not in msg
    return msg


def approved(repo: Path) -> lt.LiveTarget:
    target = lt.load_live(repo / lt.LIVE_ENV_FILE, repo)
    lt.write_live_approval(target, repo, confirm_ref=PROD_REF)
    return target


# ---- the live configuration ----------------------------------------------------------------------------------------
def test_the_live_configuration_is_exactly_the_production_connection(repo):
    target = lt.load_live(repo / lt.LIVE_ENV_FILE, repo)
    assert target.project_ref == PROD_REF and target.identity.pooler and target.sslmode == "verify-full"
    assert target.identity.fingerprint() == lt.production_identity(repo).fingerprint()
    parts = conninfo_to_dict(target.dsn)
    assert parts["sslmode"] == "verify-full" and parts["gssencmode"] == "disable"
    assert Path(str(parts["sslrootcert"])) == (repo / CA_REL)
    assert target.label().startswith("LIVE ") and PROD_REF not in target.label() and PROD_PW not in target.label()
    assert PROD_PW not in repr(target) and "postgresql://" not in repr(target)
    assert PROD_PW in target.secrets()                       # what output must be scrubbed of


def test_only_the_project_on_the_production_denylist_is_accepted(repo):
    env = repo / lt.LIVE_ENV_FILE
    live_env(repo, LIVE_PROJECT_REF=STAG_REF, LIVE_DATABASE_URL=STAG_DSN, LIVE_SUPABASE_URL=f"https://{STAG_REF}.supabase.co")
    assert "not on the production denylist" in refused(lt.load_live, env, repo)
    # on the owner's list, but not the connection the worker uses: another region's pooler, then the direct host
    for dsn, fields in ((f"postgresql://postgres.{PROD_REF}:{PROD_PW}@aws-0-ap-southeast-1.pooler.supabase.com:5432/postgres?sslmode=verify-full", "host"),
                        (f"postgresql://postgres:{PROD_PW}@db.{PROD_REF}.supabase.co:5432/postgres?sslmode=verify-full", "host, user"),
                        (f"postgresql://postgres.{PROD_REF}:{PROD_PW}@{PROD_HOST}:5432/other?sslmode=verify-full", "database")):
        live_env(repo, LIVE_DATABASE_URL=dsn)
        msg = refused(lt.load_live, env, repo)
        assert "not the production connection" in msg and f"It differs in: {fields} (the values are never shown)" in msg
        assert not any(value in msg for value in ("southeast-1", "db.", "other?", PROD_HOST))    # which part, never its value
    # a second project listed by hand does not become "live": agents/.env decides which connection is production
    write(repo / t.DENYLIST_FILE, json.dumps({"project_refs": [PROD_REF, STAG_REF], "hosts": []}))
    live_env(repo, LIVE_PROJECT_REF=STAG_REF, LIVE_DATABASE_URL=STAG_DSN, LIVE_SUPABASE_URL=None)
    assert "not the production connection" in refused(lt.load_live, env, repo)


def test_the_owners_denylist_file_and_the_production_connection_must_both_be_known(repo):
    env = live_env(repo)
    write(repo / t.DENYLIST_FILE, json.dumps({"project_refs": [OTHER_REF], "hosts": []}))     # ref known from agents/.env only
    assert "not on the production denylist" in refused(lt.load_live, env, repo)
    (repo / t.DENYLIST_FILE).unlink()
    assert "denylist is missing" in refused(lt.load_live, env, repo)
    write(repo / t.DENYLIST_FILE, json.dumps({"project_refs": [PROD_REF], "hosts": []}))
    write(repo / "agents/.env", f"SUPABASE_URL=https://{PROD_REF}.supabase.co\n")              # no database URL there
    assert "production connection is not known" in refused(lt.load_live, env, repo)


def test_nothing_is_accepted_by_both_families_of_tools(repo):
    live = repo / lt.LIVE_ENV_FILE
    assert lt.load_live(live, repo).project_ref == PROD_REF
    refused(t.load_staging, live, repo)                                              # no STAGING_* names in it
    as_staging = write(repo / "private/internpilot2/staging/staging.env",
                       f"STAGING_PROJECT_REF={PROD_REF}\nSTAGING_DATABASE_URL={LIVE_DSN}\nSTAGING_SSLROOTCERT={CA_REL}\n")
    assert "denylist" in refused(t.load_staging, as_staging, repo)                  # the live values, staging names
    assert "staging setting names" in refused(lt.load_live, as_staging, repo)
    real_staging = write(as_staging, f"STAGING_PROJECT_REF={STAG_REF}\nSTAGING_DATABASE_URL={STAG_DSN}\nSTAGING_SSLROOTCERT={CA_REL}\n")
    assert t.load_staging(real_staging, repo).project_ref == STAG_REF               # a staging project: staging tools only
    refused(lt.load_live, real_staging, repo)
    live_env(repo, LIVE_PROJECT_REF=STAG_REF, LIVE_DATABASE_URL=STAG_DSN, LIVE_SUPABASE_URL=None)
    assert "not on the production denylist" in refused(lt.load_live, live, repo)   # staging values, live names


def test_names_and_places_of_the_live_file(repo, tmp_path):
    env = repo / lt.LIVE_ENV_FILE
    refused(lt.load_live, None, repo)
    refused(lt.load_live, repo / "private/internpilot2/live/missing.env", repo)
    assert "production env file" in refused(lt.load_live, repo / "agents/.env", repo)
    assert "private/" in refused(lt.load_live, write(repo / "live.env", env.read_text()), repo)
    assert "private/" in refused(lt.load_live, write(tmp_path / "elsewhere/live.env", env.read_text()), repo)
    for extra, word in (("STAGING_PROJECT_REF=x", "staging setting names"), ("SUPABASE_URL=x", "LIVE_* settings only"),
                        ("OWNER_USER_ID=x", "LIVE_* settings only"), ("LIVE_SECRET_KEY=" + SEC, "LIVE_* settings only")):
        live_env(repo)
        with env.open("a") as f:
            f.write(extra + "\n")
        assert word in refused(lt.load_live, env, repo)
    for key in lt.LIVE_DB_KEYS:
        live_env(repo, **{key: None})
        assert key in refused(lt.load_live, env, repo)
    live_env(repo, LIVE_PROJECT_REF="not-a-ref")
    refused(lt.load_live, env, repo)


def test_the_connection_discipline_is_the_staging_one(repo, tmp_path):
    env = repo / lt.LIVE_ENV_FILE
    for dsn in (PROD_DSN, PROD_DSN + "?sslmode=require", PROD_DSN + "?sslmode=verify-ca"):
        live_env(repo, LIVE_DATABASE_URL=dsn)
        assert "verify-full" in refused(lt.load_live, env, repo)
    live_env(repo, LIVE_DATABASE_URL=LIVE_DSN + "&sslrootcert=/tmp/other.crt")
    assert "sslrootcert" in refused(lt.load_live, env, repo)
    live_env(repo, LIVE_DATABASE_URL=LIVE_DSN.replace(":5432/", ":6543/"))
    refused(lt.load_live, env, repo)                                               # not the production connection either
    live_env(repo, LIVE_SSLROOTCERT=str(write(tmp_path / "outside.crt", FAKE_CA)))
    assert "private/" in refused(lt.load_live, env, repo)
    live_env(repo, LIVE_SSLROOTCERT="private/internpilot2/live/missing.crt")
    assert lt.load_live(env, repo).ca_state == "missing"                           # loads, but nothing may connect
    lt_target = lt.load_live(live_env(repo), repo)
    lt.write_live_approval(lt_target, repo, confirm_ref=PROD_REF)
    live_env(repo, LIVE_SSLROOTCERT="private/internpilot2/live/missing.crt")
    assert "CA certificate" in refused(lt.resolve_live, env, repo, expect_ref=PROD_REF)


def test_only_a_publishable_key_and_only_this_projects_api_host(repo):
    env = repo / lt.LIVE_ENV_FILE
    for bad in (SEC, LEGACY, "something-else"):
        live_env(repo, LIVE_PUBLISHABLE_KEY=bad)
        assert "only a publishable key" in refused(lt.load_live, env, repo)
    live_env(repo, LIVE_PUBLISHABLE_KEY=PUB)
    target = lt.load_live(env, repo, need_api=True)
    assert target.publishable_key == PUB and PUB in target.secrets() and PUB not in repr(target)
    live_env(repo)
    assert "LIVE_PUBLISHABLE_KEY" in refused(lt.load_live, env, repo, need_api=True)
    for url in (f"https://{STAG_REF}.supabase.co", f"http://{PROD_REF}.supabase.co", f"https://{PROD_REF}.supabase.co/rest/v1",
                f"https://{PROD_REF}.supabase.co:8443", f"https://{PROD_REF}.supabase.co?x=1", f"https://{PROD_REF}.supabase.co#x",
                f"https://someone@{PROD_REF}.supabase.co", f"https://someone:word@{PROD_REF}.supabase.co",
                f"https://{PROD_REF}.supabase.co@elsewhere.example.test"):
        live_env(repo, LIVE_SUPABASE_URL=url)
        assert "LIVE_SUPABASE_URL" in refused(lt.load_live, env, repo)


# ---- approval and fingerprint ----------------------------------------------------------------------------------------
def test_nothing_connects_without_the_owners_approval_of_exactly_this_target(repo):
    env = repo / lt.LIVE_ENV_FILE
    assert "not approved" in refused(lt.resolve_live, env, repo, expect_ref=PROD_REF)
    target = lt.load_live(env, repo)
    refused(lt.write_live_approval, target, repo, confirm_ref=STAG_REF)
    assert not (repo / lt.LIVE_APPROVAL_FILE).exists()
    lt.write_live_approval(target, repo, confirm_ref=PROD_REF)
    record = json.loads((repo / lt.LIVE_APPROVAL_FILE).read_text())
    assert record["project_ref"] == PROD_REF and record["db_host"] == PROD_HOST and record["sslmode"] == "verify-full"
    assert not any(s in json.dumps(record) for s in SECRET_STRINGS)               # identifiers only
    assert lt.resolve_live(env, repo, expect_ref=PROD_REF).project_ref == PROD_REF
    refused(lt.resolve_live, env, repo, expect_ref=None)
    refused(lt.resolve_live, env, repo, expect_ref=STAG_REF)
    write(repo / CA_REL, OTHER_CA)                                                 # the certificate swapped after approval
    assert "ca_sha256" in refused(lt.resolve_live, env, repo, expect_ref=PROD_REF)
    changed = lt.load_live(env, repo)
    assert "already approved" in refused(lt.write_live_approval, changed, repo, confirm_ref=PROD_REF)
    lt.write_live_approval(changed, repo, confirm_ref=PROD_REF, replace=True)
    assert lt.resolve_live(env, repo, expect_ref=PROD_REF).ca_sha256 == changed.ca_sha256


def test_a_placeholder_password_blocks_every_connecting_command(repo):
    approved(repo)
    for pw in ("[YOUR-PASSWORD]", "replace_with_the_password"):
        live_env(repo, LIVE_DATABASE_URL=LIVE_DSN.replace(PROD_PW, pw))
        assert "password" in refused(lt.resolve_live, repo / lt.LIVE_ENV_FILE, repo, expect_ref=PROD_REF)


def test_the_server_fingerprint_is_bound_into_the_approval(repo):
    env = repo / lt.LIVE_ENV_FILE
    target = lt.load_live(env, repo)
    assert "not approved" in refused(lt.bind_fingerprint, target, repo, fingerprint=FP, source="x.json")
    lt.write_live_approval(target, repo, confirm_ref=PROD_REF)
    assert lt.approved_fingerprint(repo) is None
    refused(lt.bind_fingerprint, target, repo, fingerprint="not-a-digest", source="x.json")
    lt.bind_fingerprint(target, repo, fingerprint=FP.upper(), source="live-connect_1.json")
    assert lt.approved_fingerprint(repo) == FP
    assert "another server fingerprint" in refused(lt.bind_fingerprint, target, repo, fingerprint="cd" * 32, source="y.json")
    lt.write_live_approval(target, repo, confirm_ref=PROD_REF)                      # the same target again: binding kept
    assert lt.approved_fingerprint(repo) == FP
    write(repo / CA_REL, OTHER_CA)
    lt.write_live_approval(lt.load_live(env, repo), repo, confirm_ref=PROD_REF, replace=True)
    assert lt.approved_fingerprint(repo) is None                                    # another configuration: bind again


def test_preconnect_checks_name_production_and_show_no_secret(repo):
    target = approved(repo)
    checks = lt.live_preconnect_checks(target, repo)
    assert len(checks) == 6 and all(ok for _, ok, _ in checks), checks
    assert any("this IS the production project" in n for n, _, _ in checks)
    text = json.dumps(checks)
    assert PROD_REF not in text and not any(s in text for s in SECRET_STRINGS)
    write(repo / t.DENYLIST_FILE, json.dumps({"project_refs": [OTHER_REF], "hosts": []}))
    assert [ok for n, ok, _ in lt.live_preconnect_checks(target, repo) if "production project" in n] == [False]


def test_a_live_target_is_never_a_write_target_for_the_other_tools(repo):
    target = approved(repo)
    assert set(typing.get_args(t.WriteTarget)) == {t.LocalTarget, t.StagingTarget}
    assert not isinstance(target, typing.get_args(t.WriteTarget))
    assert "no verified write target" in refused(t.verify_write_target, object(), target)


def test_the_instruction_phrases_are_fixed():
    assert lt.INSTRUCTIONS == {"009": "EXECUTE 009 ON LIVE", "007": "EXECUTE 007 ON LIVE", "008": "EXECUTE 008 ON LIVE"}
    assert lt.REVERT_INSTRUCTIONS["008"] == "EXECUTE REVERT 008 ON LIVE" and set(lt.REVERT_INSTRUCTIONS) == set(lt.INSTRUCTIONS)


# ---- the owner commands (scripts/live_target.py) ---------------------------------------------------------------------
def run(capsys, argv: list[str], **kw) -> tuple[int, str]:
    rc = cli.main(argv, **kw)
    out = capsys.readouterr().out
    for s in SECRET_STRINGS:
        assert s not in out, "no command output may carry a secret"
    assert "postgresql://" not in out
    return rc, out


def test_init_writes_the_live_file_from_identifiers_and_a_typed_password(repo, tmp_path, capsys):
    (repo / lt.LIVE_ENV_FILE).unlink()
    (repo / CA_REL).unlink()
    download = write(tmp_path / "Downloads/prod-ca-2021.crt", FAKE_CA)
    base = ["init", "--repo-root", str(repo), "--ca", str(download)]
    rc, out = run(capsys, [*base, "--confirm-ref", PROD_REF])                          # not a terminal
    assert rc == 2 and "run this in a terminal" in out and not (repo / lt.LIVE_ENV_FILE).exists()
    link = tmp_path / "Downloads/link-to-ca.crt"
    link.symlink_to(download)
    rc, out = run(capsys, ["init", "--repo-root", str(repo), "--ca", str(link), "--confirm-ref", PROD_REF],
                  ask=lambda _: TYPED_PW, interactive=True)
    assert rc == 2 and "not a link" in out and not (repo / lt.LIVE_ENV_FILE).exists()
    rc, out = run(capsys, [*base, "--confirm-ref", STAG_REF], ask=lambda _: TYPED_PW, interactive=True)
    assert rc == 2 and "REFUSED" in out and not (repo / lt.LIVE_ENV_FILE).exists()
    rc, out = run(capsys, [*base, "--confirm-ref", PROD_REF], ask=lambda _: "", interactive=True)
    assert rc == 2 and "no password was typed" in out and not (repo / lt.LIVE_ENV_FILE).exists()
    prompts: list[str] = []

    def ask(prompt: str) -> str:
        prompts.append(prompt)
        return TYPED_PW + "\n"

    rc, out = run(capsys, [*base, "--confirm-ref", PROD_REF], ask=ask, interactive=True)
    env = repo / lt.LIVE_ENV_FILE
    assert rc == 0 and "nothing was contacted" in out and len(prompts) == 1 and PROD_REF not in prompts[0]
    assert stat.S_IMODE(env.stat().st_mode) == 0o600
    assert stat.S_IMODE((repo / lt.LIVE_DIR / "prod-ca-2021.crt").stat().st_mode) == 0o600
    target = lt.load_live(env, repo)
    parts = conninfo_to_dict(target.dsn)
    assert parts["password"] == TYPED_PW and parts["host"] == PROD_HOST and parts["user"] == f"postgres.{PROD_REF}"
    assert PROD_PW not in env.read_text()                    # the password of agents/.env was not copied
    assert sorted(t.read_env_file(env)) == ["LIVE_DATABASE_URL", "LIVE_PROJECT_REF", "LIVE_SSLROOTCERT", "LIVE_SUPABASE_URL"]
    rc, out = run(capsys, [*base, "--confirm-ref", PROD_REF], ask=ask, interactive=True)
    assert rc == 2 and "already exists" in out
    rc, out = run(capsys, [*base, "--confirm-ref", PROD_REF, "--replace"], ask=ask, interactive=True)
    assert rc == 0


def test_init_refuses_a_production_connection_that_is_not_the_session_pooler(repo, tmp_path, capsys):
    (repo / lt.LIVE_ENV_FILE).unlink()
    download = write(tmp_path / "ca.crt", FAKE_CA)
    for dsn in (f"postgresql://postgres:{PROD_PW}@db.{PROD_REF}.supabase.co:5432/postgres",
                f"postgresql://postgres.{PROD_REF}:{PROD_PW}@{PROD_HOST}:6543/postgres"):
        write(repo / "agents/.env", f"SUPABASE_DATABASE_URL={dsn}\n")
        rc, out = run(capsys, ["init", "--repo-root", str(repo), "--confirm-ref", PROD_REF, "--ca", str(download)],
                      ask=lambda _: TYPED_PW, interactive=True)
        assert rc == 2 and "Session pooler" in out and not (repo / lt.LIVE_ENV_FILE).exists()
    write(repo / "agents/.env", f"SUPABASE_DATABASE_URL={PROD_DSN}\n")
    rc, out = run(capsys, ["init", "--repo-root", str(repo), "--confirm-ref", PROD_REF, "--ca", str(write(tmp_path / "bad.crt", "nope"))],
                  ask=lambda _: TYPED_PW, interactive=True)
    assert rc == 2 and "certificate" in out


def test_set_key_takes_a_publishable_key_only(repo, capsys):
    env = repo / lt.LIVE_ENV_FILE
    before = t.read_env_file(env)
    base = ["set-key", "--repo-root", str(repo), "--confirm-ref", PROD_REF]
    for bad in (SEC, LEGACY):
        rc, out = run(capsys, base, ask=lambda _, v=bad: v, interactive=True)
        assert rc == 2 and "only a publishable key is accepted" in out and t.read_env_file(env) == before
    rc, out = run(capsys, base, ask=lambda _: PUB, interactive=True)
    assert rc == 0 and "publishable key, " in out and stat.S_IMODE(env.stat().st_mode) == 0o600
    after = t.read_env_file(env)
    assert after.pop("LIVE_PUBLISHABLE_KEY") == PUB and after == before
    rc, out = run(capsys, base, ask=lambda _: PUB, interactive=True)
    assert rc == 2 and "already set" in out
    rc, out = run(capsys, base)
    assert rc == 2 and "run this in a terminal" in out


def test_check_approve_bind_and_retire(repo, capsys):
    root = ["--repo-root", str(repo)]
    prompts: list[str] = []

    def at_terminal(argv: list[str], typed: str = PROD_REF) -> tuple[int, str]:
        return run(capsys, argv, interactive=True, confirm=lambda prompt: prompts.append(prompt) or typed)

    # every command is the owner's own: without a terminal nothing is read and nothing is written
    for argv in (["check", *root], ["approve", *root, "--confirm-ref", PROD_REF], ["bind-fingerprint", *root, "--confirm-ref", PROD_REF],
                 ["retire", *root, "--confirm-ref", PROD_REF], ["retire", *root, "--confirm-ref", PROD_REF, "--execute-retire"]):
        rc, out = run(capsys, argv, confirm=lambda _: pytest.fail("no prompt without a terminal"))
        assert rc == 2 and "run this in a terminal" in out and "live configuration" not in out
    assert not (repo / lt.LIVE_APPROVAL_FILE).exists() and (repo / lt.LIVE_ENV_FILE).exists()

    rc, out = at_terminal(["check", *root])
    assert rc == 3 and "approved: NO" in out and "live configuration OK" in out and "secret key:         none" in out
    rc, out = at_terminal(["approve", *root, "--confirm-ref", STAG_REF])
    assert rc == 2 and not (repo / lt.LIVE_APPROVAL_FILE).exists() and prompts == []       # refused before any prompt
    rc, out = at_terminal(["approve", *root, "--confirm-ref", PROD_REF], typed=STAG_REF)   # the argument alone is not enough
    assert rc == 2 and "typed at the prompt" in out and not (repo / lt.LIVE_APPROVAL_FILE).exists()
    rc, out = at_terminal(["approve", *root, "--confirm-ref", PROD_REF], typed=f" {PROD_REF.upper()}\n")
    assert rc == 0 and "nothing was contacted" in out
    assert len(prompts) == 2 and all("prod…" in q and PROD_REF not in q for q in prompts)
    rc, out = at_terminal(["check", *root])
    assert rc == 0 and "approved: yes" in out and "server fingerprint bound: no" in out and "ready to connect: yes" in out
    os.chmod(repo / lt.LIVE_ENV_FILE, 0o644)
    rc, out = at_terminal(["check", *root])
    assert rc == 3 and "not 600" in out
    os.chmod(repo / lt.LIVE_ENV_FILE, 0o600)

    bind = ["bind-fingerprint", *root, "--confirm-ref", PROD_REF]
    rc, out = at_terminal(bind)
    assert rc == 2 and "no passing read-only live connect check" in out
    target = lt.load_live(repo / lt.LIVE_ENV_FILE, repo)
    good = {"phase": "live-connect", "passed": 14, "failed": 0, "read_only": True, "txid_assigned": None, "tls": True,
            "approved_identity": target.identity.fingerprint(), "server_fingerprint_sha256": FP}
    ev = repo / lt.LIVE_EVIDENCE_DIR
    for name, change in (("live-connect_20261201T000001Z.json", {"failed": 1}), ("live-connect_20261201T000002Z.json", {"tls": False}),
                         ("live-connect_20261201T000003Z.json", {"approved_identity": "0" * 64}),
                         ("live-connect_20261201T000004Z.json", {"txid_assigned": 771}), ("connect_20261201T000005Z.json", {})):
        write(ev / name, json.dumps(good | change))
    rc, out = at_terminal(bind)
    assert rc == 2 and lt.approved_fingerprint(repo) is None        # none of those is a passing check of this target
    write(repo / "private/elsewhere/live-connect_20261201T000009Z.json", json.dumps(good))
    rc, out = at_terminal(bind)
    assert rc == 2 and lt.approved_fingerprint(repo) is None        # a record in another folder is never looked at
    write(ev / "live-connect_20261201T000006Z.json", json.dumps(good))
    rc, out = at_terminal(bind, typed="not-the-ref")
    assert rc == 2 and "typed at the prompt" in out and lt.approved_fingerprint(repo) is None
    rc, out = at_terminal(bind)
    assert rc == 0 and lt.approved_fingerprint(repo) == FP and "live-connect_20261201T000006Z.json" in out
    rc, out = at_terminal(["check", *root])
    assert rc == 0 and "server fingerprint bound: yes" in out

    retire = ["retire", *root, "--confirm-ref", PROD_REF]
    rc, out = at_terminal(["retire", *root, "--confirm-ref", STAG_REF, "--execute-retire"])
    assert rc == 2 and (repo / lt.LIVE_ENV_FILE).exists()
    asked = len(prompts)
    rc, out = at_terminal(retire)
    assert rc == 0 and "would remove" in out and (repo / lt.LIVE_ENV_FILE).exists() and len(prompts) == asked   # a dry run asks nothing
    rc, out = at_terminal([*retire, "--execute-retire"], typed=STAG_REF)
    assert rc == 2 and (repo / lt.LIVE_ENV_FILE).exists() and not list(ev.glob("*retired*"))
    rc, out = at_terminal([*retire, "--execute-retire"])
    assert rc == 0 and not (repo / lt.LIVE_ENV_FILE).exists()
    assert (repo / lt.LIVE_APPROVAL_FILE).exists() and (repo / CA_REL).exists()
    records = sorted(q.name for q in ev.glob("live-retired_*.json"))
    assert len(records) == 1 and json.loads((ev / records[0]).read_text())["removed"] == [str(lt.LIVE_ENV_FILE)]
    assert not list(ev.glob(".*pending"))
    assert "does not exist" in refused(lt.load_live, repo / lt.LIVE_ENV_FILE, repo)
    rc, out = at_terminal([*retire, "--execute-retire"])
    assert rc == 0 and "nothing to remove" in out


def test_the_evidence_folder_of_the_owner_commands_cannot_be_chosen(repo, capsys):
    for cmd in ("bind-fingerprint", "retire"):
        with pytest.raises(SystemExit):                                # argparse: no such option any more
            cli.main([cmd, "--repo-root", str(repo), "--confirm-ref", PROD_REF, "--evidence-dir", str(repo / "private/elsewhere")],
                     interactive=True, confirm=lambda _: PROD_REF)
        capsys.readouterr()


def test_a_live_file_that_was_never_approved_can_still_be_retired_and_never_without_its_record(repo, capsys):
    env, ev = repo / lt.LIVE_ENV_FILE, repo / lt.LIVE_EVIDENCE_DIR
    assert not (repo / lt.LIVE_APPROVAL_FILE).exists()
    retire = ["retire", "--repo-root", str(repo), "--execute-retire", "--confirm-ref"]
    rc, out = run(capsys, [*retire, STAG_REF], interactive=True, confirm=lambda _: STAG_REF)
    assert rc == 2 and env.exists()
    write(ev, "a file where the evidence folder should be")           # the record cannot be written
    rc, out = run(capsys, [*retire, PROD_REF], interactive=True, confirm=lambda _: PROD_REF)
    assert rc == 2 and "could not be written" in out and env.exists(), "the password file was removed without a record"
    ev.unlink()
    rc, out = run(capsys, [*retire, PROD_REF], interactive=True, confirm=lambda _: PROD_REF)
    assert rc == 0 and not env.exists() and len(list(ev.glob("live-retired_*.json"))) == 1 and not list(ev.glob(".*pending"))
