"""Read-only checks and records for the live rollout (P4.5, docs/v2/31, sections 7 to 9).

The staging validator could assume a new, empty project of the 2026 kind. The live project is none of these, so the
live tool measures instead of assuming. This module holds what the staging tools never needed:

* who owns each object in ``public`` (the migrations run as one role and can change only what it owns);
* the triggers on Supabase's two storage tables (the open point of docs/v2/23, section 13.1) and what 008 would meet;
* the stored files by count against 008's limits, and the documents per status (what 008's delete policy covers);
* whether the system is quiet: no queued work, no worker session, no live source;
* a data record in counts and digests only. Values never leave the database;
* "structure" and "data" kept apart: structure must equal the last recorded state exactly, data is recorded;
* what proposal 009 leaves of the default privileges, computed from the entries as they were read;
* a rollback of 009 generated from this project's own grants (the committed one is for a 2026-default project only).

Nothing here writes. Every function takes an open connection and runs SELECT statements only.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable
from typing import Any

import psycopg
import psycopg.sql

from internpilot import dbcheck, privileges, privprobe

Check = tuple[str, bool, str]
API_ROLES = ("anon", "authenticated", "service_role")
WORKER_APP = "internpilot-worker"                      # the worker's application_name (internpilot.db.connect)
LIVE_PROVIDERS = ("greenhouse", "lever", "gmail_alert", "career_page")
DATA_KEYS = ("storage_objects", "auth_users")          # the parts of the validator's whole-database snapshot that are data
STATE_PARTS = ("history", "whole", "catalogue", "acl", "default_acl", "outside", "buckets", "owners", "storage_triggers",
               "roles")
STORAGE_TABLES = ("objects", "buckets")
LIMIT_COLUMNS = ("file_size_limit", "allowed_mime_types")
_TG_ROW, _TG_BEFORE, _TG_INSERT, _TG_DELETE, _TG_UPDATE, _TG_TRUNCATE, _TG_INSTEAD = 1, 2, 4, 8, 16, 32, 64


def _rows(conn: Any, sql: Any, args: Any = None) -> list[list[Any]]:
    return [list(r) for r in conn.execute(sql, args).fetchall()]


def _one(conn: Any, sql: str, args: Any = None) -> Any:
    row = conn.execute(sql, args).fetchone()
    return row[0] if row else None


def _optional(conn: Any, sql: Any, args: Any = None) -> Any:
    """Rows, or a note when a table, column or privilege is missing. A savepoint keeps the session usable."""
    try:
        with conn.transaction():
            return _rows(conn, sql, args)
    except psycopg.Error as e:
        return {"unavailable": type(e).__name__}


def normal(obj: Any) -> Any:
    """The JSON form of a record: what a file holds after it is written and read back (tuples become lists)."""
    return json.loads(json.dumps(obj, default=str))


def digest(obj: Any) -> str:
    return hashlib.sha256(json.dumps(normal(obj), sort_keys=True, separators=(",", ":")).encode()).hexdigest()


# ---- ownership and roles --------------------------------------------------------------------------------------------
def object_owners(conn: Any, schema: str = "public") -> list[list[str]]:
    """[kind, name, owner] for every table, view, sequence and function of the schema (extension members left out)."""
    return _rows(conn, """
        select 'relation ' || c.relkind::text, c.relname::text, pg_get_userbyid(c.relowner)::text from pg_class c
         where c.relnamespace = %(s)s::regnamespace and c.relkind in ('r','p','v','m','S')
        union all
        select 'function', p.oid::regprocedure::text, pg_get_userbyid(p.proowner)::text from pg_proc p
         where p.pronamespace = %(s)s::regnamespace and """ + privileges.NOT_EXTENSION_MEMBER + """
        order by 1, 2""", {"s": schema})


def not_owned_by(owners: Iterable[Iterable[Any]], role: str) -> list[str]:
    return [f"{kind} {name} ({owner})" for kind, name, owner in owners if owner != role]


def role_facts(conn: Any) -> dict[str, Any]:
    """The connecting role and the API roles: attributes, and whether the connecting role may switch into each."""
    me = str(_one(conn, "select current_user"))
    attrs = {r[0]: {"superuser": r[1], "bypassrls": r[2], "createrole": r[3], "inherit": r[4], "login": r[5]}
             for r in _rows(conn, "select rolname, rolsuper, rolbypassrls, rolcreaterole, rolinherit, rolcanlogin from pg_roles "
                                  "where rolname = any(%s) order by 1", ([me, "authenticator", *API_ROLES],))}
    may_set = {r: bool(_one(conn, "select pg_has_role(current_user, %s, 'SET')", (r,))) for r in API_ROLES if r in attrs}
    return {"current_user": me, "session_user": str(_one(conn, "select session_user")), "attributes": attrs,
            "may_set_role": may_set}


# ---- storage ----------------------------------------------------------------------------------------------------------
def storage_triggers(conn: Any) -> list[dict[str, Any]]:
    """Every trigger on storage.objects and storage.buckets: when it fires, on which columns, which function it calls
    (with a digest of that function's source), and its definition as PostgreSQL prints it."""
    rows = _optional(conn, """
        select c.relname::text, t.tgname::text, t.tgenabled::text, t.tgtype::int,
               coalesce((select array_agg(a.attname::text order by a.attname) from unnest(t.tgattr::int2[]) k
                           join pg_attribute a on a.attrelid = t.tgrelid and a.attnum = k), '{}'),
               t.tgfoid::regprocedure::text, md5(p.prosrc), pg_get_triggerdef(t.oid)
          from pg_trigger t join pg_class c on c.oid = t.tgrelid join pg_proc p on p.oid = t.tgfoid
         where c.relnamespace = 'storage'::regnamespace and c.relname = any(%s) and not t.tgisinternal
         order by 1, 2""", (list(STORAGE_TABLES),))
    if isinstance(rows, dict):
        return [dict(rows)]
    out: list[dict[str, Any]] = []
    for table, name, enabled, tgtype, columns, function, source_md5, definition in rows:
        events = [word for bit, word in ((_TG_INSERT, "INSERT"), (_TG_UPDATE, "UPDATE"), (_TG_DELETE, "DELETE"),
                                         (_TG_TRUNCATE, "TRUNCATE")) if tgtype & bit]
        out.append({"table": table, "name": name, "enabled": enabled, "events": events,
                    "timing": "INSTEAD OF" if tgtype & _TG_INSTEAD else "BEFORE" if tgtype & _TG_BEFORE else "AFTER",
                    "level": "ROW" if tgtype & _TG_ROW else "STATEMENT", "columns": list(columns),
                    "function": function, "function_md5": source_md5, "definition": definition})
    return out


def update_triggers_on(triggers: Iterable[dict[str, Any]], table: str, columns: Iterable[str]) -> list[str]:
    """Names of the enabled UPDATE triggers on `table` that an UPDATE of `columns` fires: those bound to no column
    list (any update) and those whose list names one of the columns. Whether such a trigger objects is in its
    function's body, which is why it is listed for review and never judged here."""
    wanted = set(columns)
    out = []
    for t in triggers:
        if t.get("table") != table or "UPDATE" not in t.get("events", []) or t.get("enabled") == "D":
            continue
        cols = set(t.get("columns") or [])
        if not cols or cols & wanted:
            out.append(str(t["name"]) + (" (any column)" if not cols else ""))
    return out


def storage_facts(conn: Any) -> dict[str, Any]:
    """What the storage schema looks like to the connecting role: owners and row-level security of the two tables,
    their columns, and the storage service's own migration count and latest name when that table is readable."""
    tables = {r[0]: {"owner": r[1], "row_level_security": bool(r[2])} for r in _rows(conn, """
        select c.relname::text, pg_get_userbyid(c.relowner)::text, c.relrowsecurity from pg_class c
         where c.relnamespace = to_regnamespace('storage') and c.relname = any(%s) order by 1""", (list(STORAGE_TABLES),))}
    for t, facts in tables.items():
        facts["columns"] = [r[0] for r in _rows(conn, """
            select a.attname::text from pg_attribute a where a.attrelid = %s::regclass and a.attnum > 0
               and not a.attisdropped order by a.attnum""", (f"storage.{t}",))]
    version = _optional(conn, "select count(*)::int, max(name)::text from storage.migrations")
    return {"tables": tables,
            "migrations": {"count": version[0][0], "latest": version[0][1]} if isinstance(version, list) and version else version}


def stored_files(conn: Any) -> dict[str, Any]:
    """Stored objects per bucket, by count, against the limits 008 would set: how many, the largest, how many over
    10,485,760 bytes, how many of a type outside the bucket's list. Metadata only; no name and no content is read."""
    limits = {b[0]: (b[2], b[3]) for b in dbcheck.BUCKETS_AFTER_008}
    columns = set(_one(conn, """select coalesce(array_agg(a.attname::text), '{}') from pg_attribute a
                                  where a.attrelid = to_regclass('storage.objects') and a.attnum > 0 and not a.attisdropped""") or [])
    counts = _optional(conn, "select bucket_id::text, count(*)::int from storage.objects group by 1 order by 1")
    if isinstance(counts, dict):
        return dict(counts)
    out: dict[str, Any] = {b: {"objects": n} for b, n in counts}
    if "metadata" not in columns:
        return {"buckets": out, "metadata": "storage.objects has no metadata column here; sizes and types were not read"}
    for bucket, entry in out.items():
        limit, types = limits.get(bucket, (None, None))
        row = _optional(conn, """
            select count(*) filter (where o.metadata is null or not (o.metadata ? 'size'))::int,
                   coalesce(max(case when o.metadata ->> 'size' ~ '^[0-9]+$' then (o.metadata ->> 'size')::bigint end), 0)::bigint,
                   count(*) filter (where o.metadata ->> 'size' ~ '^[0-9]+$' and (o.metadata ->> 'size')::bigint > %(limit)s)::int,
                   count(*) filter (where o.metadata ? 'mimetype' and not (o.metadata ->> 'mimetype' = any(%(types)s)))::int
              from storage.objects o where o.bucket_id = %(bucket)s""",
                        {"bucket": bucket, "limit": limit if limit is not None else 9223372036854775807, "types": types or []})
        if isinstance(row, dict):
            entry["metadata"] = row
            continue
        entry.update(without_size=row[0][0], largest_bytes=int(row[0][1]),
                           over_limit=row[0][2] if limit is not None else None,
                           type_outside_list=row[0][3] if types is not None else None)
    return {"buckets": out, "limits": {b: {"bytes": v[0], "types": v[1]} for b, v in limits.items()}}


def documents(conn: Any) -> dict[str, Any]:
    """Document rows per bucket and status, how many of them still have a stored file, and how many stored objects
    have no document row. 008's delete policy covers the stored files of pending and failed documents in two buckets."""
    rows = _optional(conn, """
        select d.bucket_id::text, d.status::text, count(*)::int,
               count(*) filter (where exists (select 1 from storage.objects o
                                               where o.bucket_id = d.bucket_id and o.name = d.storage_key))::int,
               count(*) filter (where d.sha256 is not null and d.size_bytes is not null)::int
          from public.candidate_documents d group by 1, 2 order by 1, 2""")
    if isinstance(rows, dict):
        return dict(rows)
    orphans = _optional(conn, """
        select o.bucket_id::text, count(*)::int from storage.objects o
         where not exists (select 1 from public.candidate_documents d
                            where d.bucket_id = o.bucket_id and d.storage_key = o.name) group by 1 order by 1""")
    covered = sum(r[3] for r in rows if r[1] in ("pending", "failed") and r[0] in ("candidate-originals", "application-receipts"))
    return {"by_bucket_and_status": [{"bucket": r[0], "status": r[1], "documents": r[2], "with_stored_file": r[3],
                                      "with_sha256_and_size": r[4]} for r in rows],
            "stored_objects_without_document": orphans,
            "stored_files_the_008_policy_would_cover": covered}


# ---- what would stop a dump (scripts/live_backup.py) ------------------------------------------------------------------
def rls_blockers(conn: Any, schemas: Iterable[str]) -> list[str]:
    """Tables of these schemas where row-level security would stop pg_dump for the connecting role. pg_dump switches row
    security off and then fails at the first table it cannot read in full: one with row security on, where the role
    neither bypasses it (BYPASSRLS, superuser) nor owns the table without FORCE ROW LEVEL SECURITY."""
    return [str(r[0]) for r in _rows(conn, """
        select n.nspname || '.' || c.relname from pg_class c join pg_namespace n on n.oid = c.relnamespace
         where n.nspname = any(%s) and c.relkind in ('r', 'p') and c.relrowsecurity
           and (c.relforcerowsecurity or not pg_has_role(current_user, c.relowner, 'USAGE'))
           and not exists (select 1 from pg_roles r where r.rolname = current_user and (r.rolsuper or r.rolbypassrls))
         order by 1""", (list(schemas),))]


def dump_readiness(conn: Any, schemas: Iterable[str] = ("auth", "storage")) -> list[list[Any]]:
    """For the backup: every table of these schemas, whether the connecting role may read it, and whether row-level
    security would stop a dump there. Names and yes/no only."""
    names = list(schemas)
    blocked = set(rls_blockers(conn, names))
    return [[str(r[0]), bool(r[1]), str(r[0]) in blocked] for r in _rows(conn, """
        select n.nspname || '.' || c.relname, has_table_privilege(c.oid, 'SELECT')
          from pg_class c join pg_namespace n on n.oid = c.relnamespace
         where n.nspname = any(%s) and c.relkind in ('r', 'p') order by 1""", (names,))]


# ---- a quiet system ---------------------------------------------------------------------------------------------------
def sessions(conn: Any) -> list[list[Any]]:
    """Other client sessions on this database, by application name (counts only)."""
    rows = _optional(conn, """
        select coalesce(application_name, '')::text, count(*)::int from pg_stat_activity
         where datname = current_database() and pid <> pg_backend_pid() and backend_type = 'client backend'
         group by 1 order by 1""")
    return rows if isinstance(rows, list) else [["unavailable", 0]]


def quiet_checks(conn: Any) -> list[Check]:
    """The conditions the P3 migrations required before a write on the live project (scripts/p2_hosted_validate.py)."""
    queued = int(_one(conn, "select count(*) from public.work_items where status in ('queued', 'leased')") or 0)
    workers = int(_one(conn, "select count(*) from pg_stat_activity where application_name = %s and pid <> pg_backend_pid() "
                             "and datname = current_database()", (WORKER_APP,)) or 0)
    live = int(_one(conn, "select count(*) from public.job_sources where enabled and provider = any(%s)",
                    (list(LIVE_PROVIDERS),)) or 0)
    return [("quiet: no queued or leased work item", queued == 0, f"{queued}"),
            ("quiet: no worker database session is open", workers == 0, f"{workers}"),
            ("quiet: no live source is enabled", live == 0, f"{live}")]


# ---- data, in counts and digests only -----------------------------------------------------------------------------------
def table_rows(conn: Any) -> dict[str, int | None]:
    """Row count of every table in public (names from the catalogue, never from input). A table the connecting role
    may not read counts as None instead of ending the run: an object of another owner is a finding, not a crash."""
    out: dict[str, int | None] = {}
    for (name,) in _rows(conn, "select relname::text from pg_class where relnamespace = 'public'::regnamespace "
                               "and relkind = 'r' order by 1"):
        n = _optional(conn, psycopg.sql.SQL("select count(*)::int from public.{}").format(psycopg.sql.Identifier(name)))
        out[name] = n[0][0] if isinstance(n, list) else None
    return out


def data_record(conn: Any) -> dict[str, Any]:
    """What must not move during a push: a count and an order-independent digest per application table, the Auth
    users, and the stored-object records per bucket (a digest of bucket and name, never the name itself)."""
    objects = _optional(conn, """
        select bucket_id::text, count(*)::int, md5(coalesce(string_agg(md5(bucket_id || '/' || name), '' order by md5(bucket_id || '/' || name)), ''))
          from storage.objects group by 1 order by 1""")
    return {"records": dbcheck.records_fingerprint(conn, (*dbcheck.PROTECTED_TABLES, *dbcheck.PIPELINE_TABLES)),
            "rows": table_rows(conn),
            "auth_users": _optional(conn, "select count(*)::int from auth.users"),
            "storage_objects": objects}


def unreadable_data(data: dict[str, Any]) -> list[str]:
    """The parts of a data record that could not be read. Such a part is never taken as equal to anything."""
    out = [f"the row count of {t} could not be read" for t, n in sorted((data.get("rows") or {}).items()) if n is None]
    out += [f"the {label} could not be read" for key, label in (("auth_users", "Auth users"),
                                                                ("storage_objects", "stored-object records"))
            if not isinstance(data.get(key), list)]
    return out


def data_differences(before: dict[str, Any], after: dict[str, Any], *, ignore_tables: Iterable[str] = ()) -> list[str]:
    """What moved between two data records (empty: nothing). `ignore_tables`: tables a migration itself fills."""
    skip = set(ignore_tables)
    b, a = normal(before), normal(after)
    out = [f"records of {t} changed" for t in sorted(set(b["records"]) | set(a["records"]))
           if t not in skip and b["records"].get(t) != a["records"].get(t)]
    out += [f"row count of {t}: {b['rows'].get(t)} -> {a['rows'].get(t)}" for t in sorted(set(b["rows"]) | set(a["rows"]))
            if t not in skip and b["rows"].get(t) != a["rows"].get(t)]
    for key, label in (("auth_users", "Auth users"), ("storage_objects", "stored-object records")):
        if b.get(key) != a.get(key):
            out.append(f"{label} changed")
    return out


# ---- structure: what must equal the last recorded state ---------------------------------------------------------------
def structure_of(whole: dict[str, Any]) -> dict[str, Any]:
    """The validator's whole-database snapshot without its two data counts (users and stored objects)."""
    return {k: v for k, v in whole.items() if k not in DATA_KEYS}


def state_digests(state: dict[str, Any]) -> dict[str, str]:
    return {part: digest(state.get(part)) for part in STATE_PARTS}


def row_set(rows: Any) -> set[str]:
    return {json.dumps(r, sort_keys=True, default=str) for r in (rows or [])}


def _list_differences(name: str, before: Any, after: Any, limit: int = 4) -> list[str]:
    b, a = row_set(before), row_set(after)
    return ([f"{name}: only in the reference: {r[:200]}" for r in sorted(b - a)[:limit]]
            + [f"{name}: only now: {r[:200]}" for r in sorted(a - b)[:limit]])


def state_differences(reference: dict[str, Any], live: dict[str, Any], parts: Iterable[str] = STATE_PARTS) -> list[str]:
    """Every difference in structure between a recorded state and the state now, part by part (empty: identical)."""
    ref, now = normal(reference), normal(live)
    out: list[str] = []
    for part in parts:
        if digest(ref.get(part)) == digest(now.get(part)):
            continue
        b, a = ref.get(part), now.get(part)
        if part == "catalogue" and isinstance(b, dict) and isinstance(a, dict):
            detail = [f"catalogue: {d}" for d in dbcheck.snapshot_diff(b, a)[:6]]
        elif part == "outside" and isinstance(b, dict) and isinstance(a, dict):
            detail = [f"outside public: {d}" for d in privprobe.snapshot_differences(b, a)[:6]]
        elif part == "whole" and isinstance(b, dict) and isinstance(a, dict):
            detail = [d for key in sorted(set(b) | set(a)) for d in _list_differences(f"whole database, {key}", b.get(key), a.get(key), 2)]
        elif isinstance(b, list) and isinstance(a, list):
            detail = _list_differences(part, b, a)
        else:
            detail = []
        out += detail or [f"{part}: differs from the reference"]
    return out


# ---- proposal 009 on a project whose defaults were measured, not assumed ----------------------------------------------
def acl_items(text: str) -> list[tuple[str, str, str]]:
    """(grantee, privileges, grantor) of an aclitem[] as PostgreSQL prints it; '' is PUBLIC."""
    out = []
    for item in text.strip().strip("{}").split(","):
        if "=" not in item:
            continue
        grantee, rest = item.split("=", 1)
        privs, _, grantor = rest.partition("/")
        out.append((grantee.strip('"'), privs, grantor.strip('"')))
    return out


def default_acl_after_009(entries: Iterable[Iterable[Any]], owner: str = "postgres", schema: str = "public") -> list[list[str]]:
    """The default-privilege entries proposal 009 leaves: in the owner's entries for tables, sequences and functions
    of the schema, the three API roles are gone; an entry that names nobody afterwards no longer exists; every other
    entry is untouched, text for text."""
    out: list[list[str]] = []
    for role, nsp, objtype, acl in (list(e) for e in entries):
        if role == owner and nsp == schema and objtype in ("r", "S", "f"):
            kept = [item for item in str(acl).strip().strip("{}").split(",")
                    if item and item.split("=", 1)[0].strip('"') not in API_ROLES]
            if not kept:
                continue
            acl = "{" + ",".join(kept) + "}"
        out.append([str(role), str(nsp), str(objtype), str(acl)])
    return sorted(out)


def default_acl_changes(before: Iterable[Iterable[Any]], after: Iterable[Iterable[Any]]) -> dict[str, list[list[str]]]:
    b = {tuple(map(str, r)) for r in before}
    a = {tuple(map(str, r)) for r in after}
    return {"removed": sorted(map(list, b - a)), "added": sorted(map(list, a - b))}


SENTINEL_PROBES = (("authenticated", "public.jobs", "SELECT"), ("authenticated", "public.jobs", "TRUNCATE"),
                   ("anon", "public.jobs", "SELECT"), ("service_role", "public.jobs", "TRUNCATE"),
                   ("authenticated", "public.application_packages", "SELECT"))


def sentinels(conn: Any) -> list[list[Any]]:
    """A few effective privileges, as the database answers them now: the picture a rollback must bring back."""
    return [[role, obj, priv, bool(_one(conn, "select has_table_privilege(%s, %s, %s)", (role, obj, priv)))]
            for role, obj, priv in SENTINEL_PROBES]


ROLLBACK_009_LIVE_HEADER = """\
-- Rollback of proposal 009 for THIS project, generated from its own grants as they were read immediately before 009
-- (internpilot.livecheck.rollback_009_sql, on privileges.acl_restore_sql). STATUS: NOT APPLIED. It runs only as a new
-- migration with a later version, on the owner's separate instruction.
-- Privileges only: no object and no row is touched. It restores the exact grants that PUBLIC, anon, authenticated and
-- service_role held on the 001-006 objects, and the default privileges of postgres in public, as they were recorded.
-- It is NOT the committed 009_rollback, which restores the 2026 baseline of a new project and refuses anywhere else.
do $pre$
begin
  if to_regclass('public.app_owner') is null or to_regprocedure('public.is_owner()') is null then
    raise exception 'PRECONDITION: this is not a 001-006 database' using errcode = '55000';
  end if;
end $pre$;
"""


def rollback_009_sql(before: list[list[Any]], after: list[list[Any]], probes: Iterable[Iterable[Any]]) -> str:
    """The rollback file: a precondition, the exact restore of the recorded grants, and a closing check that the
    recorded picture is back. Deterministic: the same records always give the same bytes."""
    checks = []
    for role, obj, priv, held in (list(p) for p in probes):
        if (role, obj, priv) not in SENTINEL_PROBES:
            raise ValueError("unexpected probe")
        cond = f"has_table_privilege('{role}', '{obj}', '{priv}')"
        checks.append(f"  if {'not ' if held else ''}{cond} then\n"
                      f"    raise exception 'POSTCHECK: {role} {priv} on {obj} is not as recorded before 009' using errcode = '55000';\n"
                      "  end if;")
    footer = "do $post$\nbegin\n" + "\n".join(checks) + "\nend $post$;\n"
    return ROLLBACK_009_LIVE_HEADER + "\n" + privileges.acl_restore_sql(before, after) + "\n" + footer


def plan_009(before: list[list[Any]], after: list[list[Any]]) -> dict[str, Any]:
    """What 009 will change, computed without executing it: the exact grants before (as read) and after (rehearsed)."""
    b = {tuple(r) for r in normal(before)}
    a = {tuple(r) for r in normal(after)}
    summary: dict[str, int] = {}
    for kind, rows in (("revoked", b - a), ("granted", a - b)):
        for r in rows:
            key = f"{kind}: {r[0]} {r[3]} {r[2]}"
            summary[key] = summary.get(key, 0) + 1
    return {"before": len(b), "after": len(a), "revoked": sorted(map(list, b - a)), "granted": sorted(map(list, a - b)),
            "unchanged": len(a & b), "summary": dict(sorted(summary.items()))}
