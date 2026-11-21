#!/usr/bin/env python3
"""P4.4 staging validator: migrations 001-006 and proposal 007 on the owner's DISPOSABLE Supabase project only.

    python3 scripts/staging_validate.py --staging-env private/internpilot2/staging/staging.env --expect-ref <ref> --phase connect
    ... --phase bootstrap-marker --expect-server-fingerprint <sha256>          # dry run (READ ONLY): identity + emptiness
    ... --phase bootstrap-marker --expect-server-fingerprint <sha256> --execute-bootstrap
                                                 # only on the owner's instruction "EXECUTE STAGING BOOTSTRAP"
    ... --phase rollback-marker --expect-server-fingerprint <sha256> --bootstrap-id <uuid> [--execute-rollback]
    ... --phase baseline --expect-server-fingerprint <sha256>                  # dry run: pending must be exactly 001-006
    ... --phase baseline --expect-server-fingerprint <sha256> --execute-baseline
                                                 # only on the owner's instruction "EXECUTE STAGING BASELINE"
    ... --phase baseline --expect-server-fingerprint <sha256> --resume-baseline [--execute-baseline]
                                                 # after a push that stopped part-way: finish exactly the remaining files
    ... --phase preflight-007
    ... --phase migrate-007                      # dry run: pending list must be exactly 007
    ... --phase migrate-007 --execute-007        # only on the owner's instruction "EXECUTE 007 ON STAGING"
    ... --phase validate-007
    ... --phase rehearse-rollback-007 [--execute-rehearsal]

Offline rehearsal (P4.4 G-A): `--local-dsn "host=127.0.0.1 port=<p> user=postgres dbname=<db>"` instead of
--staging-env runs the same phases against a throwaway PostgreSQL on this machine (Supabase stub schemas applied).

`--phase connect` is strictly read-only (P4.4 G-B): one READ ONLY transaction, rolled back; it records the server's
identity, compares a catalogue snapshot before and after, and confirms no transaction id was ever assigned. Run from an
exported copy of the branch with `--repo-root <checkout>`, so the private files stay in the checkout's private/.

Safety (internpilot.targets): the target comes only from --staging-env (STAGING_* names, owner-approved, not on the
production denylist) or --local-dsn (this machine only, confirmed on the connection). The production env files are
never read for credentials. Before any write the database must prove what it is: empty before the baseline, carrying
the staging marker after it. The Supabase CLI is pinned. 007 is staged in a temporary project folder; supabase/migrations
is never changed. Never `db reset`, `migration repair`, `--include-all` or a force option. Output and evidence never
contain passwords, keys or connection strings.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "agents" / "src"))

import psycopg

from internpilot import bootstrap as boot
from internpilot import dbcheck, privileges, privprobe, rehearsal, release
from internpilot.targets import (
    SUPABASE_CLI,
    SUPABASE_CLI_VERSION,
    LocalTarget,
    StagingTarget,
    TargetRefused,
    assert_connected_as,
    assert_local_connection,
    checked_repo_root,
    dsn_secrets,
    preconnect_checks,
    resolve_local,
    resolve_staging,
    scrub,
    server_fingerprint,
    staging_state,
    supabase_cli_env,
    verify_staging_connection,
)

UTC = timezone.utc  # noqa: UP017 - owner tools also run on Python 3.10
RESULTS: list[tuple[str, bool, str]] = []
LINES: list[str] = []
SECRETS: list[str] = []
LOCAL_MARKER_REF = "localrehearsal000000"   # 20 chars; marks the throwaway rehearsal database, never a real project


def say(msg: str) -> None:
    msg = scrub(msg, SECRETS)
    LINES.append(msg)
    print(msg)


def report_all(checks: list[tuple[str, bool, str]]) -> bool:
    """Print every check (no short-circuit), then decide."""
    results = [check(*c) for c in checks]
    return all(results)


def check(name: str, ok: bool, detail: str = "") -> bool:
    detail = scrub(detail, SECRETS)
    RESULTS.append((name, bool(ok), detail))
    say(f"  [{'PASS' if ok else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))
    return bool(ok)


# ---- Supabase CLI (pinned) -------------------------------------------------------------------------------------------
def cli_base() -> list[str]:
    import os

    override = os.environ.get("INTERNPILOT_SUPABASE_CLI")   # a locally installed binary of the SAME pinned version
    return [override] if override else ["npx", SUPABASE_CLI]


def run_cli(args: list[str], password: str | None = None) -> tuple[int, str]:
    env = supabase_cli_env()                     # drops every SUPABASE_*, PG*, INTERNPILOT_* and DATABASE_URL variable
    if password:
        env["PGPASSWORD"] = password             # the one variable added back: the password, never on the command line
    try:
        r = subprocess.run(cli_base() + args, capture_output=True, text=True, timeout=900, check=False,
                           stdin=subprocess.DEVNULL, env=env)
    except FileNotFoundError as e:
        return 127, str(e)
    return r.returncode, scrub((r.stdout or "") + (r.stderr or ""), SECRETS)


def cli_version_ok() -> bool:
    code, out = run_cli(["--version"])
    found = re.findall(r"\b\d+\.\d+\.\d+\b", out)
    return check(f"Supabase CLI is the pinned {SUPABASE_CLI_VERSION}", code == 0 and SUPABASE_CLI_VERSION in found, f"exit {code} reported {found[:1]}")


def cli_db_url(dsn: str) -> tuple[str, str | None]:
    """The --db-url for the CLI without the password (process arguments are visible to every local process) and the
    password itself, which reaches the CLI only through PGPASSWORD in its environment (G-C0 rehearsal: the pinned CLI
    reads it when the URL has none). Every other parameter, including sslmode=verify-full and sslrootcert, is kept."""
    from psycopg.conninfo import conninfo_to_dict

    parts = {k: str(v) for k, v in conninfo_to_dict(dsn).items() if v is not None}
    password = parts.pop("password", None)
    user = urllib.parse.quote(parts.pop("user", ""), safe="")
    host, port, dbname = parts.pop("host", ""), parts.pop("port", ""), parts.pop("dbname", "")
    netloc = (f"{user}@" if user else "") + host + (f":{port}" if port else "")
    query = urllib.parse.urlencode(sorted(parts.items()), safe="/")
    return f"postgresql://{netloc}/{urllib.parse.quote(dbname, safe='')}" + (f"?{query}" if query else ""), password


def push(dsn: str, workdir: Path, *, dry_run: bool) -> tuple[int, str]:
    url, password = cli_db_url(dsn)
    args = ["db", "push", "--db-url", url, "--workdir", str(workdir)]
    args.append("--dry-run" if dry_run else "--yes")
    forbidden = {"reset", "repair", "--include-all", "--include-roles", "--include-seed", "--force", "-f"}
    assert not forbidden & set(args)
    assert not password or all(password not in a for a in args), "the password must never be a process argument"
    return run_cli(args, password)


def parse_pending(out: str) -> list[str]:
    names: list[str] = []
    for line in out.splitlines():
        m = re.match(r"^\s*[•*-]\s*(\d{14}_[A-Za-z0-9_.-]+\.sql)\s*$", line)
        if m:
            names.append(m.group(1))
    return names


def staged_project(with_007: bool) -> Path:
    """A temporary Supabase project folder holding byte-identical copies of the applied migrations (and 007)."""
    tmp = Path(tempfile.mkdtemp(prefix="internpilot-staging-"))
    mig = tmp / "supabase" / "migrations"
    mig.mkdir(parents=True)
    for name in dbcheck.APPLIED_MIGRATIONS:
        shutil.copyfile(dbcheck.MIGRATIONS_DIR / name, mig / name)
        if dbcheck.sha256_file(mig / name) != dbcheck.sha256_file(dbcheck.MIGRATIONS_DIR / name):
            raise RuntimeError(f"staged copy of {name} differs")
    if with_007:
        shutil.copyfile(dbcheck.PROPOSAL_007, mig / dbcheck.STAGED_007_NAME)
    return tmp


# ---- evidence --------------------------------------------------------------------------------------------------------
class Evidence:
    def __init__(self, root: Path, phase: str):
        self.dir = root
        self.dir.mkdir(parents=True, exist_ok=True)
        self.phase = phase
        self.data: dict[str, Any] = {"phase": phase, "started_at": datetime.now(UTC).isoformat(timespec="seconds"),
                                     "cli": SUPABASE_CLI}

    def save_json(self, name: str, obj: Any) -> Path:
        p = self.dir / name
        p.write_text(scrub(json.dumps(obj, indent=1, default=str), SECRETS) + "\n", encoding="utf-8")
        return p

    def load_json(self, name: str) -> Any:
        p = self.dir / name
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None

    def finish(self) -> Path:
        self.data["results"] = [{"check": n, "ok": ok, "detail": d} for n, ok, d in RESULTS]
        self.data["passed"] = sum(1 for _, ok, _ in RESULTS if ok)
        self.data["failed"] = sum(1 for _, ok, _ in RESULTS if not ok)
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        name, n = f"{self.phase}_{stamp}.json", 1
        while (self.dir / name).exists():                    # two runs in the same second never overwrite evidence
            n += 1
            name = f"{self.phase}_{stamp}_{n}.json"
        return self.save_json(name, self.data)


def _as_lists(snap: Any) -> Any:
    return json.loads(json.dumps(snap, default=str))


# ---- target ----------------------------------------------------------------------------------------------------------
def resolve_target(a: argparse.Namespace, root: Path = ROOT) -> LocalTarget | StagingTarget:
    if a.staging_env and a.local_dsn:
        raise TargetRefused("give either --staging-env or --local-dsn, not both (ambiguous target)")
    if a.staging_env:
        t = resolve_staging(a.staging_env, root, expect_ref=a.expect_ref)
        SECRETS.extend(t.secrets())
        return t
    if a.expect_ref:
        raise TargetRefused("--expect-ref belongs to --staging-env (the hosted staging project), not to a local rehearsal")
    if a.local_dsn:
        SECRETS.extend(dsn_secrets(a.local_dsn))
        return resolve_local(a.local_dsn)
    raise TargetRefused("no target: pass --staging-env <file> (disposable project) or --local-dsn <dsn> (rehearsal)")


def verify(conn: Any, target: LocalTarget | StagingTarget, expect: str) -> None:
    if isinstance(target, LocalTarget):
        assert_local_connection(conn)
        state, info = staging_state(conn)
        if expect == "empty" and state != "empty":
            raise TargetRefused("the rehearsal database is not fresh (migrations or a marker already present)")
        if expect == "marked" and not (state == "marked" and info.get("marker_ref") == LOCAL_MARKER_REF
                                       and info.get("marker_fingerprint") == server_fingerprint(conn)):
            raise TargetRefused("the rehearsal database does not carry the rehearsal marker of this server")
    else:
        verify_staging_connection(conn, target, expect="empty" if expect == "empty" else "marked")


def marker_ref_of(target: LocalTarget | StagingTarget) -> str:
    return target.project_ref if isinstance(target, StagingTarget) else LOCAL_MARKER_REF


def marker_target(target: LocalTarget | StagingTarget) -> StagingTarget:
    if isinstance(target, StagingTarget):
        return target
    return StagingTarget(LOCAL_MARKER_REF, target.identity, target.dsn, Path("/dev/null"))


# ---- phases ----------------------------------------------------------------------------------------------------------
# Read-only snapshot for the connect phase: enough to show that nothing changed while the check ran.
CONNECT_SNAPSHOT_SQL = {
    "relations": "select n.nspname, c.relkind::text, count(*) from pg_class c join pg_namespace n on n.oid = c.relnamespace "
                 "where n.nspname !~ '^pg_' and n.nspname <> 'information_schema' group by 1, 2 order by 1, 2",
    "functions": "select n.nspname, count(*) from pg_proc p join pg_namespace n on n.oid = p.pronamespace "
                 "where n.nspname !~ '^pg_' and n.nspname <> 'information_schema' group by 1 order by 1",
    "roles": "select rolname, rolsuper, rolinherit, rolcreaterole, rolcreatedb, rolcanlogin, rolreplication, rolbypassrls "
             "from pg_roles order by 1",
    "extensions": "select extname, extversion from pg_extension order by 1",
    "policies": "select schemaname, tablename, policyname from pg_policies order by 1, 2, 3",
    "default_acl": "select pg_get_userbyid(defaclrole), defaclnamespace::regnamespace::text, defaclobjtype::text, "
                   "defaclacl::text from pg_default_acl order by 1, 2, 3",
    "event_triggers": "select evtname, evtevent, evtenabled::text from pg_event_trigger order by 1",
    "publications": "select pubname from pg_publication order by 1",
}
CONNECT_OPTIONAL_SQL = {
    "storage_buckets": "select id, public from storage.buckets order by 1",
    "storage_objects": "select count(*) from storage.objects",
    "auth_users": "select count(*) from auth.users",
}
API_ROLES = ("anon", "authenticated", "service_role")


def optional_rows(conn: Any, sql: str) -> Any:
    """Rows, or a note when the schema or privilege is missing. A savepoint keeps the read-only transaction usable."""
    try:
        with conn.transaction():
            return [list(r) for r in conn.execute(sql).fetchall()]
    except psycopg.Error as e:
        return {"unavailable": type(e).__name__}


def connect_snapshot(conn: Any) -> dict[str, Any]:
    snap: dict[str, Any] = {k: [list(r) for r in conn.execute(q).fetchall()] for k, q in CONNECT_SNAPSHOT_SQL.items()}
    snap.update({k: optional_rows(conn, q) for k, q in CONNECT_OPTIONAL_SQL.items()})
    return _as_lists(snap)


def public_table_defaults(default_acl: list[list[Any]]) -> dict[str, list[str]]:
    """Which API roles new tables in public are granted automatically, per creating role (Supabase's 2026 change:
    new projects no longer expose new tables to the Data API by default)."""
    out: dict[str, list[str]] = {}
    for role, nsp, objtype, acl in default_acl:
        if nsp != "public" or objtype != "r":
            continue
        grantees = {item.split("=", 1)[0]: item.split("=", 1)[1].split("/", 1)[0]
                    for item in str(acl).strip("{}").split(",") if "=" in item}
        out[str(role)] = sorted(r for r in API_ROLES if "r" in grantees.get(r, ""))
    return out


def phase_connect(conn: Any, target: LocalTarget | StagingTarget, ev: Evidence) -> None:
    staging = isinstance(target, StagingTarget)
    say(f"## connect (read-only) — {target.label()}")
    ro = conn.execute("select current_setting('transaction_read_only')").fetchone()[0]
    check("the whole check runs inside one READ ONLY transaction (rolled back at the end)", ro == "on",
          f"transaction_read_only={ro}")
    if staging:
        assert_connected_as(conn, target)   # raises before anything else is read
        check("connected to exactly the approved endpoint (host, port, user, database) over TLS: no fallback",
              True, target.label())
    else:
        assert_local_connection(conn)
        check("the server confirms it is on this machine", True, target.label())
    before = connect_snapshot(conn)
    row = conn.execute("select current_user, session_user, current_database(), current_setting('server_version_num')::int, "
                       "current_setting('server_version'), pg_is_in_recovery()").fetchone()
    cur_user, sess_user, dbname, vnum, vtext, in_recovery = row
    check("PostgreSQL 17 or later (the live project runs 17)" if staging else "PostgreSQL 16 or later",
          vnum >= (170000 if staging else 160000), str(vtext))
    want_user = (target.identity.user or "").split(".", 1)[0] if staging else None
    if staging:
        check("the server's login role is the configured user (pooler suffix removed)",
              cur_user == want_user and sess_user == want_user, f"current_user={cur_user}")
    if target.identity.dbname:
        check("the server's database is the configured database", dbname == target.identity.dbname, str(dbname))
    check("a primary server, not a read replica", in_recovery is False, f"in_recovery={in_recovery}")
    schemas = {r[0] for r in conn.execute("select nspname from pg_namespace").fetchall()}
    if staging:
        check("Supabase-managed schemas present (auth, storage, extensions): a Supabase project database",
              {"auth", "storage", "extensions"} <= schemas, "")
    state, info = staging_state(conn)
    check("the database identifies itself as empty (fresh project) or marked (this staging project)",
          state in ("empty", "marked") and (state != "marked" or info.get("marker_ref") in (getattr(target, "project_ref", None), LOCAL_MARKER_REF)),
          f"state={state} {info}")
    defaults = public_table_defaults(before["default_acl"])
    graphql = any(r[0] == "pg_graphql" for r in before["extensions"])
    sysid = optional_rows(conn, "select system_identifier::text from pg_control_system()")
    sysid_hash = (hashlib.sha256(str(sysid[0][0]).encode()).hexdigest() if isinstance(sysid, list) and sysid else None)
    say(f"  note: new public tables are granted automatically to: {defaults or 'no API role (no default grants)'}")
    say(f"  note: pg_graphql installed: {'yes' if graphql else 'no'}; extensions: {len(before['extensions'])}; "
        f"event triggers: {len(before['event_triggers'])}")
    say(f"  note: server fingerprint (SHA-256 of the system identifier): {sysid_hash or 'not readable'}")
    after = connect_snapshot(conn)
    d_before, d_after = dbcheck.snapshot_digest(before), dbcheck.snapshot_digest(after)
    check("catalogue, roles, storage and auth counts identical before and after the check", d_before == d_after,
          d_before[:16])
    xid = conn.execute("select txid_current_if_assigned()").fetchone()[0]
    check("no transaction id was assigned: nothing was written", xid is None, f"txid_current_if_assigned={xid}")
    ev.data.update({
        "read_only": ro == "on", "state": state, "state_info": info, "server_version": vtext, "current_user": cur_user,
        "database": dbname, "in_recovery": in_recovery, "supabase_schemas": sorted(schemas & {"auth", "storage", "extensions", "realtime", "vault", "graphql", "graphql_public"}),
        "public_table_default_grants": defaults, "pg_graphql": graphql, "server_fingerprint_sha256": sysid_hash,
        "snapshot_digest_before": d_before, "snapshot_digest_after": d_after, "snapshot": before,
        "txid_assigned": xid, "tls": bool(getattr(conn.pgconn, "ssl_in_use", False)),
        "approved_identity": target.identity.fingerprint() if staging else None,
    })


def expected_baseline() -> dict[str, Any]:
    return json.loads(rehearsal.EXPECTED_BASELINE.read_text(encoding="utf-8"))


def baseline_preconditions(conn: Any, target: LocalTarget | StagingTarget, expected_fp: str, *, resume: bool) -> list[str] | None:
    """Before any push: the marker of this project and server, then either 'otherwise empty' (a first run) or, with
    --resume-baseline, a history that is a strict prefix of 001-006 whose catalogue equals the recorded state after that
    many files. Returns the files that must be pending, or None (refused, every check printed)."""
    verify(conn, target, "marked")
    ok = check("the database carries the staging marker of this project and this server (fingerprint)", True,
               marker_ref_of(target)[:4] + "…")
    fp = server_fingerprint(conn)
    ok &= check("server fingerprint equals --expect-server-fingerprint", fp == expected_fp, f"{(fp or '?')[:16]}…")
    exp = expected_baseline()
    for c in boot.baseline_capability_checks(conn):
        ok &= check(*c)
    if not resume:
        for c in boot.emptiness_checks(conn, marker="only"):
            ok &= check(*c)
        return list(dbcheck.APPLIED_MIGRATIONS) if ok else None
    hist = dbcheck.migration_history(conn) or []
    k = len(hist)
    ok &= check("resume: history is a strict, non-empty prefix of 001-006", 0 < k < len(dbcheck.APPLIED_MIGRATIONS)
                and hist == dbcheck.versions(dbcheck.APPLIED_MIGRATIONS[:k]), str(hist))
    if 0 < k < len(exp["steps"]):
        digest = dbcheck.snapshot_digest(_as_lists(dbcheck.catalogue_snapshot(conn)))
        ok &= check(f"resume: the catalogue equals the recorded state after {k} file(s)", digest == exp["steps"][k]["digest"],
                    digest[:16])
    return list(dbcheck.APPLIED_MIGRATIONS[k:]) if ok else None


def _dict_diff(a: Any, b: Any, path: str = "") -> list[str]:
    if isinstance(a, dict) and isinstance(b, dict):
        out: list[str] = []
        for k in sorted(set(a) | set(b)):
            out += _dict_diff(a.get(k), b.get(k), f"{path}.{k}" if path else str(k))
        return out
    return [] if a == b else [f"{path}: expected {str(a)[:80]} found {str(b)[:80]}"]


def baseline_postchecks(conn: Any, target: LocalTarget | StagingTarget, ev: Evidence, bootstrap_id: str | None) -> None:
    exp = expected_baseline()
    hist = conn.execute("select version, name from supabase_migrations.schema_migrations order by 1").fetchall() \
        if dbcheck.migration_history(conn) is not None else []
    want = [(n.split("_", 1)[0], n.split("_", 1)[1].removesuffix(".sql")) for n in dbcheck.APPLIED_MIGRATIONS]
    check("migration history is exactly 001-006 (versions and names)", [tuple(r) for r in hist] == want, str([r[0] for r in hist]))
    cat = _as_lists(dbcheck.catalogue_snapshot(conn))
    diff = dbcheck.snapshot_diff(exp["catalogue"], cat)
    check("schema inventory equals the rehearsed one (tables, columns, constraints, indexes, triggers, functions, "
          "policies, grants)", not diff, "; ".join(diff[:3]))
    m = {k: v for k, v in privileges.matrix(conn).items() if k != "server_version_num"}
    schema_privs = m.pop("schema", None)              # Supabase-managed, never changed by 001-006: recorded, not compared
    pdiff = _dict_diff({k: v for k, v in exp["privileges"].items() if k != "schema"}, m)
    check("privilege matrix of everything 001-006 created equals the rehearsed 2026 baseline (every role on every table, "
          "column, sequence and function; RLS; policies; role attributes)", not pdiff, "; ".join(pdiff[:3]))
    ev.data["public_schema_privileges"] = schema_privs
    creates = sorted(r for r, p in (schema_privs or {}).items() if "CREATE" in p)
    say(f"  note: schema public privileges (Supabase-managed, not changed by 001-006): {schema_privs}"
        + (f"; CREATE for {creates}: input for the 009 review" if creates else "; no API role can create objects in it"))
    check("exact grants of PUBLIC/anon/authenticated/service_role equal the rehearsal", privileges.acl_snapshot(conn) == exp["acl"])
    state, info = staging_state(conn)
    check("the staging marker is unchanged (same bootstrap id)", state == "marked" and (bootstrap_id is None or info.get("bootstrap_id") == bootstrap_id),
          f"state={state}")
    check(*dbcheck.no_007_objects(conn))
    buckets = [list(r) for r in conn.execute(
        "select id, public, file_size_limit, allowed_mime_types from storage.buckets order by id").fetchall()]
    check("exactly the three private buckets (public = false; no size or type limits: 008 is not applied)",
          buckets == BASELINE_BUCKETS, str([b[0] for b in buckets]))
    rows = {t: conn.execute(f"select count(*) from public.{t}").fetchone()[0]          # names from the catalogue
            for t in sorted(r[0] for r in conn.execute(
                "select relname from pg_class where relnamespace = 'public'::regnamespace and relkind = 'r'").fetchall())}
    users = conn.execute("select count(*) from auth.users").fetchone()[0]
    objects = conn.execute("select count(*) from storage.objects").fetchone()[0]
    check("no data imported: every application table is empty; no auth users; no storage objects",
          not any(rows.values()) and users == 0 and objects == 0,
          f"{len(rows)} tables, {sum(rows.values())} rows; users={users}; objects={objects}")
    ext = conn.execute("""select count(*) from pg_proc p join pg_depend d on d.classid = 'pg_proc'::regclass and d.objid = p.oid
                          and d.deptype = 'e' where p.pronamespace = 'public'::regnamespace""").fetchone()[0]
    check("no extension objects in public (pgcrypto stays in extensions)", ext == 0, f"{ext}")
    for role in boot.API_ROLES:
        reach = [s for s in ("internpilot_env", "supabase_migrations")
                 if conn.execute("select has_schema_privilege(%s, %s, 'USAGE')", (role, s)).fetchone()[0]]
        check(f"{role} cannot reach the marker or the migration history schema", not reach, ", ".join(reach))
    found = privileges.exposures({k: v for k, v in privileges.matrix(conn).items()})
    ev.data["known_exposures_until_009"] = found
    say(f"  note: {len(found)} expected exposures of the 2026 defaults remain until proposal 009 is approved and applied "
        "(e.g. TRUNCATE for the API roles; see docs/v2/13 section 5)")
    s0 = dbcheck.catalogue_snapshot(conn)
    ev.save_json("S0_catalogue.json", s0)
    ev.data["S0_digest"] = dbcheck.snapshot_digest(_as_lists(s0))


BASELINE_BUCKETS = [["application-receipts", False, None, None], ["candidate-originals", False, None, None],
                    ["tailored-resumes", False, None, None]]


def staged_set_checks(work: Path) -> tuple[list[tuple[str, bool, str]], list[list[str]]]:
    """The folder the CLI pushes from holds exactly the six applied migrations, each with its pinned SHA-256, and nothing
    else (no 007, 008 or 009, no seed file, no config)."""
    files = sorted(str(f.relative_to(work)) for f in work.rglob("*") if f.is_file())
    want = sorted(f"supabase/migrations/{n}" for n in dbcheck.APPLIED_MIGRATIONS)
    listing = [[f, dbcheck.sha256_file(work / f)] for f in files]
    pinned = all(dbcheck.APPLIED_MIGRATION_SHA256.get(Path(f).name) == h for f, h in listing)
    only = ("the push folder holds exactly the six applied migrations 001-006 and nothing else (no 007, 008, 009, "
            "seed or config)")
    hashes = "each of the six files has its pinned SHA-256 (identical to main 9f35ce5, as the live project applied them)"
    shown = [Path(f).name.split("_")[1] if re.match(r"^\d{14}_\d{3}_", Path(f).name) else f for f in files]
    return [(only, files == want, ", ".join(shown)),
            (hashes, pinned and len(listing) == 6, "")], listing


def cli_url_checks(target: LocalTarget | StagingTarget) -> list[tuple[str, bool, str]]:
    url, password = cli_db_url(target.dsn)
    q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
    out = [("the CLI's connection string carries no password (it goes through PGPASSWORD only)",
            urllib.parse.urlsplit(url).password is None and (not password or password not in url), "")]
    if isinstance(target, StagingTarget):
        name = ("the CLI's connection string keeps sslmode=verify-full with the approved CA file and the approved "
                "host, port, user and database")
        parts = urllib.parse.urlsplit(url)
        out.append((name, q.get("sslmode") == "verify-full"
                    and Path(q.get("sslrootcert", "")).resolve() == Path(str(target.ca_file)).resolve()
                    and parts.hostname == target.identity.host and str(parts.port) == str(target.identity.port)
                    and urllib.parse.unquote(parts.username or "") == target.identity.user
                    and urllib.parse.unquote(parts.path.lstrip("/")) == target.identity.dbname,
                    f"sslmode={q.get('sslmode')}"))
    return out


def recorded_bootstrap_evidence(ev_dir: Path, expected_fp: str) -> tuple[dict[str, Any] | None, str]:
    """The committed G-C1 bootstrap for this server: execute, committed, no failed check, the same fingerprint."""
    found: tuple[dict[str, Any] | None, str] = (None, "no committed bootstrap evidence in the evidence folder")
    for f in sorted(ev_dir.glob("bootstrap-marker_*.json")):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if (d.get("execute") is True and d.get("committed") is True and d.get("failed") == 0
                and d.get("server_fingerprint") == expected_fp and d.get("bootstrap_id")):
            found = (d, f.name)
    return found


def schema_acls(conn: Any) -> dict[str, str]:
    """Every schema and its privileges (empty: owner only). Per-session temporary schemas, which other backends may
    create at any moment, are left out."""
    return {r[0]: r[1] for r in conn.execute(
        "select nspname, coalesce(nspacl::text, '') from pg_namespace "
        "where nspname !~ '^pg_temp_' and nspname !~ '^pg_toast_temp_'").fetchall()}


def expected_baseline_changes(exp: dict[str, Any]) -> dict[str, dict[str, list[Any]]]:
    """What 001-006 plus the CLI history may change, in the terms of the connect snapshot, derived from the rehearsed
    expectation: public relations, functions and policies (plus the three storage policies), the CLI's history table
    and its index, and the three buckets. Roles, extensions, default privileges, event triggers, publications, other
    schemas, storage objects and auth users must not change."""
    cat = exp["catalogue"]
    kinds: dict[str, int] = {}
    for t in cat["tables"]:
        kinds[t[1]] = kinds.get(t[1], 0) + 1
    rel = [["public", k, n] for k, n in kinds.items()]
    rel += [["public", "i", len(cat["indexes"])], ["public", "S", len(exp["privileges"]["sequences"])],
            ["supabase_migrations", "i", 1], ["supabase_migrations", "r", 1]]
    def norm(rows: list[Any]) -> list[Any]:
        return sorted(rows, key=json.dumps)

    return {
        "functions": {"added": norm([["public", len(cat["functions"])]]), "removed": []},
        "policies": {"added": norm([[p[0], p[1], p[2]] for p in cat["policies"]]), "removed": []},
        "relations": {"added": norm(rel), "removed": []},
        "storage_buckets": {"added": norm([[b[0], b[1]] for b in BASELINE_BUCKETS]), "removed": []},
    }


def phase_baseline(conn: Any, target: LocalTarget | StagingTarget, ev: Evidence, execute: bool, *,
                   expected_fp: str, resume: bool = False) -> None:
    say("## baseline (001-006)" + (" — resume" if resume else "") + ("" if execute else " — dry run"))
    if not execute:                                   # this session cannot write during a dry run: the server enforces it
        conn.execute("set session characteristics as transaction read only")
        ro = conn.execute("show transaction_read_only").fetchone()[0]
        if not check("dry run: this session is read-only (the server refuses any write from it)", ro == "on",
                     f"transaction_read_only={ro}"):
            return
    pending_want = baseline_preconditions(conn, target, expected_fp, resume=resume)
    if pending_want is None:
        say("REFUSED: preconditions failed; nothing was pushed")
        return
    info = staging_state(conn)[1]
    bootstrap_id = info.get("bootstrap_id")
    rec, source = recorded_bootstrap_evidence(ev.dir, expected_fp)
    if not check("the marker is the one G-C1 committed (same bootstrap id and fingerprint as the bootstrap evidence)",
                 rec is not None and rec.get("bootstrap_id") == bootstrap_id, f"{bootstrap_id} ({source})"):
        say("REFUSED: the marker is not backed by the committed bootstrap evidence; nothing was pushed")
        return
    ev.data.update(bootstrap_id=bootstrap_id, bootstrap_source=source)
    urlc = cli_url_checks(target)
    if not report_all(urlc):
        say("REFUSED: the CLI would not connect with the verified target and TLS settings; nothing was pushed")
        return
    if not cli_version_ok():
        return
    before = connect_snapshot(conn)
    ev.data["snapshot_digest_before"] = dbcheck.snapshot_digest(before)
    schemas_before = schema_acls(conn)
    work = staged_project(with_007=False)
    try:
        sets, listing = staged_set_checks(work)
        ev.data["push_folder"] = listing
        if not report_all(sets):
            say("REFUSED: the push folder is not exactly the six pinned files; nothing was pushed")
            return
        code, out = push(target.dsn, work, dry_run=True)
        ev.data["cli_dry_run_output"] = out.strip()[-4000:]
        pending = parse_pending(out)
        ev.data["pending"] = pending
        ok = check(f"dry run lists exactly the expected pending migrations, in order ({len(pending_want)})",
                   code == 0 and pending == pending_want, f"exit {code} pending={pending}")
        if not ok:
            say("    " + out.strip().replace("\n", "\n    ")[:1500])
            return
        if not execute:
            after = connect_snapshot(conn)
            check("the dry run changed nothing: the same snapshot before and after (catalogue, roles, extensions, "
                  "policies, default privileges, event triggers, publications, buckets, objects, users)",
                  dbcheck.snapshot_digest(after) == ev.data["snapshot_digest_before"], ev.data["snapshot_digest_before"][:16])
            say("  (dry run only; the owner's instruction 'EXECUTE STAGING BASELINE' is needed for --execute-baseline)")
            return
        if baseline_preconditions(conn, target, expected_fp, resume=resume) is None:    # immediately before the push
            say("REFUSED: preconditions changed since the dry run; nothing was pushed")
            return
        code, out = push(target.dsn, work, dry_run=False)
        ev.data["cli_push_output"] = out.strip()[-6000:]
        check("supabase db push --yes exit 0", code == 0, f"exit {code}")
        if code != 0:
            say("    " + out.strip().replace("\n", "\n    ")[:1500])
            hist = dbcheck.migration_history(conn) or []
            say(f"  push stopped: {len(hist)} of 6 files are recorded (each file is one transaction, so the failed file "
                "left nothing). See docs/v2/13 section 4.5: resume with --resume-baseline, or recreate the project.")
            ev.data["partial_history"] = hist
            return
        code, out = push(target.dsn, work, dry_run=True)
        check("second dry run: nothing pending", code == 0 and parse_pending(out) == [], f"pending={parse_pending(out)}")
    finally:
        shutil.rmtree(work, ignore_errors=True)
    baseline_postchecks(conn, target, ev, bootstrap_id)
    after = connect_snapshot(conn)
    changes = snapshot_changes(before, after)
    ev.data.update(snapshot_digest_after=dbcheck.snapshot_digest(after), changes=changes)
    schemas_after = schema_acls(conn)
    changed = sorted(k for k in schemas_before if schemas_before[k] != schemas_after.get(k))
    added = {k: v for k, v in schemas_after.items() if k not in schemas_before}
    ev.data["schemas_added"] = added
    if resume:
        say("  note: resume run: the before/after comparison covers only the files pushed in this run")
        check("schema privileges unchanged everywhere", not changed, ", ".join(changed))
    else:
        check("whole-database comparison: only the rehearsed baseline objects, the CLI history table and the three "
              "buckets were added; roles, extensions, default privileges, event triggers, publications, other "
              "schemas, storage objects and auth users unchanged", changes == expected_baseline_changes(expected_baseline()),
              json.dumps({k: len(v["added"]) for k, v in changes.items()}))
        check("schema privileges unchanged everywhere; the only new schema is the CLI's supabase_migrations, with no "
              "grants", not changed and added == {"supabase_migrations": ""}, f"changed={changed} added={sorted(added)}")


# What the bootstrap may change, in the terms of the connect snapshot: exactly one table and its two indexes in the
# new schema (TOAST objects live in pg_toast, which the snapshot leaves out).
MARKER_ONLY_CHANGE = {"relations": {"added": [["internpilot_env", "i", 2], ["internpilot_env", "r", 1]], "removed": []}}


def snapshot_changes(before: dict[str, Any], after: dict[str, Any]) -> dict[str, dict[str, list[Any]]]:
    """Rows added and removed per snapshot component (only components that changed)."""
    out: dict[str, dict[str, list[Any]]] = {}
    for key in sorted(set(before) | set(after)):
        b, a = before.get(key), after.get(key)
        if not isinstance(b, list) or not isinstance(a, list):
            if b != a:
                out[key] = {"added": [a], "removed": [b]}
            continue
        bs, as_ = {json.dumps(r, sort_keys=True) for r in b}, {json.dumps(r, sort_keys=True) for r in a}
        if bs != as_:
            out[key] = {"added": sorted((json.loads(r) for r in as_ - bs), key=json.dumps),
                        "removed": sorted((json.loads(r) for r in bs - as_), key=json.dumps)}
    return out


def recorded_connect_evidence(ev_dir: Path, target: LocalTarget | StagingTarget) -> tuple[dict[str, Any] | None, str]:
    """The latest passing read-only connect check (G-B) for exactly this target: every check passed, one READ ONLY
    transaction, no transaction id, over TLS, for the approved identity (staging). Its server fingerprint was read from
    the database itself (pg_control_system), never typed or derived from a host name."""
    want = target.identity.fingerprint() if isinstance(target, StagingTarget) else None
    found: tuple[dict[str, Any] | None, str] = (None, "no passing read-only connect check in the evidence folder")
    for f in sorted(ev_dir.glob("connect_*.json")):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        good = (d.get("phase") == "connect" and d.get("failed") == 0 and bool(d.get("passed")) and not d.get("refused")
                and d.get("read_only") is True and d.get("txid_assigned") is None
                and re.fullmatch(r"[0-9a-f]{64}", str(d.get("server_fingerprint_sha256") or "")) is not None)
        if good and isinstance(target, StagingTarget):
            good = d.get("approved_identity") == want and d.get("tls") is True
        if good:
            found = (d, f.name)
    return found


def phase_bootstrap(conn: Any, target: LocalTarget | StagingTarget, ev: Evidence, execute: bool, *, expected_fp: str,
                    recorded: dict[str, Any] | None = None) -> None:
    say("## bootstrap-marker" + ("" if execute else " (dry run: READ ONLY transaction)"))
    ev.data.update(boot.bootstrap(conn, target, marker_ref_of(target), expected_fingerprint=expected_fp, execute=execute,
                                  check=check, say=say, snapshot=connect_snapshot))
    if recorded and ev.data.get("snapshot_digest_before"):
        same = ev.data["snapshot_digest_before"] == recorded.get("snapshot_digest_before")
        changed = sorted(k for k in (recorded.get("snapshot") or {})
                         if (ev.data.get("snapshot_before") or {}).get(k) != recorded["snapshot"].get(k))
        ev.data["unchanged_since_connect_check"] = same
        say("  note: catalogue, roles, extensions, policies, default privileges, event triggers, publications and "
            "storage/auth counts are " + ("identical to the passing read-only check (G-B): nothing changed since"
                                          if same else f"different from the passing read-only check in: {changed}"))
    if ev.data.get("committed"):
        conn.autocommit = True
        verify(conn, target, "marked")                       # a new transaction: the committed marker, as others see it
        check("after commit: every staging command now recognises this project and server", True,
              marker_ref_of(target)[:4] + "…")
        after = connect_snapshot(conn)
        changes = snapshot_changes(ev.data.get("snapshot_before") or {}, after)
        ev.data.update(snapshot_after_commit=after, snapshot_digest_after_commit=dbcheck.snapshot_digest(after),
                       changes_after_commit=changes)
        check("after commit: the only change anywhere is the marker (schema internpilot_env: 1 table, 2 indexes); "
              "roles, extensions, policies, default privileges, event triggers, publications, other schemas, "
              "buckets, objects and users unchanged", changes == MARKER_ONLY_CHANGE, json.dumps(changes)[:200])


def phase_rollback_marker(conn: Any, target: LocalTarget | StagingTarget, ev: Evidence, execute: bool, *,
                          expected_fp: str, bootstrap_id: str) -> None:
    say("## rollback-marker" + ("" if execute else " (dry run: READ ONLY transaction)"))
    ev.data.update(boot.rollback(conn, target, marker_ref_of(target), bootstrap_id=bootstrap_id,
                                 expected_fingerprint=expected_fp, execute=execute, check=check, say=say,
                                 snapshot=connect_snapshot))


def _preflight_checks(conn: Any, target: LocalTarget | StagingTarget, ev: Evidence) -> bool:
    verify(conn, target, "marked")
    ok = check("target verified on the connection (marker / this machine)", True, target.label())
    hist = dbcheck.migration_history(conn)
    ok &= check("migration history is exactly 001-006", hist == dbcheck.versions(dbcheck.APPLIED_MIGRATIONS), str(hist))
    name, good, detail = dbcheck.no_007_objects(conn)
    ok &= check(name, good, detail)
    bad = dbcheck.additive_violations(dbcheck.PROPOSAL_007.read_text(encoding="utf-8"))
    ok &= check("proposal 007 is additive (nothing existing is dropped, altered or deleted)", not bad, "; ".join(bad[:3]))
    s0 = ev.load_json("S0_catalogue.json")
    now = _as_lists(dbcheck.catalogue_snapshot(conn))
    if s0 is not None:
        diff = dbcheck.snapshot_diff(s0, now)
        ok &= check("catalogue unchanged since the baseline (S0)", not diff, "; ".join(diff[:3]))
    else:
        ev.save_json("S0_catalogue.json", now)
        say("  note: no S0 from a baseline run in this evidence folder; recorded the current catalogue as S0")
    ev.save_json("R0_records.json", dbcheck.records_fingerprint(conn))
    return ok


def phase_preflight_007(conn: Any, target: LocalTarget | StagingTarget, ev: Evidence) -> None:
    say("## preflight-007")
    _preflight_checks(conn, target, ev)


def phase_migrate_007(conn: Any, target: LocalTarget | StagingTarget, ev: Evidence, execute: bool) -> None:
    say("## migrate-007")
    if not _preflight_checks(conn, target, ev) or not cli_version_ok():
        say("  push NOT attempted (preflight failed)")
        return
    work = staged_project(with_007=True)
    try:
        staged = work / "supabase" / "migrations" / dbcheck.STAGED_007_NAME
        if not check("staged 007 is byte-identical to db/proposals/007_internpilot2_pipeline.proposed.sql",
                     dbcheck.staged_copy_matches(staged), dbcheck.sha256_file(staged)[:16]):
            return
        code, out = push(target.dsn, work, dry_run=True)
        pending = parse_pending(out)
        if not check("dry run lists exactly one pending migration: 007", code == 0 and pending == [dbcheck.STAGED_007_NAME], f"exit {code} pending={pending}"):
            say("    " + out.strip().replace("\n", "\n    ")[:1500])
            return
        if not execute:
            say("  (dry run only; the owner's instruction 'EXECUTE 007 ON STAGING' is needed for --execute-007)")
            return
        verify(conn, target, "marked")
        code, out = push(target.dsn, work, dry_run=False)
        check("supabase db push --yes exit 0", code == 0, f"exit {code}")
        if code != 0:
            say("    " + out.strip().replace("\n", "\n    ")[:1500])
            return
        code, out = push(target.dsn, work, dry_run=True)
        check("second dry run: nothing pending", code == 0 and parse_pending(out) == [], f"pending={parse_pending(out)}")
    finally:
        shutil.rmtree(work, ignore_errors=True)
    phase_validate_007(conn, target, ev)


def phase_validate_007(conn: Any, target: LocalTarget | StagingTarget, ev: Evidence) -> None:
    say("## validate-007")
    verify(conn, target, "marked")
    hist = dbcheck.migration_history(conn)
    check("migration history is exactly 001-007", hist == dbcheck.versions(list(dbcheck.APPLIED_MIGRATIONS) + [dbcheck.STAGED_007_NAME]), str(hist))
    for c in dbcheck.verify_007_schema(conn) + dbcheck.verify_007_privileges(conn) + [dbcheck.transitions_match_state_machine(conn)]:
        check(*c)
    s1 = _as_lists(dbcheck.catalogue_snapshot(conn))
    ev.save_json("S1_catalogue.json", s1)
    s0 = ev.load_json("S0_catalogue.json")
    if s0 is not None:
        diff = dbcheck.snapshot_diff(s0, dbcheck.without_007(s1))
        check("nothing outside 007 changed (S1 minus 007 objects equals S0)", not diff, "; ".join(diff[:3]))
    r0 = ev.load_json("R0_records.json")
    if r0 is not None:
        r1 = dbcheck.records_fingerprint(conn)
        changed = [t for t in r0 if r0[t] != r1.get(t)]
        check("existing candidate and application records unchanged", not changed, ", ".join(changed))


def phase_rehearse_rollback(conn: Any, target: LocalTarget | StagingTarget, ev: Evidence, execute: bool) -> None:
    say("## rehearse-rollback-007")
    verify(conn, target, "marked")
    s0, s1 = ev.load_json("S0_catalogue.json"), ev.load_json("S1_catalogue.json")
    if not check("S0 and S1 catalogue snapshots available (baseline and validate-007 ran)", s0 is not None and s1 is not None):
        return
    export = {t: [r[0] for r in conn.execute(f"select row_to_json(x) from public.{t} x").fetchall()] for t in dbcheck.PIPELINE_TABLES}
    ev.save_json("R1_export_007_tables.json", export)
    check("R1 export of the six 007 tables written", True, ", ".join(f"{t}={len(v)}" for t, v in export.items()))
    r_before = dbcheck.records_fingerprint(conn)
    submitted = conn.execute("select count(*) from public.opportunity_pipeline where state = 'SUBMITTED_USER_CONFIRMED'").fetchone()[0]
    with conn.transaction():
        if submitted:
            try:
                dbcheck.apply_sql(conn, dbcheck.ROLLBACK_007)
                check("R4 rollback refused while an owner-confirmed submission exists", False, "rollback ran")
            except psycopg.errors.ObjectNotInPrerequisiteState as e:
                check("R4 rollback refused while an owner-confirmed submission exists", "ROLLBACK_REFUSED" in str(e), str(e).splitlines()[0][:80])
            tx_rollback = True
        else:
            dbcheck.apply_sql(conn, dbcheck.ROLLBACK_007)
            diff = dbcheck.snapshot_diff(s0, _as_lists(dbcheck.catalogue_snapshot(conn)))
            check("R2 after the compensating script the catalogue equals S0", not diff, "; ".join(diff[:3]))
            r_after = dbcheck.records_fingerprint(conn)
            check("R2 existing records unchanged by the rollback", r_after == r_before, "")
            tx_rollback = not execute
            if not execute:
                say("  (rehearsal inside a transaction, rolled back; --execute-rehearsal commits R2 and runs R3)")
        if tx_rollback:
            raise _Rollback()
    # committed R2: re-apply 007 directly (the CLI history keeps its one 007 entry, which matches the end state)
    verify(conn, target, "marked")
    with conn.transaction():
        dbcheck.apply_sql(conn, dbcheck.PROPOSAL_007)
    diff = dbcheck.snapshot_diff(s1, _as_lists(dbcheck.catalogue_snapshot(conn)))
    check("R3 after re-applying 007 the catalogue equals S1", not diff, "; ".join(diff[:3]))
    check("R3 existing records unchanged", dbcheck.records_fingerprint(conn) == r_before, "")


class _Rollback(Exception):
    pass


# ---- G-C3: proposal 009, privilege hardening (deployment sequence in db/release/sequence.json) ---------------------
DATA = Path(rehearsal.EXPECTED_BASELINE).parent
ACL_AFTER_009 = DATA / "acl_after_009_2026.json"            # exact grants 009 leaves on a 2026 project (rehearsed)
MEASURED_2026 = DATA / "staging_2026_measured.json"           # read-only staging measurements (G-B/G-C1/G-C2 evidence)
PUBLIC_DEFAULTS_AFTER_009 = "{postgres=arwdDxtm/postgres}"     # postgres's table defaults in public keep only the owner


def _sorted_rows(rows: list[list[Any]]) -> list[tuple[Any, ...]]:
    return sorted(tuple(r) for r in rows)


def measured_2026() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(MEASURED_2026.read_text(encoding="utf-8"))
    return data


def expected_default_acl(after_009: bool) -> list[tuple[Any, ...]]:
    rows = [list(r) for r in measured_2026()["default_acl"]]
    if after_009:
        rows = [[*r[:3], PUBLIC_DEFAULTS_AFTER_009] if r[:3] == ["postgres", "public", "r"] else r for r in rows]
    return _sorted_rows(rows)


def live_default_acl(conn: Any) -> list[tuple[Any, ...]]:
    return _sorted_rows([list(r) for r in conn.execute(
        "select pg_get_userbyid(defaclrole), coalesce(nullif(defaclnamespace, 0)::regnamespace::text, ''), defaclobjtype::text, "
        "defaclacl::text from pg_default_acl").fetchall()])


def history_with_digests(conn: Any) -> list[tuple[str, str, str]]:
    """(version, name, SHA-256 of the statements the CLI recorded) for every applied migration; [] without history."""
    if dbcheck.migration_history(conn) is None:
        return []
    return [tuple(r) for r in conn.execute(
        "select version, coalesce(name, ''), encode(sha256(convert_to(coalesce(array_to_json(statements)::text, ''), 'UTF8')), 'hex') "
        "from supabase_migrations.schema_migrations order by version").fetchall()]


def recorded_baseline_evidence(ev_dir: Path) -> tuple[dict[str, Any] | None, str]:
    """The newest passing G-C2 execute evidence (baseline phase, pushed, no failure) in the evidence folder."""
    for p in sorted(ev_dir.glob("baseline_*.json"), reverse=True):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if d.get("phase") == "baseline" and d.get("failed") == 0 and d.get("cli_push_output") and d.get("S0_digest"):
            return d, p.name
    return None, "no passing G-C2 execute evidence found"


def plan_009(before: list[list[Any]]) -> dict[str, Any]:
    """What 009 will change, computed without executing it: the exact grants before (live) and after (rehearsed)."""
    after = json.loads(ACL_AFTER_009.read_text(encoding="utf-8"))
    b, a = set(_sorted_rows(before)), set(_sorted_rows(after))
    summary: dict[str, int] = {}
    for kind, verb in (("revoked", b - a), ("granted", a - b)):
        for r in verb:
            key = f"{kind}: {r[0]} {r[3]} {r[2]}"
            summary[key] = summary.get(key, 0) + 1
    return {"revoked": sorted(map(list, b - a)), "granted": sorted(map(list, a - b)), "summary": dict(sorted(summary.items())),
            "unchanged": len(a & b), "default_privileges": {"postgres/public/tables": {
                "before": next(r[3] for r in measured_2026()["default_acl"] if r[:3] == ["postgres", "public", "r"]),
                "after": PUBLIC_DEFAULTS_AFTER_009}}}


def gc3_state_checks(conn: Any, target: LocalTarget | StagingTarget, ev: Evidence, expected_fp: str, *, after_009: bool,
                     revert_version: str | None = None) -> bool:
    """Everything the privilege hardening (or its revert) requires before it runs, or must find after it ran. Read-only."""
    verify(conn, target, "marked")
    fp = server_fingerprint(conn)
    ok = check("the database carries the staging marker of this project and this server", True, marker_ref_of(target)[:4] + "…")
    ok &= check("server fingerprint equals --expect-server-fingerprint", fp == expected_fp, f"{(fp or '?')[:16]}…")
    info = staging_state(conn)[1]
    rec, source = recorded_bootstrap_evidence(ev.dir, expected_fp)
    ok &= check("the marker is the one G-C1 committed (bootstrap id and fingerprint as in its evidence)",
                rec is not None and rec.get("bootstrap_id") == info.get("bootstrap_id"), f"{info.get('bootstrap_id')} ({source})")
    for c in boot.api_role_isolation_checks(conn):
        ok &= check(*c)
    seq = release.prefix("009") if after_009 else release.prefix("006")
    want = [(e.version, e.name) for e in seq]
    if revert_version:
        want.append((revert_version, release.entry("009_rollback").name))
    hist = history_with_digests(conn)
    ok &= check(f"migration history is exactly {', '.join(n.split('_')[0] for _, n in want)} (versions and names)",
                [(v, n) for v, n, _ in hist] == want, str([v for v, _, _ in hist]))
    pinned = release.statement_digests()
    bad = [v for v, _, d in hist if v in pinned and pinned[v] != d]
    need = [v for v, n in want if n != release.entry("009_rollback").name]     # a revert's version is chosen when needed
    ok &= check("the SQL each applied migration ran is byte-identical to the pinned file (CLI-recorded statements, SHA-256)",
                not bad and all(v in pinned for v in need), f"mismatch: {bad}" if bad else f"{len(need)} verified")
    exp = expected_baseline()
    grants = ("table_grants", "column_grants", "function_grants")
    cat = _as_lists(dbcheck.catalogue_snapshot(conn))
    diff = dbcheck.snapshot_diff({k: v for k, v in exp["catalogue"].items() if k not in grants}, {k: v for k, v in cat.items() if k not in grants})
    ok &= check("schema inventory equals the G-C2 baseline S0 (apart from grants)", not diff, "; ".join(diff[:3]))
    m = privileges.matrix(conn)
    acl = privileges.acl_snapshot(conn)
    if after_009 and not revert_version:
        ok &= check("exact grants equal the rehearsed result of 009", _sorted_rows(acl) == _sorted_rows(
            json.loads(ACL_AFTER_009.read_text(encoding="utf-8"))))
        aud = privileges.audit(m, privileges.TARGET_009)
        ok &= check("privilege matrix is exactly proposal 009's (audit empty)", not aud, "; ".join(aud[:3]))
        ok &= check("only the reviewed exposure remains (anon EXECUTE is_owner())",
                    privileges.exposures(m) == list(privileges.ACCEPTED_EXPOSURES_009), str(privileges.exposures(m))[:160])
        ok &= check("grant model is '009' (the browser reads, no API role can TRUNCATE)", privileges.grant_model(conn) == "009")
    else:
        ok &= check("exact grants equal the G-C2 baseline (the evidence the rollback was generated from)",
                    _sorted_rows(acl) == _sorted_rows(exp["acl"]))
        pdiff = _dict_diff({k: v for k, v in exp["privileges"].items() if k != "schema"},
                           {k: v for k, v in m.items() if k not in ("server_version_num", "schema")})
        ok &= check("privilege matrix equals the G-C2 baseline", not pdiff, "; ".join(pdiff[:3]))
        ok &= check("the 55 exposures are exactly those measured after G-C2",
                    sorted(privileges.exposures(m)) == sorted(measured_2026()["exposures_after_baseline"]), f"{len(privileges.exposures(m))} found")
        ok &= check("grant model is the 2026 picture", privileges.grant_model(conn) == "2026")
    ok &= check("schema public privileges unchanged (USAGE only, Supabase-managed)", m["schema"] == measured_2026()["public_schema_privileges"],
                str(m["schema"]))
    ok &= check("every default-privilege entry is as expected (24 entries, text for text"
                + ("; postgres's table defaults in public keep only the owner)" if after_009 and not revert_version else ")"),
                live_default_acl(conn) == expected_default_acl(after_009 and not revert_version))
    ok &= check(*dbcheck.no_007_objects(conn))
    ok &= check("proposal 008 not applied (no reject_candidate_document, buckets without limits)",
                conn.execute("select to_regprocedure('public.reject_candidate_document(uuid,text)') is null").fetchone()[0]
                and [list(r) for r in conn.execute("select id, public, file_size_limit, allowed_mime_types from storage.buckets order by id")]
                == BASELINE_BUCKETS)
    rows = sum(conn.execute(f'select count(*) from public."{r[0]}"').fetchone()[0] for r in conn.execute(
        "select relname from pg_class where relnamespace = 'public'::regnamespace and relkind = 'r'").fetchall())
    users = conn.execute("select count(*) from auth.users").fetchone()[0]
    objects = conn.execute("select count(*) from storage.objects").fetchone()[0]
    ok &= check("no data: application tables empty, no auth users, no storage objects", rows == 0 and users == 0 and objects == 0,
                f"rows={rows} users={users} objects={objects}")
    return ok


def gc3_files_check(push_entries: list[release.Entry]) -> tuple[bool, Path | None]:
    ok = check("deployment manifest db/release/sequence.json is sound (order, names, pinned SHA-256 of every source)",
               not release.problems(), "; ".join(release.problems()[:2]))
    e009 = release.entry("009")
    ok &= check(f"proposal 009 is the pinned file: {e009.source} SHA-256 {e009.sha256[:16]}…",
                dbcheck.sha256_file(e009.path()) == e009.sha256)
    r = release.entry("009_rollback")
    ok &= check(f"its rollback is the pinned file: {r.source} SHA-256 {r.sha256[:16]}…", dbcheck.sha256_file(r.path()) == r.sha256)
    if not ok:
        return False, None
    work = release.stage(push_entries)
    files = sorted(str(f.relative_to(work)) for f in work.rglob("*") if f.is_file())
    want = [f"supabase/migrations/{e.filename}" for e in push_entries]
    ok &= check("the push folder holds exactly " + ", ".join(e.name.split("_")[0] for e in push_entries)
                + " under their deployment names, byte-identical to their pinned sources (no 007, 008, seed or config)",
                files == want, ", ".join(Path(f).name for f in files[-2:]))
    return ok, work


def readonly_probe_checks(conn: Any, ev: Evidence, key: str, target_009: bool) -> bool:
    """Role-based authorization as each API role, by EXPLAIN only, in a READ ONLY transaction (nothing executes)."""
    ok = True
    found: dict[str, Any] = {}
    for role in boot.API_ROLES:
        with conn.transaction():
            conn.execute("set transaction read only")
            try:
                obs = privprobe.probe(conn, role, read_only=True)
            except PermissionError as e:
                ok &= check(f"{role}: read-only authorization probe", False, str(e))
                continue
            want = privprobe.read_only_view(privprobe.target_009(role, conn) if target_009 else privprobe.declared(conn, role))
            diff = privprobe.compare(obs, want)
        found[role] = obs
        ok &= check(f"{role}: what the server lets it do (EXPLAIN as {role}, read-only) equals "
                    + ("proposal 009's matrix" if target_009 else "the catalogue"), not diff, "; ".join(diff[:2]))
    ev.data[key] = found
    return ok


def _changes_expected_for_009(revert: bool) -> dict[str, Any]:
    before = next(r for r in measured_2026()["default_acl"] if r[:3] == ["postgres", "public", "r"])
    after = [*before[:3], PUBLIC_DEFAULTS_AFTER_009]
    added, removed = (before, after) if revert else (after, before)
    return {"default_acl": {"added": [list(added)], "removed": [list(removed)]}}


def phase_privileges_009(conn: Any, target: LocalTarget | StagingTarget, ev: Evidence, execute: bool, *, expected_fp: str) -> None:
    say("## privileges-009 (G-C3: proposal 009, privilege hardening)" + ("" if execute else " — read-only dry run"))
    if not execute:
        conn.execute("set session characteristics as transaction read only")
        ro = conn.execute("show transaction_read_only").fetchone()[0]
        if not check("dry run: this session is read-only (the server refuses any write, GRANT and REVOKE included)", ro == "on", ro):
            return
    rec, source = recorded_baseline_evidence(ev.dir)
    if not gc3_state_checks(conn, target, ev, expected_fp, after_009=False):
        say("REFUSED: the database is not the G-C2 baseline this change was prepared for; nothing was changed")
        return
    before = connect_snapshot(conn)
    ev.data["snapshot_digest_before"] = dbcheck.snapshot_digest(before)
    s0 = dbcheck.snapshot_digest(_as_lists(dbcheck.catalogue_snapshot(conn)))
    ok = check("nothing changed since G-C2: whole-database snapshot and schema inventory equal the G-C2 execute evidence",
               rec is not None and rec.get("snapshot_digest_after") == ev.data["snapshot_digest_before"] and rec.get("S0_digest") == s0,
               source)
    acl = privileges.acl_snapshot(conn)
    plan = plan_009(acl)
    ev.save_json("G-C3_plan_009.json", plan)
    ev.data["plan_summary"] = plan["summary"]
    say(f"  plan (not executed): {len(plan['revoked'])} grants revoked, {len(plan['granted'])} granted, {plan['unchanged']} unchanged;"
        " postgres's table defaults in public lose anon/authenticated/service_role (details: G-C3_plan_009.json)")
    for k, n in plan["summary"].items():
        say(f"    {k}: {n}")
    ok &= check("the committed rollback restores exactly these grants (regenerated from the live grants: identical file)",
                privileges.render_rollback_009(acl, json.loads(ACL_AFTER_009.read_text(encoding="utf-8")))
                == release.entry("009_rollback").path().read_text(encoding="utf-8"))
    ok &= readonly_probe_checks(conn, ev, "authorization_before", target_009=False)
    ok &= report_all(cli_url_checks(target))
    ok &= cli_version_ok()
    good, work = gc3_files_check(release.prefix("009"))
    if not (ok and good and work):
        say("REFUSED: a check above failed; nothing was pushed")
        if work:
            shutil.rmtree(work, ignore_errors=True)
        return
    name = release.entry("009").filename
    try:
        code, out = push(target.dsn, work, dry_run=True)
        ev.data["cli_dry_run_output"] = out.strip()[-3000:]
        if not check(f"CLI dry run lists exactly one pending migration: {name}", code == 0 and parse_pending(out) == [name],
                     f"exit {code} pending={parse_pending(out)}"):
            say("    " + out.strip().replace("\n", "\n    ")[:1500])
            return
        if not execute:
            check("the dry run changed nothing: whole-database snapshot and exact grants as before",
                  dbcheck.snapshot_digest(connect_snapshot(conn)) == ev.data["snapshot_digest_before"]
                  and _sorted_rows(privileges.acl_snapshot(conn)) == _sorted_rows(acl))
            say("  (read-only dry run only; the owner's instruction 'EXECUTE STAGING PRIVILEGE HARDENING' is needed for --execute-009)")
            return
        outside0 = privprobe.outside_snapshot(conn)
        if not gc3_state_checks(conn, target, ev, expected_fp, after_009=False):          # immediately before the push
            say("REFUSED: the state changed since the checks above; nothing was pushed")
            return
        code, out = push(target.dsn, work, dry_run=False)
        ev.data["cli_push_output"] = out.strip()[-4000:]
        if not check("supabase db push --yes exit 0 (009 and its self-check in one transaction)", code == 0, f"exit {code}"):
            say("    " + out.strip().replace("\n", "\n    ")[:1500])
            hist = [v for v, _, _ in history_with_digests(conn)]
            check("nothing was committed: history still ends at 006 and the grants are unchanged (the file is one transaction)",
                  hist == [e.version for e in release.prefix("006")] and _sorted_rows(privileges.acl_snapshot(conn)) == _sorted_rows(acl),
                  str(hist[-1:]))
            say("  STOP: preserve this evidence; no automatic retry, reset or rollback (docs/v2/17, section 6)")
            return
        code, out = push(target.dsn, work, dry_run=True)
        check("second dry run: nothing pending", code == 0 and parse_pending(out) == [], f"pending={parse_pending(out)}")
    finally:
        shutil.rmtree(work, ignore_errors=True)
    say("## post-checks (after commit)")
    gc3_state_checks(conn, target, ev, expected_fp, after_009=True)
    after = connect_snapshot(conn)
    changes = snapshot_changes(before, after)
    ev.data.update(snapshot_digest_after=dbcheck.snapshot_digest(after), changes=changes)
    check("whole-database comparison: the only change outside object grants is postgres's table defaults in public",
          changes == _changes_expected_for_009(revert=False), json.dumps(changes)[:200])
    od = privprobe.snapshot_differences(outside0, privprobe.outside_snapshot(conn))
    check("nothing outside public changed (every schema's privileges, Supabase schemas, roles, memberships, other defaults)",
          not od, "; ".join(od[:2]))
    readonly_probe_checks(conn, ev, "authorization_after", target_009=True)
    ev.data["S0b_digest"] = dbcheck.snapshot_digest(_as_lists(dbcheck.catalogue_snapshot(conn)))


def phase_revert_009(conn: Any, target: LocalTarget | StagingTarget, ev: Evidence, execute: bool, *, expected_fp: str,
                     version: str) -> None:
    """Undo 009 by rolling forward: its generated rollback pushed as a new migration with a later version, so the CLI
    history stays a true record (no migration repair)."""
    say("## revert-009 (undo proposal 009 by a new migration)" + ("" if execute else " — read-only dry run"))
    if not execute:
        conn.execute("set session characteristics as transaction read only")
        ro = conn.execute("show transaction_read_only").fetchone()[0]
        if not check("dry run: this session is read-only", ro == "on", ro):
            return
    last = max((v for v, _, _ in history_with_digests(conn)), default="")
    if not check(f"--revert-version {version} is a 14-digit UTC version later than every applied one ({last})",
                 bool(re.fullmatch(r"\d{14}", version)) and version > last):
        return
    if not gc3_state_checks(conn, target, ev, expected_fp, after_009=True):
        say("REFUSED: the database is not in the state 009 leaves; nothing was changed")
        return
    rev = release.entry("009_rollback").with_version(version)
    ok = report_all(cli_url_checks(target)) & cli_version_ok()
    good, work = gc3_files_check([*release.prefix("009"), rev])
    if not (ok and good and work):
        say("REFUSED: a check above failed; nothing was pushed")
        if work:
            shutil.rmtree(work, ignore_errors=True)
        return
    before = connect_snapshot(conn)
    try:
        code, out = push(target.dsn, work, dry_run=True)
        if not check(f"CLI dry run lists exactly one pending migration: {rev.filename}", code == 0 and parse_pending(out) == [rev.filename],
                     f"exit {code} pending={parse_pending(out)}"):
            return
        if not execute:
            check("the dry run changed nothing", dbcheck.snapshot_digest(connect_snapshot(conn)) == dbcheck.snapshot_digest(before))
            say("  (read-only dry run only; a separate owner instruction is needed for --execute-revert-009)")
            return
        code, out = push(target.dsn, work, dry_run=False)
        ev.data["cli_push_output"] = out.strip()[-4000:]
        if not check("supabase db push --yes exit 0 (the revert in one transaction)", code == 0, f"exit {code}"):
            say("  STOP: preserve this evidence; nothing was committed if the push failed (one transaction)")
            return
    finally:
        shutil.rmtree(work, ignore_errors=True)
    say("## post-checks (after commit)")
    gc3_state_checks(conn, target, ev, expected_fp, after_009=True, revert_version=version)
    check("whole-database comparison: the only change outside object grants is postgres's table defaults restored",
          snapshot_changes(before, connect_snapshot(conn)) == _changes_expected_for_009(revert=True))



def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--staging-env", help="explicit staging env file (STAGING_* names), owner-approved")
    ap.add_argument("--expect-ref", help="the approved staging project ref, typed for this command (required with --staging-env)")
    ap.add_argument("--repo-root", help="the InternPilot checkout whose private/ folder holds the staging files and evidence")
    ap.add_argument("--local-dsn", help="offline rehearsal against a throwaway PostgreSQL on this machine")
    ap.add_argument("--phase", required=True, choices=["connect", "bootstrap-marker", "rollback-marker", "baseline", "privileges-009",
                                                      "revert-009", "preflight-007", "migrate-007", "validate-007",
                                                      "rehearse-rollback-007"])
    ap.add_argument("--expect-server-fingerprint", help="SHA-256 of the server's system identifier, from the G-B evidence "
                    "(required for bootstrap-marker, rollback-marker and baseline)")
    ap.add_argument("--execute-bootstrap", action="store_true", help="create the marker (owner's 'EXECUTE STAGING BOOTSTRAP')")
    ap.add_argument("--execute-rollback", action="store_true", help="remove the marker created by --bootstrap-id")
    ap.add_argument("--bootstrap-id", help="the id printed by the bootstrap (rollback-marker only)")
    ap.add_argument("--execute-baseline", action="store_true", help="push 001-006 (owner's 'EXECUTE STAGING BASELINE')")
    ap.add_argument("--resume-baseline", action="store_true", help="finish a push that stopped part-way (remaining files only)")
    ap.add_argument("--execute-009", action="store_true", help="push 009 (owner's 'EXECUTE STAGING PRIVILEGE HARDENING')")
    ap.add_argument("--execute-revert-009", action="store_true", help="push the 009 rollback as a new migration (separate instruction)")
    ap.add_argument("--revert-version", help="14-digit UTC version for the revert migration (revert-009 only)")
    ap.add_argument("--execute-007", action="store_true", help="push 007 (owner's 'EXECUTE 007 ON STAGING')")
    ap.add_argument("--execute-rehearsal", action="store_true", help="commit the rollback rehearsal and re-apply 007")
    ap.add_argument("--evidence-dir", help="default: <repo root>/private/internpilot2/staging_evidence")
    a = ap.parse_args(argv)
    RESULTS.clear(); LINES.clear(); SECRETS.clear()
    say(f"# P4.4 staging validator — phase={a.phase} — {datetime.now().astimezone().isoformat(timespec='seconds')}")
    try:
        root = checked_repo_root(a.repo_root) if a.repo_root else ROOT
        target = resolve_target(a, root)
    except TargetRefused as e:
        say(f"REFUSED: {e}")
        return 2
    say(f"target: {target.label()}")
    fp_phases = ("bootstrap-marker", "rollback-marker", "baseline", "privileges-009", "revert-009")
    fp = (a.expect_server_fingerprint or "").strip().lower()
    if a.phase in fp_phases and not re.fullmatch(r"[0-9a-f]{64}", fp):
        say("REFUSED: --expect-server-fingerprint <64 hex characters> is required for this phase (G-B evidence)")
        return 2
    if a.phase == "revert-009" and not a.revert_version:
        say("REFUSED: --revert-version <14-digit UTC version, later than every applied migration> is required")
        return 2
    if a.phase == "rollback-marker" and not a.bootstrap_id:
        say("REFUSED: --bootstrap-id is required (printed by the bootstrap and stored in its evidence)")
        return 2
    misplaced = [f for f, ph in (("--execute-bootstrap", "bootstrap-marker"), ("--execute-rollback", "rollback-marker"),
                                 ("--execute-baseline", "baseline"), ("--resume-baseline", "baseline"),
                                 ("--execute-009", "privileges-009"), ("--execute-revert-009", "revert-009"),
                                 ("--revert-version", "revert-009"))
                 if getattr(a, f[2:].replace("-", "_")) and a.phase != ph]
    if misplaced:
        say(f"REFUSED: {', '.join(misplaced)} does not belong to --phase {a.phase}")
        return 2
    ev = Evidence(Path(a.evidence_dir) if a.evidence_dir else root / "private" / "internpilot2" / "staging_evidence", a.phase)
    if isinstance(target, StagingTarget):
        say("## pre-connection target verification (nothing has been contacted yet)")
        shown = [check(n, ok, d) for n, ok, d in preconnect_checks(target, root)]   # every line printed, then decided
        if not all(shown):
            say("REFUSED: the target does not match the owner's approval; no connection was opened")
            ev.data["refused"] = "pre-connection verification failed"
            ev.finish()
            return 2
        ev.data["preconnect"] = [{"check": n, "ok": ok, "detail": d} for n, ok, d in RESULTS]
    recorded = None
    if a.phase in ("bootstrap-marker", "rollback-marker"):
        recorded, source = recorded_connect_evidence(ev.dir, target)
        ok = check("the expected fingerprint is the one the server itself reported in the passing read-only connect "
                   "check (G-B evidence, bound to the approved identity)",
                   recorded is not None and recorded.get("server_fingerprint_sha256") == fp, source)
        ev.data["fingerprint_source"] = source
        if not ok:
            say("REFUSED: --expect-server-fingerprint is not backed by a passing read-only connect check of this target; "
                "no connection was opened")
            ev.data["refused"] = "fingerprint not backed by connect evidence"
            ev.finish()
            return 2
    read_only = a.phase == "connect"
    dry = (a.phase == "bootstrap-marker" and not a.execute_bootstrap) or (a.phase == "rollback-marker" and not a.execute_rollback)
    one_transaction = a.phase in ("connect", "bootstrap-marker", "rollback-marker")
    try:
        with psycopg.connect(target.dsn, autocommit=not one_transaction, application_name="internpilot-staging-validate",
                             connect_timeout=15) as conn:
            if dry:
                conn.read_only = True                      # a dry run cannot write from its very first statement
            if isinstance(target, StagingTarget):
                assert_connected_as(conn, target)          # every phase: the open connection is the approved endpoint
            if read_only:
                conn.read_only = True                      # BEGIN READ ONLY: the server itself refuses any write
                try:
                    phase_connect(conn, target, ev)
                finally:
                    conn.rollback()
            elif a.phase == "bootstrap-marker":
                phase_bootstrap(conn, target, ev, a.execute_bootstrap, expected_fp=fp, recorded=recorded)
            elif a.phase == "rollback-marker":
                phase_rollback_marker(conn, target, ev, a.execute_rollback, expected_fp=fp, bootstrap_id=a.bootstrap_id)
            elif a.phase == "baseline":
                phase_baseline(conn, target, ev, a.execute_baseline, expected_fp=fp, resume=a.resume_baseline)
            elif a.phase == "privileges-009":
                phase_privileges_009(conn, target, ev, a.execute_009, expected_fp=fp)
            elif a.phase == "revert-009":
                phase_revert_009(conn, target, ev, a.execute_revert_009, expected_fp=fp, version=a.revert_version)
            elif a.phase == "preflight-007":
                phase_preflight_007(conn, target, ev)
            elif a.phase == "migrate-007":
                phase_migrate_007(conn, target, ev, a.execute_007)
            elif a.phase == "validate-007":
                phase_validate_007(conn, target, ev)
            elif a.phase == "rehearse-rollback-007":
                try:
                    phase_rehearse_rollback(conn, target, ev, a.execute_rehearsal)
                except _Rollback:
                    pass
    except TargetRefused as e:
        say(f"REFUSED: {e}")
        ev.data["refused"] = str(e)
        ev.finish()
        return 2
    except psycopg.Error as e:
        check("database connection and statements", False, str(e).splitlines()[0][:160] if str(e) else type(e).__name__)
    out = ev.finish()
    failed = [n for n, ok, _ in RESULTS if not ok]
    say(f"## summary: {len(RESULTS) - len(failed)} passed, {len(failed)} failed" + (f" — {failed}" if failed else ""))
    say(f"evidence: {out}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
