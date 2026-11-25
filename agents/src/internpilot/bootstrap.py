"""Staging marker bootstrap and its rollback (P4.4 G-C0, executed in G-C1 only on "EXECUTE STAGING BOOTSTRAP").

The marker lets every later staging command prove, on the database itself, that it is connected to the approved
disposable project: one row in ``internpilot_env.marker`` holding the project ref, a bootstrap id and the server
fingerprint (SHA-256 of the cluster's system identifier). It cannot exist before the project's first write, so it is
created by this narrowly scoped procedure, which writes nothing unless the database first proves, inside the same
transaction, that it is

* the approved endpoint (host, port, user, database, TLS: ``assert_connected_as``),
* the approved cluster (server fingerprint equal to the one the owner typed, recorded read-only in G-B),
* untouched: no marker, no migration history, nothing in ``public``, no policies, buckets, objects or users, only
  Supabase's own event triggers, and the default privileges measured in G-B (the rehearsal's 2026 profile).

Then, in that one transaction: the marker schema, table and row (``targets.MARKER_DDL``), no privilege for PUBLIC or
the Data API roles, row-level security on, and a post-check of all of the above. Any failed check rolls everything
back. A dry run (the default) is a READ ONLY transaction that runs the identity and emptiness checks only.

The rollback removes only the marker this bootstrap created (matching bootstrap id, project ref and server
fingerprint) and only while nothing else exists: no migration history, nothing in ``public``. After the G-C2 baseline
there is no rollback of the marker; the recovery is a new disposable project.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from collections.abc import Callable
from typing import Any

from psycopg import pq

from internpilot import dbcheck
from internpilot.targets import (
    MARKER_DDL,
    MARKER_INSERT_SQL,
    STAGING_MARKER,
    LocalTarget,
    StagingTarget,
    TargetRefused,
    assert_connected_as,
    assert_local_connection,
    marker_revoke_statements,
    server_fingerprint,
    staging_state,
    write_staging_marker,
)

Check = tuple[str, bool, str]
Report = Callable[[str, bool, str], bool]

ADVISORY_KEY = 7_311_904_204_137_046_016          # one fixed key: two bootstraps or rollbacks never run at once
SUPABASE_EVENT_TRIGGERS = frozenset({              # measured on the staging project in G-B (read-only)
    "issue_graphql_placeholder", "issue_pg_cron_access", "issue_pg_graphql_access", "issue_pg_net_access",
    "pgrst_ddl_watch", "pgrst_drop_watch"})
API_ROLES = ("anon", "authenticated", "service_role")
MARKER_OBJECTS = frozenset({("marker", "r"), ("marker_pkey", "i"), ("marker_bootstrap_id_key", "i")})
TABLE_PRIVS = ("SELECT", "INSERT", "UPDATE", "DELETE", "TRUNCATE", "REFERENCES", "TRIGGER")
MARKER_DDL_SHA256 = hashlib.sha256(MARKER_DDL.encode()).hexdigest()


def _one(conn: Any, sql: str, args: Any = None) -> Any:
    row = conn.execute(sql, args).fetchone()
    return row[0] if row else None


def expected_default_grants(conn: Any) -> list[list[str]]:
    """The API roles' default privileges on new tables in public that the G-B measurement found (and the 2026
    rehearsal profile reproduces): TRUNCATE, REFERENCES, TRIGGER and, on PostgreSQL 17, MAINTAIN; nothing on new
    sequences or functions."""
    privs = ["REFERENCES", "TRIGGER", "TRUNCATE"] + (["MAINTAIN"] if int(_one(conn, "show server_version_num")) >= 170000 else [])
    return sorted([["r", role, p] for role in API_ROLES for p in privs])


def default_grants(conn: Any) -> list[list[str]]:
    rows = conn.execute("""
        select d.defaclobjtype::text, coalesce(r.rolname, 'public'), x.privilege_type
          from pg_default_acl d cross join lateral aclexplode(d.defaclacl) x left join pg_roles r on r.oid = x.grantee
         where d.defaclnamespace = 'public'::regnamespace and d.defaclrole = 'postgres'::regrole
           and (x.grantee = 0 or r.rolname = any(%s))""", (list(API_ROLES),)).fetchall()
    return sorted([list(r) for r in rows])


def emptiness_checks(conn: Any, *, marker: str = "absent") -> list[Check]:
    """The database is untouched. marker='absent': no internpilot_env at all (before the bootstrap); 'only': the
    schema holds exactly the marker table and its two indexes (after the bootstrap, before the baseline)."""
    out: list[Check] = []
    nsp = _one(conn, "select oid from pg_namespace where nspname = 'internpilot_env'")
    if marker == "absent":
        out.append(("no internpilot_env schema (no marker, no earlier bootstrap)", nsp is None, "present" if nsp else "absent"))
    else:
        objs = {(r[0], r[1]) for r in conn.execute(
            "select relname, relkind::text from pg_class where relnamespace = 'internpilot_env'::regnamespace").fetchall()} if nsp else set()
        other = int(_one(conn, """select (select count(*) from pg_proc where pronamespace = 'internpilot_env'::regnamespace)
                                       + (select count(*) from pg_type t where t.typnamespace = 'internpilot_env'::regnamespace
                                            and t.typrelid = 0 and t.typelem = 0)""") or 0) if nsp else 0
        out.append(("internpilot_env holds exactly the marker table and its two indexes",
                    objs == MARKER_OBJECTS and other == 0, f"{sorted(objs)} + {other} other"))
    hist_tbl = _one(conn, "select to_regclass('supabase_migrations.schema_migrations') is not null")
    rows = int(_one(conn, "select count(*) from supabase_migrations.schema_migrations") or 0) if hist_tbl else 0
    out.append(("no migration history", rows == 0, f"{rows} row(s)" + ("" if hist_tbl else ", no history table")))
    counts = conn.execute("""
        select (select count(*) from pg_class where relnamespace = 'public'::regnamespace),
               (select count(*) from pg_proc where pronamespace = 'public'::regnamespace),
               (select count(*) from pg_type t where t.typnamespace = 'public'::regnamespace and t.typrelid = 0
                  and t.typelem = 0),
               (select count(*) from pg_policies),
               (select count(*) from pg_trigger t join pg_class c on c.oid = t.tgrelid
                 where c.relnamespace = 'public'::regnamespace)""").fetchone()
    out.append(("public schema is empty: no tables, views, sequences, functions or types", counts[:3] == (0, 0, 0),
                f"relations={counts[0]} functions={counts[1]} types={counts[2]}"))
    out.append(("no row-level security policies anywhere (none existed in G-B)", counts[3] == 0, f"{counts[3]} policies"))
    storage = {}
    for name, sql in (("buckets", "select count(*) from storage.buckets"), ("objects", "select count(*) from storage.objects"),
                      ("auth users", "select count(*) from auth.users")):
        reg = sql.rsplit(" ", 1)[-1]
        storage[name] = int(_one(conn, sql) or 0) if _one(conn, "select to_regclass(%s) is not null", (reg,)) else 0
    out.append(("no storage buckets, no storage objects, no auth users", not any(storage.values()),
                ", ".join(f"{k}={v}" for k, v in storage.items())))
    evt = {r[0] for r in conn.execute("select evtname from pg_event_trigger").fetchall()}
    out.append(("event triggers are only Supabase's own (as measured in G-B)", evt <= SUPABASE_EVENT_TRIGGERS,
                f"unexpected: {sorted(evt - SUPABASE_EVENT_TRIGGERS)}" if evt - SUPABASE_EVENT_TRIGGERS else f"{len(evt)} known"))
    got, want = default_grants(conn), expected_default_grants(conn)
    out.append(("default privileges in public are those measured in G-B (TRUNCATE, REFERENCES, TRIGGER, MAINTAIN only)",
                got == want, "as expected" if got == want else f"found {got}"))
    alltables = [r[0] for r in conn.execute("select pubname from pg_publication where puballtables").fetchall()]
    out.append(("no publication covers all tables (the marker and application tables stay unpublished)", not alltables,
                ", ".join(alltables)))
    return out


STORAGE_POLICY_CHECK = ("the connecting role may create policies on storage.objects (owner, member of the owning role, "
                        "or Supabase's supautils policy grants)")


def storage_policy_capability(conn: Any) -> tuple[bool, str]:
    """CREATE/DROP POLICY on storage.objects (002, 004) needs ownership: the owner, a member of the owning role, or, on
    Supabase, a grant in the supautils extension's `supautils.policy_grants` setting (role -> tables whose policies it
    may manage without owning them). Read-only; only this role's own entry is read and reported, as table names."""
    def one(sql: str) -> Any:
        try:
            with conn.transaction():
                return _one(conn, sql)
        except Exception:  # noqa: BLE001 - a missing table or setting means "not available"
            return None

    owner = one("select pg_get_userbyid(relowner) from pg_class where oid = 'storage.objects'::regclass")
    member = bool(one("select pg_has_role(current_user, relowner, 'USAGE') from pg_class where oid = 'storage.objects'::regclass"))
    me = one("select current_user")
    raw = one("select current_setting('supautils.policy_grants', true)")
    listed, state = False, "not set"
    if raw:
        try:
            tables = (json.loads(raw) or {}).get(me) or []
            listed = "storage.objects" in tables
            state = f"storage.objects {'listed' if listed else 'not listed'} for {me} ({len(tables)} table(s))"
        except (ValueError, AttributeError):
            state = "present but not readable as JSON"
    try:
        with conn.transaction():
            names = [r[0] for r in conn.execute("select name from pg_settings where name like 'supautils.%' order by 1").fetchall()]
    except Exception:  # noqa: BLE001 - diagnosis only
        names = []
    return member or listed, (f"owner {owner}; member of the owner role: {member}; supautils policy grants: {state}; "
                              f"supautils settings present: {', '.join(n.split('.', 1)[1] for n in names) or 'none'}")


def baseline_capability_checks(conn: Any) -> list[Check]:
    """What 001-006 need from the connecting role on a Supabase project, read-only: create policies on storage.objects
    (002, 004: only the table's owner or a member of the owning role may), insert the three buckets (002), reference
    auth.users (001), call auth.uid() and storage.foldername() (policies), and pgcrypto already installed outside
    public (001's `create extension if not exists` then changes nothing). Informational in the bootstrap dry run,
    blocking before the baseline."""
    def ok(sql: str, *args: Any) -> bool:
        try:
            with conn.transaction():
                return bool(_one(conn, sql, args or None))
        except Exception:  # noqa: BLE001 - a missing object or a refused catalogue read both mean "no"
            return False

    may_create, how = storage_policy_capability(conn)
    return [
        (STORAGE_POLICY_CHECK, may_create, how),
        ("the connecting role may insert storage buckets", ok("select has_table_privilege('storage.buckets', 'INSERT')"), ""),
        ("the connecting role may reference auth.users (foreign keys)", ok("select has_table_privilege('auth.users', 'REFERENCES')"), ""),
        ("auth.uid() and storage.foldername(text) exist",
         ok("select to_regprocedure('auth.uid()') is not null and to_regprocedure('storage.foldername(text)') is not null"), ""),
        ("pgcrypto is installed, outside public",
         ok("select exists (select 1 from pg_extension where extname = 'pgcrypto' and extnamespace <> 'public'::regnamespace)"), ""),
    ]


def marker_privilege_checks(conn: Any) -> list[Check]:
    out: list[Check] = []
    present = ["public", *[r for r in API_ROLES if _one(conn, "select 1 from pg_roles where rolname = %s", (r,))]]
    for role in present:
        schema = [p for p in ("USAGE", "CREATE") if _one(conn, "select has_schema_privilege(%s, 'internpilot_env', %s)", (role, p))]
        table = [p for p in TABLE_PRIVS if _one(conn, "select has_table_privilege(%s, 'internpilot_env.marker', %s)", (role, p))]
        cols = _one(conn, "select has_any_column_privilege(%s, 'internpilot_env.marker', 'SELECT, INSERT, UPDATE, REFERENCES')", (role,))
        out.append((f"{role}: no privilege on the marker schema or table", not (schema or table or cols),
                    f"schema={schema} table={table} columns={bool(cols)}"))
    rls = _one(conn, "select relrowsecurity from pg_class where oid = 'internpilot_env.marker'::regclass")
    out.append(("row-level security is on for the marker table", rls is True, str(rls)))
    pub = int(_one(conn, "select count(*) from pg_publication_tables where schemaname = 'internpilot_env'") or 0)
    out.append(("the marker is in no publication", pub == 0, f"{pub}"))
    return out


def api_role_isolation_checks(conn: Any) -> list[Check]:
    """The marker stays out of reach of the Data API roles only if they cannot inherit access: no membership in the
    owner role or in the predefined roles that read or write every table, and no schema-wide default privileges that
    would hand them a new table in a new schema."""
    out: list[Check] = []
    present = [r for r in API_ROLES if _one(conn, "select 1 from pg_roles where rolname = %s", (r,))]
    broad = [g for g in ("postgres", "pg_read_all_data", "pg_write_all_data")
             if _one(conn, "select 1 from pg_roles where rolname = %s", (g,))]
    for role in present:
        inherited = [g for g in broad if _one(conn, "select pg_has_role(%s, %s, 'USAGE')", (role, g))]
        out.append((f"{role} inherits nothing from {', '.join(broad)}", not inherited, ", ".join(inherited) or "none"))
    glob = int(_one(conn, """
        select count(*) from pg_default_acl d cross join lateral aclexplode(d.defaclacl) x
         where d.defaclrole = 'postgres'::regrole and d.defaclnamespace = 0 and d.defaclobjtype in ('r', 'S')
           and (x.grantee = 0 or x.grantee in (select oid from pg_roles where rolname = any(%s)))""", (list(API_ROLES),)) or 0)
    out.append(("no schema-wide default privileges give PUBLIC or the API roles new tables or sequences of postgres",
                glob == 0, f"{glob} entries"))
    return out


def planned_marker_sql(conn: Any, marker_ref: str, fingerprint: str | None) -> str:
    """The statements the execute step runs, in order, with this project's values (the bootstrap id is generated at
    execution). Built from the same constants and helper the execute step uses."""
    values = (f"'{STAGING_MARKER}'", f"'{marker_ref}'", "'<new uuid, generated at execution>'", f"'{fingerprint}'")
    insert = MARKER_INSERT_SQL.replace("%s", "{}").format(*values)
    lines = [MARKER_DDL.strip(), *[s + ";" for s in marker_revoke_statements(conn)], insert + ";"]
    return "\n".join(lines) + "\n"


def _no_write_proof(conn: Any, read_only: str | None, snapshot: Callable[[Any], Any] | None, ev: dict[str, Any]) -> list[Check]:
    """For a dry run: the server's own confirmation that nothing was written by this transaction."""
    out: list[Check] = [("the dry run ran in one READ ONLY transaction (the server refuses any write)", read_only == "on",
                         f"transaction_read_only={read_only}")]
    if snapshot is not None:
        after = dbcheck.snapshot_digest(snapshot(conn))
        ev["snapshot_digest_after"] = after
        name = ("catalogue, roles, extensions, policies, default privileges, event triggers, publications, buckets, "
                "objects and users identical before and after")
        out.append((name, after == ev.get("snapshot_digest_before"), after[:16]))
    xid = _one(conn, "select txid_current_if_assigned()")
    ev["txid_assigned"] = xid
    out.append(("no transaction id was assigned: nothing was written", xid is None, f"txid_current_if_assigned={xid}"))
    ev["dry_run_no_write"] = [list(c) for c in out]
    return out


def _report_all(check: Report, checks: list[Check]) -> bool:
    """Report every check (no short-circuit: the owner sees all of them), then decide."""
    results = [check(*c) for c in checks]
    return all(results)


def _begin(conn: Any, *, write: bool) -> None:
    if conn.autocommit:
        raise TargetRefused("the bootstrap needs a connection with autocommit off (one transaction)")
    if conn.info.transaction_status != pq.TransactionStatus.IDLE:
        conn.rollback()                            # end the read-only identity queries of the caller; nothing was written
    conn.read_only = not write                     # takes effect at BEGIN: a dry run cannot write, the server enforces it
    conn.execute("set local lock_timeout = '5s'")
    conn.execute("set local statement_timeout = '120s'")
    conn.execute("set local idle_in_transaction_session_timeout = '300s'")
    if not _one(conn, "select pg_try_advisory_xact_lock(%s)", (ADVISORY_KEY,)):
        raise TargetRefused("another bootstrap or rollback holds the lock on this database; nothing was done")


def identity_checks(conn: Any, target: LocalTarget | StagingTarget, expected_fingerprint: str) -> list[Check]:
    out: list[Check] = []
    if isinstance(target, StagingTarget):
        assert_connected_as(conn, target)                            # raises: wrong endpoint or no TLS
        out.append(("connected to exactly the approved endpoint over TLS (host, port, user, database)", True, target.label()))
        vnum = int(_one(conn, "show server_version_num"))
        out.append(("PostgreSQL 17 or later (as measured in G-B)", vnum >= 170000, str(_one(conn, "show server_version"))))
    else:
        assert_local_connection(conn)
        out.append(("the server confirms it is on this machine (local rehearsal)", True, target.label()))
    fp = server_fingerprint(conn)
    out.append(("server fingerprint equals the expected value (SHA-256 of the cluster's system identifier)",
                fp is not None and fp == expected_fingerprint.strip().lower(),
                f"{(fp or 'not readable')[:16]}… expected {expected_fingerprint[:16]}…"))
    out.append(("not a read replica", _one(conn, "select pg_is_in_recovery()") is False, ""))
    return out


def bootstrap(conn: Any, target: LocalTarget | StagingTarget, marker_ref: str, *, expected_fingerprint: str,
              execute: bool, check: Report, say: Callable[[str], None],
              snapshot: Callable[[Any], Any] | None = None) -> dict[str, Any]:
    """Dry run (execute=False): READ ONLY transaction, identity and emptiness checks, the exact statements the execute
    step would run, and the server's proof that nothing was written. Execute: the same checks, then the marker, then
    the post-checks, all in one transaction that commits only if every check passed. Returns evidence (no secrets)."""
    ev: dict[str, Any] = {"marker_ddl_sha256": MARKER_DDL_SHA256, "execute": execute, "committed": False}
    _begin(conn, write=execute)
    try:
        read_only = _one(conn, "select current_setting('transaction_read_only')")
        if snapshot is not None:
            before = snapshot(conn)
            ev.update(snapshot_before=before, snapshot_digest_before=dbcheck.snapshot_digest(before))
        pre = (identity_checks(conn, target, expected_fingerprint) + api_role_isolation_checks(conn)
               + emptiness_checks(conn, marker="absent"))
        ok = _report_all(check, pre)
        ev["prechecks"] = [list(c) for c in pre]
        if ok:
            caps = baseline_capability_checks(conn)
            ev["baseline_capabilities"] = [list(c) for c in caps]
            for name, good, _ in caps:                   # notes only here: they decide G-C2, not this bootstrap
                say(f"  note (for the baseline): [{'yes' if good else 'NO'}] {name}")
        else:
            say("REFUSED: the database is not the approved, untouched project; nothing was written")
            ev["refused"] = "precheck failed"
        if not execute:
            if ok:
                planned = planned_marker_sql(conn, marker_ref, server_fingerprint(conn))
                ev["planned_sql"] = planned
                say("  dry run: the execute step would run exactly these statements in one transaction, then the "
                    "post-checks (commit only if all pass):")
                for line in planned.strip().splitlines():
                    say("    " + line)
                say("  (the owner's instruction 'EXECUTE STAGING BOOTSTRAP' is needed for --execute-bootstrap)")
            _report_all(check, _no_write_proof(conn, read_only, snapshot, ev))
            return ev
        if not ok:
            return ev
        fp = server_fingerprint(conn)
        bid = write_staging_marker(conn, marker_ref, bootstrap_id=uuid.uuid4(), fingerprint=fp)
        state, info = staging_state(conn)
        post = [("the database now identifies itself as this staging project",
                 state == "marked" and info.get("marker_ref") == marker_ref and info.get("bootstrap_id") == str(bid)
                 and info.get("marker_fingerprint") == fp, f"state={state} rows={info.get('marker_rows')}")]
        post += marker_privilege_checks(conn) + api_role_isolation_checks(conn) + emptiness_checks(conn, marker="only")
        ev["postchecks"] = [list(c) for c in post]
        if not _report_all(check, post):
            say("REFUSED: a post-check failed; the transaction is rolled back and nothing was written")
            ev["refused"] = "postcheck failed"
            return ev
        conn.commit()
        ev.update(committed=True, bootstrap_id=str(bid), server_fingerprint=fp)
        say(f"  committed: marker created, bootstrap id {bid} (needed for --phase rollback-marker)")
        return ev
    finally:
        if not ev["committed"]:
            conn.rollback()


def rollback(conn: Any, target: LocalTarget | StagingTarget, marker_ref: str, *, bootstrap_id: str,
             expected_fingerprint: str, execute: bool, check: Report, say: Callable[[str], None],
             snapshot: Callable[[Any], Any] | None = None) -> dict[str, Any]:
    """Remove exactly the marker this bootstrap created, while nothing else has been written."""
    ev: dict[str, Any] = {"execute": execute, "committed": False, "bootstrap_id": bootstrap_id}
    try:
        wanted = str(uuid.UUID(bootstrap_id))
    except ValueError as e:
        raise TargetRefused("--bootstrap-id is not a UUID") from e
    _begin(conn, write=execute)
    try:
        read_only = _one(conn, "select current_setting('transaction_read_only')")
        if snapshot is not None:
            before = snapshot(conn)
            ev.update(snapshot_digest_before=dbcheck.snapshot_digest(before))
        state, info = staging_state(conn)
        pre = identity_checks(conn, target, expected_fingerprint)
        pre.append(("the database carries exactly one staging marker", state == "marked", f"state={state}"))
        pre.append(("the marker names this project", info.get("marker_ref") == marker_ref, ""))
        pre.append(("the marker was created by this bootstrap (bootstrap id matches)", info.get("bootstrap_id") == wanted, ""))
        pre.append(("the marker records this server's fingerprint", info.get("marker_fingerprint") == server_fingerprint(conn), ""))
        pre += emptiness_checks(conn, marker="only")
        ev["prechecks"] = [list(c) for c in pre]
        ok = _report_all(check, pre)
        if not ok:
            say("REFUSED: this is not the marker of that bootstrap on an otherwise untouched project; nothing was removed")
            ev["refused"] = "precheck failed"
        if not execute:
            if ok:
                ev["planned_sql"] = "drop table internpilot_env.marker;\ndrop schema internpilot_env;\n"
                say("  dry run: would run, in one transaction: drop table internpilot_env.marker; drop schema "
                    "internpilot_env; (RESTRICT, no CASCADE: nothing else can be dropped)")
            _report_all(check, _no_write_proof(conn, read_only, snapshot, ev))
            return ev
        if not ok:
            return ev
        conn.execute("drop table internpilot_env.marker")
        conn.execute("drop schema internpilot_env")              # RESTRICT: fails if anything else is in it
        state, _ = staging_state(conn)
        post = [("the marker schema is gone and the database is empty again",
                 state == "empty" and _one(conn, "select to_regnamespace('internpilot_env')") is None, f"state={state}")]
        ev["postchecks"] = [list(c) for c in post]
        if not _report_all(check, post):
            ev["refused"] = "postcheck failed"
            return ev
        conn.commit()
        ev["committed"] = True
        say("  committed: the marker created by this bootstrap was removed; nothing else was touched")
        return ev
    finally:
        if not ev["committed"]:
            conn.rollback()
