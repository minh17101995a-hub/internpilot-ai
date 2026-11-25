#!/usr/bin/env python3
"""P4.4 G-C3 offline rehearsal of proposal 009 (least privilege) and its rollback on a staging-like baseline. Local only.

    python3 scripts/gc3_rehearsal.py --pg-bin <PostgreSQL 17 bin dir> [--out <summary.json>] [--locale en_US.UTF-8]

A throwaway PostgreSQL cluster, built to look like the staging project as far as 009 can see:

- en_US.UTF-8 collation (the staging database sorts text linguistically) and search_path "$user", public, extensions;
- bootstrap superuser `supabase_admin`. `postgres` is NOT a superuser: CREATEROLE, CREATEDB, REPLICATION and
  BYPASSRLS, as measured on staging. It owns the database and runs the Supabase stub, 001-006, 009 and the rollback,
  so the run proves that 009 needs no superuser right and cannot change an object postgres does not own;
- the default privileges measured on staging, entry for entry (agents/src/internpilot/data/staging_2026_measured.json),
  including the supabase_admin and supabase_auth_admin entries 009 must leave alone;
- postgres is a member of anon, authenticated and service_role (as on Supabase); the G-C1 marker; the CLI's history.

Then: the baseline is compared with the staging measurements; 009 and its rollback are reviewed statically; 009 is
applied, verified (target matrix, behaviour role by role, an owner journey, nothing outside public), rolled back (exact
restore), re-applied (re-runnable) and made to fail (atomic). Prints a summary; never touches a hosted project.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "agents" / "src"))

import psycopg

from internpilot import dbcheck, privileges, privprobe, rehearsal, targets

P009 = ROOT / "db" / "proposals" / "009_least_privilege.proposed.sql"
R009 = ROOT / "db" / "proposals" / "009_rollback.proposed.sql"
MEASURED = ROOT / "agents" / "src" / "internpilot" / "data" / "staging_2026_measured.json"
ROLES = ("public", "anon", "authenticated", "service_role")
API = {"public", "anon", "authenticated", "service_role"}
SUPABASE_SCHEMAS = ("auth", "storage", "realtime", "extensions", "graphql", "graphql_public", "vault", "supabase_migrations",
                    "internpilot_env", "pg_catalog", "information_schema")
PRIV_WORDS = {"r": {"a": "INSERT", "r": "SELECT", "w": "UPDATE", "d": "DELETE", "D": "TRUNCATE", "x": "REFERENCES",
                    "t": "TRIGGER", "m": "MAINTAIN"},
              "S": {"r": "SELECT", "w": "UPDATE", "U": "USAGE"}, "f": {"X": "EXECUTE"}}
OBJ_WORDS = {"r": "tables", "S": "sequences", "f": "functions"}
AFTER_009_PUBLIC_DEFAULTS = {"r": "{postgres=arwdDxtm/postgres}", "f": "{postgres=X/postgres}", "S": "{postgres=rwU/postgres}"}
STEPS: list[dict[str, Any]] = []
EVIDENCE: dict[str, Any] = {}


def step(name: str, ok: bool, detail: str = "") -> bool:
    STEPS.append({"step": name, "ok": bool(ok), "detail": detail})
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""), flush=True)
    return bool(ok)


# ---- static review -----------------------------------------------------------------------------------------------
def split_sql(text: str) -> list[str]:
    """Top-level statements without comments; string literals and dollar-quoted bodies kept intact."""
    out, buf, i, n = [], [], 0, len(text)
    while i < n:
        ch = text[i]
        if text.startswith("--", i):
            i = text.find("\n", i)
            i = n if i < 0 else i
            continue
        if ch == "'":
            j = i + 1
            while j < n and not (text[j] == "'" and not text.startswith("''", j)):
                j += 2 if text.startswith("''", j) else 1
            buf.append(text[i:j + 1])
            i = j + 1
            continue
        m = re.match(r"\$[A-Za-z_]*\$", text[i:])
        if m:
            end = text.find(m.group(0), i + len(m.group(0)))
            buf.append(re.sub(r"--[^\n]*", "", text[i:end + len(m.group(0))]))     # comments inside a DO body
            i = end + len(m.group(0))
            continue
        if ch == ";":
            stmt = " ".join("".join(buf).split())
            if stmt:
                out.append(stmt)
            buf = []
        else:
            buf.append(ch)
        i += 1
    if "".join(buf).strip():
        out.append(" ".join("".join(buf).split()))
    return out


def _strip_literals(s: str) -> str:
    return re.sub(r"'(?:[^']|'')*'", "''", s)


def review(path: Path) -> tuple[list[str], dict[str, int]]:
    """Problems in a privileges-only SQL file (empty = only GRANT/REVOKE on public objects, default privileges of
    postgres in public, and read-only DO blocks), plus a count of statements by kind."""
    problems: list[str] = []
    kinds: dict[str, int] = {}
    for stmt in split_sql(path.read_text(encoding="utf-8")):
        low = stmt.lower()
        kind = next((k for k in ("revoke", "grant", "alter default privileges", "do") if low.startswith(k)), "other")
        kinds[kind] = kinds.get(kind, 0) + 1
        if kind == "other":
            problems.append(f"statement is not GRANT/REVOKE/ALTER DEFAULT PRIVILEGES/DO: {stmt[:80]}")
            continue
        bare = _strip_literals(low)
        if kind == "do":
            body = bare[bare.index("$"):]
            for word in ("create", "drop", "alter", "insert", "update", "delete", "truncate", "grant", "revoke", "execute",
                         "copy", "set role", "set session", "perform"):
                if re.search(rf"\b{word}\b", body):
                    problems.append(f"DO block contains {word!r}")
            continue
        for schema in SUPABASE_SCHEMAS:
            if re.search(rf"\b{schema}\.", bare):
                problems.append(f"names an object in {schema}: {stmt[:80]}")
        m = re.search(r"\b(?:to|from) (.+)$", bare)
        grantees = {g.strip().strip('"') for g in m.group(1).replace(" with grant option", "").split(",")} if m else set()
        if not grantees or not grantees <= API:
            problems.append(f"grantees outside PUBLIC/anon/authenticated/service_role: {sorted(grantees)}")
        if kind == "alter default privileges":
            if not re.match(r'alter default privileges for role "?postgres"? in schema public (grant|revoke) ', bare):
                problems.append(f"default privileges not limited to role postgres in schema public: {stmt[:90]}")
            continue
        on = re.search(r"\bon (table|sequence|function) (.+?) (?:to|from) ", bare)
        if not on:
            problems.append(f"no ON TABLE/SEQUENCE/FUNCTION clause: {stmt[:80]}")
            continue
        objects = re.split(r",\s*(?![^()]*\))", on.group(2))
        bad = [o for o in objects if not o.strip().startswith("public.")]
        if bad:
            problems.append(f"objects outside public: {bad[:3]}")
    return problems, kinds


# ---- the staging-like cluster ------------------------------------------------------------------------------------
def acl_statements(role: str, schema: str, objtype: str, acl: str) -> list[str]:
    """ALTER DEFAULT PRIVILEGES statements that recreate one measured pg_default_acl entry item by item (same order)."""
    out = []
    for item in acl.strip("{}").split(","):
        grantee, rest = item.split("=", 1)
        privs, grantor = rest.split("/", 1)
        assert grantor == role, (role, item)
        words = PRIV_WORDS[objtype]
        plain = [words[c] for i, c in enumerate(privs) if c != "*" and privs[i + 1:i + 2] != "*"]
        opt = [words[c] for i, c in enumerate(privs) if c != "*" and privs[i + 1:i + 2] == "*"]
        for group, suffix in ((opt, " with grant option"), (plain, "")):
            if group:
                out.append(f'alter default privileges for role "{role}" in schema "{schema}" grant {", ".join(group)} '
                           f'on {OBJ_WORDS[objtype]} to "{grantee}"{suffix}')
    return out


class Cluster:
    def __init__(self, pg_bin: Path, base: Path, locale: str):
        self.pg_bin, self.base, self.data = pg_bin, base, base / "data"
        subprocess.run([str(pg_bin / "initdb"), "-D", str(self.data), "-U", "supabase_admin", "--auth=trust", "-E", "UTF8",
                        f"--locale={locale}"], check=True, capture_output=True)
        subprocess.run([str(pg_bin / "pg_ctl"), "-D", str(self.data), "-o", f"-c listen_addresses= -k {base}", "-w", "-t", "30",
                        "-l", str(base / "server.log"), "start"], check=True, capture_output=True)

    def dsn(self, user: str = "postgres", db: str = "postgres") -> str:
        return f"host={self.base} user={user} dbname={db}"

    def stop(self) -> None:
        subprocess.run([str(self.pg_bin / "pg_ctl"), "-D", str(self.data), "-m", "immediate", "stop"], capture_output=True, check=False)


def build_baseline(cl: Cluster, measured: dict[str, Any]) -> None:
    acl = {(r[0], r[1], r[2]): r[3] for r in measured["default_acl"]}
    with psycopg.connect(cl.dsn("supabase_admin"), autocommit=True) as su:
        su.execute("create role postgres login createrole createdb replication bypassrls")
        su.execute("alter database postgres owner to postgres")
        su.execute('alter role postgres set search_path = "$user", public, extensions')
        su.execute("create role authenticator login noinherit")
        su.execute("create role supabase_auth_admin login noinherit createrole")
        su.execute("create role dashboard_user nologin createrole createdb replication")
        for s in ("graphql", "graphql_public", "realtime"):
            su.execute(f"create schema {s}")
    with psycopg.connect(cl.dsn(), autocommit=True) as pg:
        for role in ("anon nologin", "authenticated nologin", "service_role nologin bypassrls"):   # as the stub creates them
            pg.execute(f"create role {role}")
        for objtype in ("f", "r", "S"):                              # postgres's public entries, exactly as measured
            for stmt in acl_statements("postgres", "public", objtype, acl[("postgres", "public", objtype)]):
                pg.execute(stmt)
        rehearsal.apply_stub(pg, "2026")                              # its own public default line is now a no-op
        for (role, schema, objtype), text in acl.items():
            if role == "postgres" and schema == "storage":
                for stmt in acl_statements(role, schema, objtype, text):
                    pg.execute(stmt)
    with psycopg.connect(cl.dsn("supabase_admin"), autocommit=True) as su:
        for (role, schema, objtype), text in acl.items():
            if role != "postgres":
                for stmt in acl_statements(role, schema, objtype, text):
                    su.execute(stmt)
        su.execute("grant anon, authenticated, service_role to postgres with inherit true, set true")
        su.execute("grant anon, authenticated, service_role to authenticator")
    with psycopg.connect(cl.dsn(), autocommit=True) as pg:
        with pg.transaction():
            targets.write_staging_marker(pg, "rehearsalxxxxxxxxxxx", bootstrap_id=uuid.UUID("03aafecf-0000-4000-8000-000000000000"),
                                         fingerprint="0" * 64)
        rehearsal.apply_migrations(pg, rehearsal.migration_files())
        with pg.transaction():
            pg.execute("create schema supabase_migrations")
            pg.execute("create table supabase_migrations.schema_migrations (version text not null primary key, "
                       "statements text[], name text)")
            for n in dbcheck.APPLIED_MIGRATIONS:
                v, name = n.split("_", 1)
                pg.execute("insert into supabase_migrations.schema_migrations(version, name) values (%s, %s)",
                           (v, name.removesuffix(".sql")))


# ---- measurements ------------------------------------------------------------------------------------------------
def default_acl(conn: Any) -> list[list[str]]:
    return [list(r) for r in conn.execute(
        "select pg_get_userbyid(defaclrole), coalesce(nullif(defaclnamespace, 0)::regnamespace::text, ''), defaclobjtype::text, "
        "defaclacl::text from pg_default_acl").fetchall()]


def state(conn: Any) -> dict[str, Any]:
    """Everything 009 must not change, plus the grants it does change (for exact-restore comparisons)."""
    grants = ("table_grants", "column_grants", "function_grants")
    counts = {r[0]: conn.execute(f'select count(*) from public."{r[0]}"').fetchone()[0] for r in conn.execute(
        "select relname from pg_class where relnamespace = 'public'::regnamespace and relkind = 'r'").fetchall()}
    return {
        "outside": privprobe.outside_snapshot(conn),
        "catalogue_without_grants": {k: v for k, v in dbcheck.catalogue_snapshot(conn).items() if k not in grants},
        "marker": [list(r) for r in conn.execute("select * from internpilot_env.marker").fetchall()],
        "history": [list(r) for r in conn.execute("select version, name from supabase_migrations.schema_migrations order by 1")],
        "data": {**counts, "auth.users": conn.execute("select count(*) from auth.users").fetchone()[0],
                 "storage.objects": conn.execute("select count(*) from storage.objects").fetchone()[0],
                 "storage.buckets": [list(r) for r in conn.execute("select id, public from storage.buckets order by 1")]},
        "acl": sorted(map(tuple, privileges.acl_snapshot(conn))),
        "default_acl": sorted(map(tuple, default_acl(conn))),
    }


def same(a: Any, b: Any) -> bool:
    return json.dumps(a, sort_keys=True, default=str) == json.dumps(b, sort_keys=True, default=str)


def probes(conn: Any) -> dict[str, dict[str, Any]]:
    out = {r: privprobe.probe(conn, r) for r in ROLES}
    conn.rollback()
    return out


def run_file(dsn: str, path: Path) -> str:
    """Execute one SQL file in a single transaction as postgres; '' on success, else the error."""
    try:
        with psycopg.connect(dsn, autocommit=False) as c:
            c.execute(path.read_text(encoding="utf-8"))
            c.commit()
        return ""
    except psycopg.Error as e:
        return (e.diag.message_primary or str(e)).splitlines()[0]


# ---- the rehearsal -----------------------------------------------------------------------------------------------
def journey(conn: Any) -> list[tuple[str, bool, str]]:
    """The owner's paths that 009 must keep working, as the browser, a stranger, a visitor, the service role and the
    worker (table owner). One transaction, rolled back."""
    A, B = uuid.UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa1"), uuid.UUID("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbb2")
    res: list[tuple[str, bool, str]] = []

    def check(name: str, sql_: str, params: Any = None, *, refused: str | None = None) -> Any:
        conn.execute("savepoint j")
        try:
            row = conn.execute(sql_, params).fetchone() if sql_.lstrip().lower().startswith(("select", "insert", "update")) \
                else conn.execute(sql_, params)
            conn.execute("release savepoint j")
            res.append((name, refused is None, "" if refused is None else "expected a refusal"))
            return row
        except psycopg.Error as e:
            conn.execute("rollback to savepoint j")
            msg = (e.diag.message_primary or str(e)).splitlines()[0]
            res.append((name, refused is not None and refused in msg, msg[:120]))
            return None

    def as_user(u: uuid.UUID | None, role: str = "authenticated") -> None:
        conn.execute("reset role")
        conn.execute(f"set local role {role if u else 'anon'}")
        conn.execute("select set_config('request.jwt.claim.sub', %s, true)", (str(u) if u else "",))
        conn.execute("select set_config('request.jwt.claim.role', %s, true)", ("authenticated" if u else "anon",))

    conn.execute("insert into auth.users(id, email) values (%s, 'a@example.test'), (%s, 'b@example.test')", (A, B))
    conn.execute("insert into public.app_owner(owner_id) values (%s)", (A,))
    as_user(A)
    pid = (check("owner: create_profile_version()", "select public.create_profile_version('{\"tracks\":[\"AI Product\"]}'::jsonb)") or [None])[0]
    fid = (check("owner: insert evidence_facts (column grants) ... returning id",
                 "insert into public.evidence_facts(owner_id, profile_id, category, claim, source_ref) values "
                 "(%s, %s, 'skill', 'Built an agent', 'cv:projects') returning id", (A, pid)) or [None])[0]
    check("owner: update evidence_facts (column grants) ... returning id",
          "update public.evidence_facts set claim = 'Built two agents' where id = %s returning id", (fid,))
    check("owner: fact_origin_trust() (invoker, reads three tables)", "select public.fact_origin_trust(%s)", (fid,))
    sid = (check("owner: upsert_job_source()", "select public.upsert_job_source('greenhouse','examplecorp',true,'{}'::jsonb)") or [None])[0]
    check("owner: update job_sources.config (column grant)", "update public.job_sources set config = '{}'::jsonb where id = %s returning id", (sid,))
    doc = check("owner: register_candidate_document()", "select * from public.register_candidate_document('original_cv','application/pdf',2048,'probe')")
    if doc:
        check("owner: upload to candidate-originals (storage policy reads candidate_documents)",
              "insert into storage.objects(bucket_id, name, owner) values ('candidate-originals', %s, %s) returning id", (doc[1], A))
        check("owner: mark_candidate_document_uploaded()", "select public.mark_candidate_document_uploaded(%s, %s)", (doc[0], "ab" * 32))
    check("owner: enqueue_work_item()", "select public.enqueue_work_item('scan_manual','{}'::jsonb,'scan_manual:gc3')")
    for rel in privileges.WEB_READ_TABLES + privileges.EXPLICIT_AUTHENTICATED_SELECT:
        check(f"owner: read {rel}", f'select count(*) from public."{rel}"')
    seen = check("owner: sees own profile, fact and source", "select (select count(*) from public.candidate_profiles), "
                 "(select count(*) from public.evidence_facts), (select count(*) from public.job_sources)")
    res.append(("owner: counts are 1, 1, 1", bool(seen) and tuple(seen) == (1, 1, 1), str(seen)))
    as_user(B)
    seen = check("stranger: reads", "select (select count(*) from public.candidate_profiles), (select count(*) from public.evidence_facts), "
                 "(select count(*) from public.job_sources), (select count(*) from public.candidate_documents), (select count(*) from public.audit_events)")
    res.append(("stranger: sees no row of the owner's", bool(seen) and tuple(seen) == (0, 0, 0, 0, 0), str(seen)))
    check("stranger: owner function refused", "select public.create_profile_version('{}'::jsonb)", refused="NOT_OWNER")
    if doc:
        check("stranger: cannot upload into the owner's folder", "insert into storage.objects(bucket_id, name, owner) values "
              "('candidate-originals', %s, %s)", (doc[1], B), refused="row-level security")
    check("stranger: no TRUNCATE (RLS would not filter it)", "truncate public.evidence_facts", refused="permission denied")
    as_user(None)
    check("visitor: no table access", "select count(*) from public.candidate_profiles", refused="permission denied")
    check("visitor: is_owner() answers false", "select public.is_owner() = false")
    check("visitor: owner functions not executable", "select public.create_profile_version('{}'::jsonb)", refused="permission denied")
    conn.execute("reset role")
    conn.execute("set local role service_role")
    conn.execute("select set_config('request.jwt.claim.sub', '', true)")
    conn.execute("select set_config('request.jwt.claim.role', 'service_role', true)")
    check("service role: enqueue_system_work()", "select public.enqueue_system_work(%s,'scan_manual','{}'::jsonb,'scan_manual:gc3-svc')", (A,))
    check("service role: log_audit()", "select public.log_audit(%s,'system','scan_completed','job_source',%s,'{}'::jsonb,null)", (A, sid))
    check("service role: no direct table write", "insert into public.jobs(owner_id) values (%s)", (A,), refused="permission denied")
    conn.execute("reset role")
    check("worker (table owner): direct writes unaffected by 009",
          "insert into public.jobs(owner_id, source_id, external_job_id, canonical_key, employer, title, original_url) values "
          "(%s, %s, 'e1', 'fixture:acme:1', 'Acme', 'Intern', 'https://job-boards.greenhouse.io/acme/jobs/1') returning id", (A, sid))
    conn.rollback()
    return res


def rehearse(pg_bin: Path, locale: str, out_file: Path | None) -> int:
    measured = json.loads(MEASURED.read_text())
    expected = json.loads(rehearsal.EXPECTED_BASELINE.read_text(encoding="utf-8"))   # the recorded G-C2 expectation
    base = Path(tempfile.mkdtemp(prefix="gc3-"))
    cl = Cluster(pg_bin, base, locale)
    try:
        build_baseline(cl, measured)
        dsn = cl.dsn()
        with psycopg.connect(dsn) as c:
            info = c.execute("select current_setting('server_version'), (select datcollate from pg_database where datname = "
                             "current_database()), current_user, (select rolsuper from pg_roles where rolname = current_user), "
                             "current_setting('search_path')").fetchone()
            assert info is not None
            EVIDENCE["server"] = {"version": info[0], "collation": info[1], "role": info[2], "superuser": info[3], "search_path": info[4]}
            step(f"cluster: PostgreSQL 17.12, {locale} collation, objects owned and changed by a non-superuser postgres",
                 info[0].startswith("17.12") and info[1] == locale and info[2] == "postgres" and info[3] is False,
                 f"{info[0]}, {info[1]}, {info[2]} superuser={info[3]}, search_path={info[4]}")
            diff = dbcheck.snapshot_diff(expected["catalogue"], dbcheck.catalogue_snapshot(c))
            step("baseline: schema inventory equals the staging S0 (via the rehearsed expectation G-C2 proved equal)", not diff, "; ".join(diff[:2]))
            step("baseline: exact grants of the four roles equal staging's", sorted(map(tuple, privileges.acl_snapshot(c))) ==
                 sorted(map(tuple, expected["acl"])))
            m = {k: v for k, v in privileges.matrix(c).items() if k not in ("server_version_num", "schema")}
            step("baseline: privilege matrix equals staging's (tables, columns, sequences, functions, RLS, policies, role attributes)",
                 same(m, {k: v for k, v in expected["privileges"].items() if k != "schema"}))
            step("baseline: schema public privileges equal staging's (USAGE only)",
                 privileges.matrix(c)["schema"] == measured["public_schema_privileges"])
            ex = privileges.exposures(privileges.matrix(c))
            step("baseline: the 55 exposures are exactly those measured on staging", sorted(ex) == sorted(measured["exposures_after_baseline"]),
                 f"{len(ex)} found")
            step("baseline: every default-privilege entry equals staging's, text for text (24)",
                 sorted(map(tuple, default_acl(c))) == sorted(map(tuple, measured["default_acl"])), f"{len(default_acl(c))} entries")
            roles = [list(r) for r in c.execute("select rolname, rolsuper, rolinherit, rolcreaterole, rolcreatedb, rolcanlogin, "
                                                "rolreplication, rolbypassrls from pg_roles where rolname = any(%s) order by 1",
                                                ([r[0] for r in measured["roles"]],)).fetchall()]
            step("baseline: postgres, anon, authenticated, service_role and authenticator attributes equal staging's",
                 roles == sorted(measured["roles"]), str([r for r in roles if r not in measured["roles"]]))
            step("baseline: grant model is the 2026 picture (TRUNCATE, no SELECT for the browser)", privileges.grant_model(c) == "2026")
            c.rollback()
            s0 = state(c)
            c.rollback()
            p0 = probes(c)
        for path in (P009, R009):
            problems, kinds = review(path)
            EVIDENCE[f"static_{path.stem}"] = kinds
            step(f"static review of {path.name}: only GRANT/REVOKE on public objects, postgres's defaults in public, read-only "
                 "DO blocks; no Supabase schema", not problems, f"{kinds}" + (f" PROBLEMS: {problems[:3]}" if problems else ""))
        with psycopg.connect(dsn) as c:
            bad = [privprobe.compare(p0[r], privprobe.declared(c, r)) for r in ROLES]
            c.rollback()
        step("before 009: every role's observed privileges equal the catalogue (statement by statement)", not any(bad), str(bad)[:200])
        EVIDENCE["observed_before"] = p0
        t0 = time.monotonic()
        err = run_file(dsn, P009)
        EVIDENCE["apply_seconds"] = round(time.monotonic() - t0, 3)
        step("009 applied by postgres (not a superuser) in one transaction; its own self-check passed", not err, err or
             f"{EVIDENCE['apply_seconds']} s")
        with psycopg.connect(dsn) as c:
            aud = privileges.audit(privileges.matrix(c), privileges.TARGET_009)
            step("after 009: the measured matrix is exactly TARGET_009 (audit empty)", not aud, "; ".join(aud[:3]))
            ex = privileges.exposures(privileges.matrix(c))
            step("after 009: only the accepted exposure remains", ex == list(privileges.ACCEPTED_EXPOSURES_009), str(ex))
            step("after 009: grant model is '009'", privileges.grant_model(c) == "009")
            c.rollback()
            s1 = state(c)
            c.rollback()
            p1 = probes(c)
            bad = [privprobe.compare(p1[r], privprobe.declared(c, r)) + privprobe.compare(p1[r], privprobe.target_009(r, c)) for r in ROLES]
            c.rollback()
        EVIDENCE["observed_after"] = p1
        recorded = sorted(map(tuple, json.loads((ROOT / "agents/src/internpilot/data/acl_after_009_2026.json").read_text())))
        step("after 009: the exact grants equal the recorded result the hosted dry run plans with (acl_after_009_2026.json)",
             s1["acl"] == recorded, f"{len(s1['acl'])} grants")
        step("after 009: every role's observed privileges equal the catalogue and the 009 target", not any(bad), str(bad)[:200])
        risky = [f"{r} {p} on {t}" for r in ROLES for t, ps in p1[r]["tables"].items() for p in ps
                 if p in ("INSERT", "UPDATE", "DELETE", "TRUNCATE", "REFERENCES", "TRIGGER", "MAINTAIN")]
        step("after 009: no role can TRUNCATE, LOCK, REINDEX, reference, trigger or write any table directly; no sequence use",
             not risky and not any(p1[r]["lock_access_exclusive"] for r in ROLES)
             and not any(v for r in ROLES for v in p1[r]["sequences"].values()), str(risky[:4]))
        ineff = {r: p1[r]["ineffective"] for r in ROLES if p1[r]["ineffective"]}
        EVIDENCE["ineffective_after"] = ineff
        step("after 009: unusable grants are only the two service_role leftovers of 004-006",
             set(ineff) == {"service_role"} and len(ineff["service_role"]) == 2, str(ineff))
        d1 = privprobe.snapshot_differences(s0["outside"], s1["outside"])
        step("after 009: nothing outside public changed (schemas, other schemas' objects and grants, other default privileges, "
             "roles, memberships, policies)", not d1, "; ".join(d1[:3]))
        step("after 009: catalogue unchanged apart from grants; marker, migration history and data unchanged",
             all(same(s0[k], s1[k]) for k in ("catalogue_without_grants", "marker", "history", "data")))
        public_rows = {r[2]: r[3] for r in s1["default_acl"] if r[0] == "postgres" and r[1] == "public"}
        others0 = [r for r in s0["default_acl"] if not (r[0] == "postgres" and r[1] == "public")]
        others1 = [r for r in s1["default_acl"] if not (r[0] == "postgres" and r[1] == "public")]
        EVIDENCE["public_defaults_after_009"] = public_rows
        step("after 009: postgres's public defaults keep only the owner (as staging will show); the other 21 entries unchanged",
             public_rows == AFTER_009_PUBLIC_DEFAULTS and others0 == others1, str(public_rows))
        with psycopg.connect(dsn) as c:
            j = journey(c)
        EVIDENCE["journey_after_009"] = j
        failed = [f"{n}: {d}" for n, ok, d in j if not ok]
        step(f"after 009: owner journey works; stranger, visitor and service role are refused where they must be ({len(j)} checks)",
             not failed, "; ".join(failed[:3]))
        err = run_file(dsn, R009)
        step("rollback applied by postgres in one transaction", not err, err)
        with psycopg.connect(dsn) as c:
            s2 = state(c)
            c.rollback()
            p2 = probes(c)
            ex2 = privileges.exposures(privileges.matrix(c))
            c.rollback()
        step("after rollback: exact grants, all 24 default-privilege entries (text for text) and everything outside public equal the "
             "baseline", same(s2, s0), "; ".join(privprobe.snapshot_differences(s0["outside"], s2["outside"])[:2]))
        step("after rollback: the same 55 exposures and the same observed behaviour as before 009",
             sorted(ex2) == sorted(measured["exposures_after_baseline"]) and not any(privprobe.compare(p2[r], p0[r]) for r in ROLES))
        e1, e2 = run_file(dsn, P009), run_file(dsn, P009)
        with psycopg.connect(dsn) as c:
            s3 = state(c)
        step("009 is re-runnable: applied twice, the second run changes nothing", not e1 and not e2 and same(s3, s1), e1 or e2)
        e1, e2 = run_file(dsn, R009), run_file(dsn, R009)
        with psycopg.connect(dsn) as c:
            s4 = state(c)
        step("the rollback is re-runnable: applied twice, the baseline both times", not e1 and not e2 and same(s4, s0), e1 or e2)
        with psycopg.connect(cl.dsn("supabase_admin"), autocommit=True) as su:
            su.execute("grant pg_read_all_data to anon")
        err = run_file(dsn, P009)
        with psycopg.connect(dsn) as c:
            s5 = state(c)
        with psycopg.connect(cl.dsn("supabase_admin"), autocommit=True) as su:
            su.execute("revoke pg_read_all_data from anon")
        step("atomic: when anon inherits pg_read_all_data, 009's self-check refuses and the whole file rolls back",
             "POSTCHECK" in err and same({k: v for k, v in s5.items() if k != "outside"}, {k: v for k, v in s0.items() if k != "outside"}),
             err[:100])
        with psycopg.connect(dsn, autocommit=True) as c:
            c.execute("create database gc3_empty")
        empty = cl.dsn(db="gc3_empty")
        e1, e2 = run_file(empty, P009), run_file(empty, R009)
        step("009 and its rollback refuse a database without the 001-006 objects (precondition), changing nothing",
             "PRECONDITION" in e1 and "PRECONDITION" in e2, f"{e1[:60]} | {e2[:60]}")
        with psycopg.connect(dsn, autocommit=True) as c:
            c.execute("drop database gc3_empty")
        with psycopg.connect(dsn) as c:
            final = state(c)
        step("end state: the staging-like baseline, exactly as built", same(final, s0))
    finally:
        cl.stop()
        shutil.rmtree(base, ignore_errors=True)
    failed_steps = [s["step"] for s in STEPS if not s["ok"]]
    summary = {"passed": len(STEPS) - len(failed_steps), "failed": len(failed_steps), "steps": STEPS, "evidence": EVIDENCE}
    if out_file:
        out_file.write_text(json.dumps(summary, indent=1, default=str) + "\n", encoding="utf-8")
    print(f"## {summary['passed']} passed, {summary['failed']} failed" + (f": {failed_steps}" if failed_steps else ""))
    return 0 if not failed_steps else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--pg-bin", required=True, help="PostgreSQL 17 bin directory (initdb, pg_ctl)")
    ap.add_argument("--locale", default="en_US.UTF-8", help="cluster locale (staging sorts text like en_US.UTF-8)")
    ap.add_argument("--out", help="write the summary and evidence as JSON")
    a = ap.parse_args(argv)
    return rehearse(Path(a.pg_bin), a.locale, Path(a.out) if a.out else None)


if __name__ == "__main__":
    sys.exit(main())
