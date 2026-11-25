"""P4.4 G-A database target safety: negative tests first (no database, no network).

Fictional identifiers only: production ref `prodprodprodprodprod`, staging ref `stagstagstagstagstag`, fake keys.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

from internpilot import targets as t
from internpilot.targets import TargetRefused

REPO = Path(__file__).resolve().parents[2]
PROD_REF, STAG_REF, OTHER_REF = "prodprodprodprodprod", "stagstagstagstagstag", "otherotherotherother"
PROD_PW, STAG_PW = "Prod-Secret-Pw-91", "Stag-Secret-Pw-27"
PROD_DSN = f"postgresql://postgres.{PROD_REF}:{PROD_PW}@aws-0-ap-southeast-1.pooler.supabase.com:5432/postgres"
STAG_DSN = f"postgresql://postgres.{STAG_REF}:{STAG_PW}@aws-0-ap-southeast-1.pooler.supabase.com:5432/postgres?sslmode=verify-full"
CA_REL = "private/internpilot2/staging/supabase-ca.crt"
FAKE_CA = "-----BEGIN CERTIFICATE-----\nMIIBfakeSupabaseRootCaForTestsOnly\n-----END CERTIFICATE-----\n"
STAG_SECRET, STAG_PUB = "sb_secret_STAGFAKEFAKEFAKEFAKE00", "sb_publishable_STAGFAKEFAKEFAKE00"
SECRET_STRINGS = (PROD_PW, STAG_PW, STAG_SECRET, STAG_PUB, "sb_secret_PRODFAKEFAKEFAKEFAKE00")


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    """A fictional repository with production env files, an explicit denylist and a valid staging env file."""
    write(tmp_path / "agents/.env", f"SUPABASE_DATABASE_URL={PROD_DSN}\nSUPABASE_URL=https://{PROD_REF}.supabase.co\n"
                                    "SUPABASE_SECRET_KEY=sb_secret_PRODFAKEFAKEFAKEFAKE00\nSUBMISSION_MODE=disabled\n")
    write(tmp_path / "apps/web/.env.local", f"NEXT_PUBLIC_SUPABASE_URL=https://{PROD_REF}.supabase.co\n")
    write(tmp_path / t.DENYLIST_FILE, json.dumps({"project_refs": [PROD_REF], "hosts": []}))
    write(tmp_path / CA_REL, FAKE_CA)
    staging_env(tmp_path)
    return tmp_path


def staging_env(root: Path, **over: str) -> Path:
    vals = {"STAGING_PROJECT_REF": STAG_REF, "STAGING_DATABASE_URL": STAG_DSN, "STAGING_SSLROOTCERT": CA_REL,
            "STAGING_SUPABASE_URL": f"https://{STAG_REF}.supabase.co", "STAGING_SECRET_KEY": STAG_SECRET,
            "STAGING_PUBLISHABLE_KEY": STAG_PUB}
    vals.update(over)
    body = "".join(f"{k}={v}\n" for k, v in vals.items() if v is not None and v != "")
    return write(root / "private/internpilot2/staging/staging.env", body)


def refused(fn, *args, **kw) -> str:
    with pytest.raises(TargetRefused) as e:
        fn(*args, **kw)
    msg = str(e.value)
    for s in SECRET_STRINGS:
        assert s not in msg, "a refusal message must never carry a secret"
    assert "postgresql://" not in msg
    return msg


# ---- identity of connection strings --------------------------------------------------------------------------------
@pytest.mark.parametrize("dsn", ["host=127.0.0.1 port=5432 dbname=x", "postgresql://u:p@localhost/x", "host=/tmp dbname=x",
                                 "dbname=x", "host=::1 dbname=x", "host=127.0.0.1 hostaddr=127.0.0.1 dbname=x"])
def test_local_forms_are_local(dsn, monkeypatch):
    for k in t.LIBPQ_ENV:
        monkeypatch.delenv(k, raising=False)
    assert t.identify(dsn).kind == "local"
    assert t.resolve_local(dsn).identity.kind == "local"


def test_hostaddr_cannot_disguise_a_remote_server_as_localhost(monkeypatch):
    monkeypatch.delenv("PGHOSTADDR", raising=False)
    # libpq connects to hostaddr and only uses host for authentication: the old string check called this "local"
    for dsn in ("postgresql://u:p@localhost/db?hostaddr=203.0.113.9", "host=localhost hostaddr=203.0.113.9 dbname=x"):
        assert t.identify(dsn).kind == "other"
        refused(t.resolve_local, dsn)
    from internpilot.cli import history_import

    assert not history_import.is_local_dsn("host=localhost hostaddr=203.0.113.9 dbname=x")
    assert not history_import.is_local_dsn("postgresql://u:p@localhost:5432/db?host=evil.example.com")


def test_ambiguous_targets_are_refused(monkeypatch):
    refused(t.identify, "")
    refused(t.identify, "host=127.0.0.1,db.prodprodprodprodprod.supabase.co dbname=x")    # libpq would try both
    refused(t.identify, "service=prod")
    refused(t.identify, "postgresql://postgres:pw@aws-0-ap-southeast-1.pooler.supabase.com:5432/postgres")  # no ref
    refused(t.identify, f"postgresql://postgres.{OTHER_REF}:pw@db.{PROD_REF}.supabase.co:5432/postgres")      # two refs
    monkeypatch.setenv("PGSERVICE", "prod")
    refused(t.identify, "host=127.0.0.1 dbname=x")


def test_pghost_in_the_environment_is_taken_into_account(monkeypatch):
    monkeypatch.setenv("PGHOST", f"db.{PROD_REF}.supabase.co")
    ident = t.identify("dbname=postgres")          # no host in the string: libpq would use PGHOST
    assert ident.kind == "supabase" and ident.project_ref == PROD_REF
    refused(t.resolve_local, "dbname=postgres")


def test_supabase_identities_carry_the_project_ref():
    assert t.identify(PROD_DSN).project_ref == PROD_REF
    direct = t.identify(f"postgresql://postgres:x@db.{STAG_REF}.supabase.co:5432/postgres")
    assert direct.kind == "supabase" and direct.project_ref == STAG_REF
    assert PROD_PW not in t.identify(PROD_DSN).label() and PROD_REF not in t.identify(PROD_DSN).label()


# ---- staging configuration ------------------------------------------------------------------------------------------
def test_valid_staging_configuration_uses_only_the_staging_file(repo, monkeypatch):
    monkeypatch.setenv("SUPABASE_DATABASE_URL", PROD_DSN)             # inherited from a shell: must be ignored
    target = t.load_staging(repo / "private/internpilot2/staging/staging.env", repo, need_api=True)
    assert target.project_ref == STAG_REF and target.secret_key == STAG_SECRET
    assert target.dsn.startswith(STAG_DSN + "&sslrootcert=") and target.dsn.endswith("&gssencmode=disable")
    assert STAG_PW not in repr(target) and STAG_SECRET not in repr(target)


def test_missing_configuration_is_refused(repo):
    assert "no staging env file" in refused(t.load_staging, None, repo)
    assert "does not exist" in refused(t.load_staging, repo / "private/none.env", repo)
    env = staging_env(repo, STAGING_DATABASE_URL="")
    assert "STAGING_DATABASE_URL" in refused(t.load_staging, env, repo)
    env = staging_env(repo, STAGING_SECRET_KEY="")
    assert "STAGING_SECRET_KEY" in refused(t.load_staging, env, repo, need_api=True)
    env = staging_env(repo, STAGING_PROJECT_REF="Not-A-Ref")
    assert "not a Supabase project ref" in refused(t.load_staging, env, repo)


def test_no_fallback_to_inherited_production_credentials(repo, monkeypatch):
    monkeypatch.setenv("SUPABASE_DATABASE_URL", STAG_DSN)
    monkeypatch.setenv("INTERNPILOT_HOSTED_DSN", STAG_DSN)
    env = staging_env(repo, STAGING_DATABASE_URL="")
    refused(t.load_staging, env, repo)          # nothing is taken from the process environment


def test_mismatched_project_ids_are_refused(repo):
    env = staging_env(repo, STAGING_PROJECT_REF=OTHER_REF)
    assert "different project" in refused(t.load_staging, env, repo)
    env = staging_env(repo, STAGING_SUPABASE_URL=f"https://{OTHER_REF}.supabase.co")
    assert "different project" in refused(t.load_staging, env, repo)


def test_production_identifiers_are_refused(repo):
    env = staging_env(repo, STAGING_PROJECT_REF=PROD_REF, STAGING_DATABASE_URL=PROD_DSN,
                      STAGING_SUPABASE_URL=f"https://{PROD_REF}.supabase.co")
    assert "production" in refused(t.load_staging, env, repo)
    direct = f"postgresql://postgres:{PROD_PW}@db.{PROD_REF}.supabase.co:5432/postgres"
    env = staging_env(repo, STAGING_PROJECT_REF=PROD_REF, STAGING_DATABASE_URL=direct, STAGING_SUPABASE_URL="")
    assert "production" in refused(t.load_staging, env, repo)


def test_production_ref_from_the_env_files_is_denied_even_if_the_list_forgot_it(repo):
    write(repo / t.DENYLIST_FILE, json.dumps({"project_refs": [OTHER_REF]}))    # owner's list lacks the live ref
    env = staging_env(repo, STAGING_PROJECT_REF=PROD_REF, STAGING_DATABASE_URL=PROD_DSN, STAGING_SUPABASE_URL="")
    assert "production" in refused(t.load_staging, env, repo)


def test_staging_file_with_production_names_is_ambiguous(repo):
    env = write(repo / "private/internpilot2/staging/staging.env",
                f"STAGING_PROJECT_REF={STAG_REF}\nSTAGING_DATABASE_URL={STAG_DSN}\nSUPABASE_DATABASE_URL={PROD_DSN}\n")
    assert "production setting names" in refused(t.load_staging, env, repo)


def test_production_env_file_cannot_be_the_staging_file(repo):
    refused(t.load_staging, repo / "agents/.env", repo)
    refused(t.load_staging, repo / "apps/web/.env.local", repo)
    outside = write(repo / "scripts/staging.env", f"STAGING_PROJECT_REF={STAG_REF}\nSTAGING_DATABASE_URL={STAG_DSN}\n")
    assert "under private/" in refused(t.load_staging, outside, repo)


def test_local_or_unknown_hosts_are_not_staging(repo):
    env = staging_env(repo, STAGING_DATABASE_URL="host=127.0.0.1 port=5432 dbname=x user=postgres")
    assert "must be a Supabase project" in refused(t.load_staging, env, repo)
    env = staging_env(repo, STAGING_DATABASE_URL="postgresql://u:p@db.example.com:5432/postgres")
    assert "must be a Supabase project" in refused(t.load_staging, env, repo)


def test_missing_or_invalid_denylist_is_refused(repo):
    (repo / t.DENYLIST_FILE).unlink()
    assert "denylist is missing" in refused(t.load_staging, repo / "private/internpilot2/staging/staging.env", repo)
    write(repo / t.DENYLIST_FILE, json.dumps({"project_refs": ["not a ref"]}))
    refused(t.load_staging, repo / "private/internpilot2/staging/staging.env", repo)
    write(repo / t.DENYLIST_FILE, "{not json")
    refused(t.load_staging, repo / "private/internpilot2/staging/staging.env", repo)


def test_denylist_can_be_created_from_the_production_env_files_without_overwriting(repo):
    (repo / t.DENYLIST_FILE).unlink()
    path, n = t.write_denylist_from_env(repo)
    data = json.loads(path.read_text())
    assert n >= 1 and PROD_REF in data["project_refs"]
    assert PROD_PW not in path.read_text() and "sb_secret" not in path.read_text()
    refused(t.write_denylist_from_env, repo)        # never overwrites


# ---- approval and unauthorized target changes ------------------------------------------------------------------------
def test_unapproved_target_is_refused(repo):
    assert "not approved" in refused(t.resolve_staging, repo / "private/internpilot2/staging/staging.env", repo, expect_ref=STAG_REF)


def test_approval_binds_the_target_and_any_change_is_refused(repo):
    env = repo / "private/internpilot2/staging/staging.env"
    target = t.load_staging(env, repo)
    refused(t.write_approval, target, repo, confirm_ref=OTHER_REF)              # typing the wrong ref approves nothing
    t.write_approval(target, repo, confirm_ref=STAG_REF)
    assert t.resolve_staging(env, repo, expect_ref=STAG_REF).project_ref == STAG_REF
    other_dsn = f"postgresql://postgres.{OTHER_REF}:x-Other-Pw@aws-0-ap-southeast-1.pooler.supabase.com:5432/postgres?sslmode=verify-full"
    staging_env(repo, STAGING_PROJECT_REF=OTHER_REF, STAGING_DATABASE_URL=other_dsn, STAGING_SUPABASE_URL=f"https://{OTHER_REF}.supabase.co")
    assert "changed since the owner approved" in refused(t.resolve_staging, env, repo, expect_ref=OTHER_REF)
    other = t.load_staging(env, repo)
    refused(t.write_approval, other, repo, confirm_ref=OTHER_REF)              # another approval exists: needs --replace
    t.write_approval(other, repo, confirm_ref=OTHER_REF, replace=True)
    assert t.resolve_staging(env, repo, expect_ref=OTHER_REF).project_ref == OTHER_REF


def test_host_or_user_change_is_an_unauthorized_target_change(repo):
    env = repo / "private/internpilot2/staging/staging.env"
    t.write_approval(t.load_staging(env, repo), repo, confirm_ref=STAG_REF)
    for changed in (STAG_DSN.replace("aws-0-", "aws-1-"), STAG_DSN.replace(f"postgres.{STAG_REF}", f"readonly.{STAG_REF}")):
        staging_env(repo, STAGING_DATABASE_URL=changed)
        assert "changed since the owner approved" in refused(t.resolve_staging, env, repo, expect_ref=STAG_REF)


# ---- G-B: explicit, encrypted, named every time ------------------------------------------------------------------------
@pytest.mark.parametrize(("dsn", "why"), [
    (STAG_DSN.replace("?sslmode=verify-full", ""), "sslmode=verify-full"),               # libpq default prefer: plaintext fallback
    (STAG_DSN.replace("sslmode=verify-full", "sslmode=prefer"), "sslmode=verify-full"),
    (STAG_DSN.replace("sslmode=verify-full", "sslmode=disable"), "sslmode=verify-full"),
    (STAG_DSN.replace("sslmode=verify-full", "sslmode=require"), "sslmode=verify-full"),  # encrypted, server not verified
    (STAG_DSN.replace("sslmode=verify-full", "sslmode=verify-ca"), "sslmode=verify-full"),  # host name not verified
    (STAG_DSN + "&sslrootcert=/tmp/other.crt", "sslrootcert"),                            # no second, weaker trust anchor
    (STAG_DSN + "&gssencmode=prefer", "gssencmode"),
    (STAG_DSN + "&sslnegotiation=direct", "sslnegotiation"),
    (STAG_DSN.replace(":5432/", ":6543/"), "port 5432"),                                 # transaction pooler
    (STAG_DSN.replace(":5432/", "/"), "port"),                                           # no port: libpq/PGPORT default
    (STAG_DSN.replace("/postgres?", "?"), "dbname"),                                     # no database: PGDATABASE default
])
def test_staging_connection_string_must_be_explicit_and_encrypted(repo, dsn, why, monkeypatch):
    monkeypatch.setenv("PGPORT", "6543")
    monkeypatch.setenv("PGDATABASE", "other")
    staging_env(repo, STAGING_DATABASE_URL=dsn)
    assert why in refused(t.load_staging, repo / "private/internpilot2/staging/staging.env", repo)


def test_every_connecting_command_must_name_the_project(repo):
    env = repo / "private/internpilot2/staging/staging.env"
    t.write_approval(t.load_staging(env, repo), repo, confirm_ref=STAG_REF)
    for missing in (None, "", "   "):
        assert "--expect-ref" in refused(t.resolve_staging, env, repo, expect_ref=missing)
    assert "different project" in refused(t.resolve_staging, env, repo, expect_ref=OTHER_REF)
    assert t.resolve_staging(env, repo, expect_ref=STAG_REF.upper()).project_ref == STAG_REF
    with pytest.raises(TypeError):
        t.resolve_staging(env, repo)   # type: ignore[call-arg]   # the keyword is mandatory: no call site can forget it


@pytest.mark.parametrize("placeholder", ["REPLACE_WITH_STAGING_DB_PASSWORD", "[YOUR-PASSWORD]", "[YOUR-DATABASE-PASSWORD]"])
def test_placeholder_password_allows_check_and_approval_but_blocks_connections(repo, placeholder):
    dsn = STAG_DSN.replace(STAG_PW, placeholder)
    env = staging_env(repo, STAGING_DATABASE_URL=dsn)
    target = t.load_staging(env, repo)                                # the template is a valid configuration
    assert t.password_state(target.dsn) == "placeholder"
    t.write_approval(target, repo, confirm_ref=STAG_REF)              # identity only: the password is not part of it
    assert "placeholder" in refused(t.resolve_staging, env, repo, expect_ref=STAG_REF)
    staging_env(repo, STAGING_DATABASE_URL=STAG_DSN.replace(f":{STAG_PW}@", "@"))
    assert "missing" in refused(t.resolve_staging, env, repo, expect_ref=STAG_REF)
    staging_env(repo)
    assert t.password_state(t.resolve_staging(env, repo, expect_ref=STAG_REF).dsn) == "set"


def test_cli_environment_carries_no_credentials_or_redirects(monkeypatch):
    for k, v in {"SUPABASE_ACCESS_TOKEN": "sbp_fake", "SUPABASE_DB_PASSWORD": PROD_PW, "PGPASSWORD": PROD_PW,
                 "PGHOST": "db.example.com", "PGSERVICE": "prod", "DATABASE_URL": PROD_DSN,
                 "NEXT_PUBLIC_SUPABASE_URL": f"https://{PROD_REF}.supabase.co", "INTERNPILOT_HOSTED_DSN": PROD_DSN}.items():
        monkeypatch.setenv(k, v)
    env = t.supabase_cli_env()
    assert env["npm_config_yes"] == "true" and env.get("PATH")
    assert not [k for k in env if k.startswith(("SUPABASE_", "PG", "NEXT_PUBLIC_SUPABASE_", "INTERNPILOT_")) or k == "DATABASE_URL"]
    assert PROD_PW not in repr(env)


class _Info:
    def __init__(self, host, port, user, dbname):
        self.host, self.port, self.user, self.dbname = host, port, user, dbname


class _Conn:
    def __init__(self, info, tls=True):
        self.info, self.pgconn = info, type("PG", (), {"ssl_in_use": tls})()


def test_open_connection_must_be_the_approved_endpoint_over_tls(repo):
    target = t.load_staging(repo / "private/internpilot2/staging/staging.env", repo)
    ok = _Info("aws-0-ap-southeast-1.pooler.supabase.com", 5432, f"postgres.{STAG_REF}", "postgres")
    t.assert_connected_as(_Conn(ok), target)
    for info, why in ((_Info("aws-0-ap-southeast-2.pooler.supabase.com", 5432, f"postgres.{STAG_REF}", "postgres"), "host"),
                      (_Info("aws-0-ap-southeast-1.pooler.supabase.com", 6543, f"postgres.{STAG_REF}", "postgres"), "port"),
                      (_Info("aws-0-ap-southeast-1.pooler.supabase.com", 5432, f"postgres.{PROD_REF}", "postgres"), "user"),
                      (_Info("127.0.0.1", 5432, "postgres", "postgres"), "host")):
        assert why in refused(t.assert_connected_as, _Conn(info), target)
    assert "not encrypted" in refused(t.assert_connected_as, _Conn(ok, tls=False), target)


def test_repo_root_must_be_a_checkout_that_ignores_private(tmp_path):
    import subprocess

    assert "not an InternPilot repository" in refused(t.checked_repo_root, tmp_path)
    (tmp_path / "agents").mkdir()
    (tmp_path / "supabase" / "migrations").mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    assert "not git-ignored" in refused(t.checked_repo_root, tmp_path)
    write(tmp_path / ".gitignore", "private/\n")
    assert t.checked_repo_root(str(tmp_path)) == tmp_path.resolve()


# ---- secrets ---------------------------------------------------------------------------------------------------------
def test_scrub_removes_every_form_of_the_password():
    raw = "p@ss#w/rd"
    dsn = f"postgresql://postgres.{STAG_REF}:{raw}@aws-0-ap-southeast-1.pooler.supabase.com:5432/postgres"
    enc = t.encode_db_url(dsn)
    text = f"error {enc} raw={raw} encoded={enc.split(':')[2].split('@')[0]}"
    out = t.scrub(text, t.dsn_secrets(enc))
    assert raw not in out and "p%40ss" not in out and "<redacted>" in out


# ---- pinned CLI ------------------------------------------------------------------------------------------------------
def test_supabase_cli_is_pinned_and_never_latest(monkeypatch):
    assert t.SUPABASE_CLI == "supabase@2.122.0"
    monkeypatch.setenv("SUPABASE_ACCESS_TOKEN", "sbp_fake")
    env = t.supabase_cli_env()
    assert env["npm_config_yes"] == "true" and "SUPABASE_ACCESS_TOKEN" not in env


def _load_script(name: str):
    spec = importlib.util.spec_from_file_location(name, REPO / "scripts" / f"{name}.py")
    assert spec and spec.loader
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m


def test_staging_push_command_is_pinned_scoped_and_never_destructive(monkeypatch, tmp_path):
    sv = _load_script("staging_validate")
    seen: list[list[str]] = []
    passwords: list[str | None] = []
    monkeypatch.setattr(sv, "run_cli", lambda args, password=None: (seen.append(args), passwords.append(password), (0, ""))[2])
    sv.push(STAG_DSN, tmp_path, dry_run=True)
    sv.push(STAG_DSN, tmp_path, dry_run=False)
    assert seen[0][:2] == ["db", "push"] and "--dry-run" in seen[0] and "--yes" not in seen[0]
    assert "--yes" in seen[1] and seen[1][seen[1].index("--workdir") + 1] == str(tmp_path)
    assert not {"reset", "repair", "--include-all", "--force", "-f"} & set(seen[0] + seen[1])
    # the password reaches the CLI only through PGPASSWORD (process arguments are visible to other local processes)
    assert passwords == [STAG_PW, STAG_PW] and all(STAG_PW not in a for a in seen[0] + seen[1])
    url = seen[0][seen[0].index("--db-url") + 1]
    assert url.startswith(f"postgresql://postgres.{STAG_REF}@aws-0-ap-southeast-1.pooler.supabase.com:5432/postgres?")
    assert "sslmode=verify-full" in url
    monkeypatch.delenv("INTERNPILOT_SUPABASE_CLI", raising=False)
    assert sv.cli_base() == ["npx", "supabase@2.122.0"]


# ---- entry points refuse before connecting ----------------------------------------------------------------------------
def test_staging_validator_refuses_missing_ambiguous_and_non_local_targets(capsys, tmp_path):
    sv = _load_script("staging_validate")
    assert sv.main(["--phase", "connect"]) == 2
    assert sv.main(["--phase", "connect", "--local-dsn", "host=127.0.0.1 dbname=x", "--staging-env", "x.env"]) == 2
    assert sv.main(["--phase", "baseline", "--local-dsn", PROD_DSN, "--execute-baseline"]) == 2
    assert sv.main(["--phase", "connect", "--local-dsn", "host=127.0.0.1 dbname=x", "--expect-ref", STAG_REF]) == 2
    assert sv.main(["--phase", "connect", "--local-dsn", "host=127.0.0.1 dbname=x", "--repo-root", str(tmp_path)]) == 2
    out = capsys.readouterr().out
    assert out.count("REFUSED") == 5 and PROD_PW not in out


def test_staging_validator_needs_the_typed_ref_before_connecting(repo, capsys, monkeypatch):
    sv = _load_script("staging_validate")
    env = repo / "private/internpilot2/staging/staging.env"
    t.write_approval(t.load_staging(env, repo), repo, confirm_ref=STAG_REF)
    monkeypatch.setattr(sv, "ROOT", repo)
    monkeypatch.setattr(sv.psycopg, "connect", lambda *a, **k: (_ for _ in ()).throw(AssertionError("must not connect")))
    assert sv.main(["--phase", "connect", "--staging-env", str(env)]) == 2
    assert sv.main(["--phase", "connect", "--staging-env", str(env), "--expect-ref", OTHER_REF]) == 2
    out = capsys.readouterr().out
    assert out.count("REFUSED") == 2 and "--expect-ref" in out and STAG_PW not in out


def test_staging_validator_refuses_the_production_env_file(capsys):
    sv = _load_script("staging_validate")
    assert sv.main(["--phase", "migrate-007", "--execute-007", "--staging-env", str(REPO / "agents" / ".env")]) == 2
    assert "REFUSED" in capsys.readouterr().out


def test_hosted_check_refuses_without_an_approved_staging_target(capsys, monkeypatch, repo):
    monkeypatch.setenv("INTERNPILOT_STAGING_ENV", str(repo / "private/internpilot2/staging/staging.env"))
    hc = _load_script("hosted_check")
    assert hc.main([]) == 2                       # an environment variable alone never selects the target (G-B)
    assert hc.main(["--staging-env", str(REPO / "apps" / "web" / ".env.local")]) == 2
    out = capsys.readouterr().out
    assert out.count("REFUSED") == 2 and "no staging env file" in out


def test_replay_refuses_unsafe_targets_and_real_data_for_staging(repo, capsys, tmp_path):
    rp = _load_script("v2_db_replay")
    state = write(tmp_path / "synthetic" / "state.json", json.dumps({"store_version": "1.0"})).parent
    real = write(repo / "private/internpilot2/run/state.json", json.dumps({"store_version": "1.0"})).parent
    assert rp.main(["--state-dir", str(state)], root=repo) == 2                                                    # no target
    assert rp.main(["--state-dir", str(state), "--local-dsn", "host=localhost hostaddr=203.0.113.9 dbname=x"], root=repo) == 2
    assert rp.main(["--state-dir", str(state), "--local-dsn", PROD_DSN], root=repo) == 2
    env = repo / "private/internpilot2/staging/staging.env"
    assert rp.main(["--state-dir", str(real), "--staging-env", str(env)], root=repo) == 2                       # real data
    assert rp.main(["--state-dir", str(state), "--staging-env", str(env)], root=repo) == 2                      # no --expect-ref
    assert rp.main(["--state-dir", str(state), "--staging-env", str(env), "--expect-ref", STAG_REF], root=repo) == 2  # not approved
    out = capsys.readouterr().out
    assert out.count("REFUSED") == 6 and "real data" in out and "not approved" in out and STAG_PW not in out and PROD_PW not in out


def test_owner_commands(repo, capsys):
    st = _load_script("staging_target")
    env = str(repo / "private/internpilot2/staging/staging.env")
    assert st.main(["check", "--staging-env", env], root=repo) == 3                  # configured but not approved
    assert st.main(["approve", "--staging-env", env, "--confirm-ref", OTHER_REF], root=repo) == 2
    assert st.main(["approve", "--staging-env", env, "--confirm-ref", STAG_REF], root=repo) == 0
    assert st.main(["check", "--staging-env", env, "--need-api"], root=repo) == 0
    staging_env(repo, STAGING_DATABASE_URL=STAG_DSN.replace(STAG_PW, "REPLACE_WITH_STAGING_DB_PASSWORD"))
    assert st.main(["check", "--staging-env", env], root=repo) == 3                  # approved, password not filled in
    out = capsys.readouterr().out
    assert STAG_PW not in out and STAG_SECRET not in out and STAG_REF not in out and STAG_PUB not in out
    assert "database password:  set" in out and "database password:  placeholder" in out and "sslmode=verify-full" in out
    assert "CA certificate:     private/internpilot2/staging/supabase-ca.crt (ok, sha256" in out


def test_pytest_hosted_mode_requires_the_typed_ref(repo, monkeypatch):
    spec = importlib.util.spec_from_file_location("internpilot_root_conftest", REPO / "agents" / "tests" / "conftest.py")
    assert spec and spec.loader
    conf = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(conf)
    env = repo / "private/internpilot2/staging/staging.env"
    t.write_approval(t.load_staging(env, repo), repo, confirm_ref=STAG_REF)
    monkeypatch.setattr(conf, "_REPO", repo)
    monkeypatch.setenv("INTERNPILOT_STAGING_ENV", str(env))
    monkeypatch.delenv("INTERNPILOT_HOSTED_DSN", raising=False)
    for ref in (None, OTHER_REF):
        if ref is None:
            monkeypatch.delenv("INTERNPILOT_STAGING_REF", raising=False)
        else:
            monkeypatch.setenv("INTERNPILOT_STAGING_REF", ref)
        with pytest.raises(pytest.exit.Exception) as e:
            conf.resolve_hosted_target()
        assert e.value.returncode == 4 and "REFUSED" in str(e.value.msg)
    monkeypatch.setenv("INTERNPILOT_STAGING_REF", STAG_REF)
    # G-D: hosted-mode tests run DDL inside rolled-back transactions; the owner's approval is stated for each run
    for word in (None, "yes", "1"):
        if word is None:
            monkeypatch.delenv(conf.ROLLED_BACK_DDL_VAR, raising=False)
        else:
            monkeypatch.setenv(conf.ROLLED_BACK_DDL_VAR, word)
        with pytest.raises(pytest.exit.Exception) as e:
            conf.resolve_hosted_target()
        assert e.value.returncode == 4 and "rolled-back" in str(e.value.msg)
    monkeypatch.setenv(conf.ROLLED_BACK_DDL_VAR, conf.ROLLED_BACK_DDL_APPROVED)
    assert conf.resolve_hosted_target().project_ref == STAG_REF


def test_pytest_hosted_mode_refuses_before_any_test_runs(tmp_path):
    import subprocess

    base = {"PATH": "/usr/bin:/bin", "PYTHONPATH": str(REPO / "agents" / "src"), "HOME": str(tmp_path)}
    cmd = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-o", "addopts=", "--co", "tests/test_p44_targets.py"]
    for extra in ({"INTERNPILOT_HOSTED_DSN": PROD_DSN},                                   # bare DSN: always refused
                  {"INTERNPILOT_STAGING_ENV": str(REPO / "agents" / ".env")},             # production file as staging
                  {"INTERNPILOT_STAGING_ENV": str(tmp_path / "missing.env")}):
        r = subprocess.run(cmd, cwd=REPO / "agents", env=base | extra, capture_output=True, text=True, timeout=120, check=False)
        assert r.returncode == 4, r.stdout[-400:] + r.stderr[-400:]
        assert "REFUSED" in r.stdout + r.stderr and PROD_PW not in r.stdout + r.stderr


# ---- G-B: certificate verification (verify-full against the owner's CA file) -------------------------------------------
def test_connection_string_used_carries_the_absolute_ca_and_only_tls(repo):
    target = t.load_staging(repo / "private/internpilot2/staging/staging.env", repo)
    from psycopg.conninfo import conninfo_to_dict

    d = conninfo_to_dict(target.dsn)
    assert d["sslmode"] == "verify-full" and d["sslrootcert"] == str((repo / CA_REL).resolve())
    assert d["gssencmode"] == "disable" and d["password"] == STAG_PW and t.identify(target.dsn) == target.identity
    assert target.ca_state == "ok" and target.ca_certs == 1 and len(target.ca_sha256 or "") == 64
    kv = t.with_tls("host=aws-0-ap-southeast-1.pooler.supabase.com port=5432 user=postgres.x dbname=postgres "
                    "sslmode=verify-full", repo / "private/dir with space/ca.crt")
    assert conninfo_to_dict(kv)["sslrootcert"] == str(repo / "private/dir with space/ca.crt")


def test_missing_or_invalid_ca_blocks_approval_and_connections_but_not_check(repo, capsys):
    env = repo / "private/internpilot2/staging/staging.env"
    (repo / CA_REL).unlink()
    target = t.load_staging(env, repo)
    assert target.ca_state == "missing"
    assert "CA certificate is missing" in refused(t.write_approval, target, repo, confirm_ref=STAG_REF)
    st = _load_script("staging_target")
    assert st.main(["check", "--staging-env", str(env)], root=repo) == 3
    assert "STAGING_SSLROOTCERT" in capsys.readouterr().out
    for bad in ("not a certificate", FAKE_CA + "-----BEGIN PRIVATE KEY-----\nx\n-----END PRIVATE KEY-----\n", FAKE_CA * 2000):
        write(repo / CA_REL, bad)
        assert t.load_staging(env, repo).ca_state == "invalid"
    write(repo / CA_REL, FAKE_CA)
    t.write_approval(t.load_staging(env, repo), repo, confirm_ref=STAG_REF)
    (repo / CA_REL).unlink()
    assert "CA certificate" in refused(t.resolve_staging, env, repo, expect_ref=STAG_REF)


def test_ca_file_must_stay_private(repo):
    write(repo / "docs/ca.crt", FAKE_CA)
    staging_env(repo, STAGING_SSLROOTCERT="docs/ca.crt")
    assert "under private/" in refused(t.load_staging, repo / "private/internpilot2/staging/staging.env", repo)


def test_swapping_the_ca_certificate_after_approval_is_an_unauthorized_change(repo):
    env = repo / "private/internpilot2/staging/staging.env"
    t.write_approval(t.load_staging(env, repo), repo, confirm_ref=STAG_REF)
    write(repo / CA_REL, FAKE_CA.replace("ForTestsOnly", "SomebodyElse"))
    assert "ca_sha256" in refused(t.resolve_staging, env, repo, expect_ref=STAG_REF)


def test_preconnect_checks_show_what_will_be_contacted_without_secrets(repo):
    env = repo / "private/internpilot2/staging/staging.env"
    target = t.load_staging(env, repo)
    assert not all(ok for _, ok, _ in t.preconnect_checks(target, repo))            # not approved yet
    t.write_approval(target, repo, confirm_ref=STAG_REF)
    checks = t.preconnect_checks(t.resolve_staging(env, repo, expect_ref=STAG_REF), repo)
    assert len(checks) == 6 and all(ok for _, ok, _ in checks), checks
    text = repr(checks)
    assert STAG_PW not in text and STAG_REF not in text and "region ap-southeast-1" in text and "verify-full" in text


def test_a_failed_certificate_check_fails_closed_without_retry_or_downgrade(repo, capsys, monkeypatch):
    import psycopg

    sv = _load_script("staging_validate")
    env = repo / "private/internpilot2/staging/staging.env"
    t.write_approval(t.load_staging(env, repo), repo, confirm_ref=STAG_REF)
    monkeypatch.setattr(sv, "ROOT", repo)
    calls: list[str] = []

    def fake_connect(dsn, **_kw):
        calls.append(dsn)
        raise psycopg.OperationalError("connection failed: SSL error: certificate verify failed")

    monkeypatch.setattr(sv.psycopg, "connect", fake_connect)
    rc = sv.main(["--phase", "connect", "--staging-env", str(env), "--expect-ref", STAG_REF,
                  "--evidence-dir", str(repo / "private/ev")])
    out = capsys.readouterr().out
    assert rc == 1 and len(calls) == 1                                           # one attempt, no retry
    from psycopg.conninfo import conninfo_to_dict

    d = conninfo_to_dict(calls[0])
    assert d["sslmode"] == "verify-full" and d["sslrootcert"].endswith("supabase-ca.crt") and d["gssencmode"] == "disable"
    assert "pre-connection target verification" in out and out.count("[PASS]") == 6
    assert "[FAIL] database connection and statements" in out and "certificate verify failed" in out
    assert STAG_PW not in out and STAG_REF not in out


# ---- G-C2: what the baseline pushes and how the CLI connects ------------------------------------------------------------
def test_the_push_folder_is_exactly_the_six_pinned_migrations(tmp_path):
    sv = _load_script("staging_validate")
    from internpilot import dbcheck

    work = sv.staged_project()
    try:
        checks, listing = sv.staged_set_checks(work)
        assert [ok for _, ok, _ in checks] == [True, True] and len(listing) == 6
        assert all(dbcheck.APPLIED_MIGRATION_SHA256[Path(f).name] == h for f, h in listing)
        assert not any(n in " ".join(f for f, _ in listing) for n in ("_007_", "_008_", "_009_"))
        (work / "supabase" / "seed.sql").write_text("select 1;\n")                         # a stray file
        assert sv.staged_set_checks(work)[0][0][1] is False
        (work / "supabase" / "seed.sql").unlink()
        f = work / "supabase" / "migrations" / dbcheck.APPLIED_MIGRATIONS[2]
        f.write_text(f.read_text() + "\n-- changed\n")                                       # changed content
        assert sv.staged_set_checks(work)[0][1][1] is False
    finally:
        import shutil

        shutil.rmtree(work, ignore_errors=True)


def test_the_pinned_hashes_are_the_files_in_the_repository():
    from internpilot import dbcheck

    assert list(dbcheck.APPLIED_MIGRATION_SHA256) == list(dbcheck.APPLIED_MIGRATIONS)
    for name, h in dbcheck.APPLIED_MIGRATION_SHA256.items():
        assert dbcheck.sha256_file(dbcheck.MIGRATIONS_DIR / name) == h, name


def test_the_cli_url_keeps_verify_full_the_ca_and_the_approved_endpoint_without_the_password(repo):
    sv = _load_script("staging_validate")
    target = t.load_staging(repo / "private/internpilot2/staging/staging.env", repo)
    checks = sv.cli_url_checks(target)
    assert [ok for _, ok, _ in checks] == [True, True]
    url, password = sv.cli_db_url(target.dsn)
    assert password == STAG_PW and STAG_PW not in url and "sslmode=verify-full" in url and "sslrootcert=" in url


def test_the_baseline_needs_the_committed_bootstrap_evidence(tmp_path):
    sv = _load_script("staging_validate")
    fp = "7" * 64
    assert sv.recorded_bootstrap_evidence(tmp_path, fp)[0] is None
    (tmp_path / "bootstrap-marker_20261120T000000Z.json").write_text(json.dumps(
        {"execute": False, "committed": False, "failed": 0, "server_fingerprint": fp}))                  # a dry run
    assert sv.recorded_bootstrap_evidence(tmp_path, fp)[0] is None
    (tmp_path / "bootstrap-marker_20261120T000001Z.json").write_text(json.dumps(
        {"execute": True, "committed": True, "failed": 0, "server_fingerprint": fp, "bootstrap_id": "b-1"}))
    rec, name = sv.recorded_bootstrap_evidence(tmp_path, fp)
    assert rec["bootstrap_id"] == "b-1" and name.endswith("000001Z.json")
    assert sv.recorded_bootstrap_evidence(tmp_path, "8" * 64)[0] is None                             # other server
