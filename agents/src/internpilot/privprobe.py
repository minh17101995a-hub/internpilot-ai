"""Behavioural privilege probe (P4.4 G-C3): what a role can actually do, statement by statement. Local databases only.

``internpilot.privileges`` reads what the catalogue grants (PostgreSQL's ``has_*_privilege()``). This module runs the
statements themselves as the role, each inside a savepoint that is always rolled back, and records which ones the
server refuses with "permission denied":

    SELECT, INSERT, UPDATE, DELETE   planned with EXPLAIN (privileges are checked when a statement is prepared for
                                     execution; nothing runs): every column at once, and column by column for SELECT,
                                     INSERT and UPDATE where the table-level privilege is missing (007 gives
                                     service_role column grants only)
    TRUNCATE                         TRUNCATE (tables)
    REFERENCES                       CREATE TABLE ... FOREIGN KEY ... REFERENCES, in a throwaway schema the role may
                                     create objects in (tables)
    TRIGGER                          CREATE TRIGGER with a no-op function (tables: AFTER INSERT FOR EACH STATEMENT;
                                     views: INSTEAD OF INSERT FOR EACH ROW)
    MAINTAIN                         REINDEX TABLE (tables, PostgreSQL 17). LOCK ... IN ACCESS EXCLUSIVE MODE is recorded
                                     separately: PostgreSQL 17 allows it with MAINTAIN, UPDATE, DELETE or TRUNCATE
    sequences                        SELECT last_value; nextval() (allowed by USAGE or UPDATE)
    functions                        a call with NULL arguments (trigger functions cannot be called directly, so they
                                     are not probed; their EXECUTE comes from the catalogue only)
    schema public                    CREATE TABLE; USAGE from the error a SELECT returns

PUBLIC is probed through a throwaway role without grants or memberships, whose rights are exactly PUBLIC's. Everything
the probe creates or changes is rolled back before it returns, except sequence values (nextval is not transactional).

Only the server's answer to a statement counts. An error that says nothing about the role's privilege is raised, never
read as "allowed" or "refused": the client's own (no SQLSTATE), or one about the connection, the server's resources, a
cancel or a shutdown, or an internal error. A probe that is stopped (Ctrl-C, a closing terminal, a lost connection)
stops with that exception: its clean-up never replaces it. A tool may set PROGRESS to see a line per role and kind of
object; it is off by default.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

import psycopg
from psycopg import sql

from internpilot import privileges

PUBLIC_PROBE_ROLE = "gc3_probe_public"
SCHEMA = "gc3_probe"
_DENIED = ("permission denied", "must be owner of", "must be member of")
_DENIAL = re.compile(r"^(?:permission denied for|must be owner of) "
                     r"(table|view|materialized view|relation|sequence|function|procedure|schema) (.+)$")
_PROBE_ERRORS = {"42601", "42P01", "42703", "42883", "42725"}   # syntax, undefined table/column/function, ambiguous
# SQLSTATE classes that answer nothing about a privilege: connection exception, insufficient resources, operator
# intervention (a cancel, a shutdown), system error, internal error. With no SQLSTATE at all, the error is the client's.
_NOT_AN_ANSWER = ("08", "53", "57", "58", "XX")
PROGRESS: Callable[[str], None] | None = None   # a tool sets it to see a line per role and kind of object


def _not_an_answer(e: psycopg.Error) -> bool:
    """True for an error that says nothing about the role's privilege: it must be raised, never counted."""
    return e.sqlstate is None or e.sqlstate[:2] in _NOT_AN_ANSWER


def _progress(text: str) -> None:
    if PROGRESS is not None:
        PROGRESS(text)


def _back_to(conn: Any, savepoint: str, *, in_flight: bool) -> None:
    """Roll back to `savepoint` and release it. While another exception is already on its way (a stop, a lost
    connection), a failure here is dropped, so that exception reaches the caller unchanged; otherwise it is raised."""
    try:
        conn.execute(f"rollback to savepoint {savepoint}")
        conn.execute(f"release savepoint {savepoint}")
    except psycopg.Error:
        if not in_flight:
            raise


def _rows(conn: Any, query: str, params: Any = None) -> list[tuple[Any, ...]]:
    return [tuple(r) for r in conn.execute(query, params).fetchall()]


def relations(conn: Any, schema: str = "public") -> list[tuple[str, str]]:
    """(name, relkind) of the schema's tables and views."""
    return _rows(conn, "select relname, relkind::text from pg_class where relnamespace = %s::regnamespace "
                       "and relkind in ('r','p','v') order by relname collate \"C\"", (schema,))


def sequences(conn: Any, schema: str = "public") -> list[str]:
    return [r[0] for r in _rows(conn, "select relname from pg_class where relnamespace = %s::regnamespace and relkind = 'S' "
                                      "order by relname collate \"C\"", (schema,))]


def functions(conn: Any, schema: str = "public") -> list[tuple[str, list[str], bool]]:
    """(identity signature as privileges.matrix() names it, input argument types, is a trigger function) for the
    schema's own functions (extension members left out). A variadic last argument is prefixed with VARIADIC."""
    return [(r[0], list(r[1]), bool(r[2])) for r in _rows(conn, """
        select p.oid::regprocedure::text,
               array(select case when p.provariadic <> 0 and n = p.pronargs then 'variadic ' else '' end || format_type(t, null)
                       from unnest(p.proargtypes::oid[]) with ordinality a(t, n) order by n),
               p.prorettype = 'trigger'::regtype
          from pg_proc p where p.pronamespace = %s::regnamespace and p.prokind in ('f','p') and """
        + privileges.NOT_EXTENSION_MEMBER + " order by p.oid::regprocedure::text collate \"C\"", (schema,))]


class _Session:
    """Runs one statement as the probed role inside a savepoint that is always rolled back."""

    def __init__(self, conn: Any, role: str):
        self.conn, self.role = conn, role
        self.as_role = PUBLIC_PROBE_ROLE if role == "public" else role
        self.refusals: list[str] = []
        self.ineffective: list[str] = []

    def allowed(self, statement: Any, params: Any = None, *, own: str | None = None, label: str = "") -> bool:
        """True when the server accepted the role's own privilege on `own` (the probed object). A refusal that names
        another object (a security_invoker view's table, a table read inside an invoker function) means the probed
        privilege was accepted but cannot be used: it counts as present and is listed in `ineffective`. Anything that
        is not the server's answer is raised; the clean-up never replaces it."""
        c = self.conn
        c.execute("savepoint gc3_try")
        try:
            answer = self._answer(statement, params, own, label)
        except BaseException:
            _back_to(c, "gc3_try", in_flight=True)
            raise
        _back_to(c, "gc3_try", in_flight=False)
        return answer

    def _answer(self, statement: Any, params: Any, own: str | None, label: str) -> bool:
        c = self.conn
        c.execute(sql.SQL("set local role {}").format(sql.Identifier(self.as_role)))   # a failure here propagates
        try:
            c.execute(statement, params)
            return True
        except psycopg.Error as e:
            if _not_an_answer(e):                   # not the server's answer about a privilege: never counted
                raise
            msg = (e.diag.message_primary or str(e)).strip()
            if e.sqlstate in _PROBE_ERRORS:         # the probe itself is wrong: never read as "allowed"
                raise
            m = _DENIAL.match(msg)
            if m and m.group(1) != "schema" and own is not None and m.group(2) != own:
                self.ineffective.append(f"{label}: {msg}")
                return True
            if m or msg.startswith(_DENIED):
                self.refusals.append(msg)
                return False
            return True     # past the privilege check; failed later (constraint, wrong kind of call, ...)


def _pk(conn: Any, schema: str, table: str) -> list[tuple[str, str]]:
    return _rows(conn, """
        select a.attname, format_type(a.atttypid, a.atttypmod)
          from pg_constraint k cross join lateral unnest(k.conkey) with ordinality u(attnum, n)
          join pg_attribute a on a.attrelid = k.conrelid and a.attnum = u.attnum
         where k.conrelid = format('%%I.%%I', %s::text, %s::text)::regclass and k.contype = 'p' order by u.n""",
                 (schema, table))


def _columns(conn: Any, schema: str, table: str) -> list[str]:
    return [r[0] for r in _rows(conn, "select attname from pg_attribute where attrelid = format('%%I.%%I', %s::text, %s::text)"
                                      "::regclass and attnum > 0 and not attisdropped order by attnum", (schema, table))]


READ_ONLY_TABLE_PRIVS = ("SELECT", "INSERT", "UPDATE", "DELETE")


COLUMN_PRIVS = ("SELECT", "INSERT", "UPDATE")
_COLUMN_PROBE = {"SELECT": "explain select {col} from {rel}", "INSERT": "explain insert into {rel} ({col}) values (default)",
                 "UPDATE": "explain update {rel} set {col} = default"}


def read_only_view(result: dict[str, Any]) -> dict[str, Any]:
    """The part of a probe()/declared()/target_009()/target_007() result that a read-only probe can observe: SELECT,
    INSERT, UPDATE and DELETE on relations (EXPLAIN), column SELECT/INSERT/UPDATE, sequence SELECT and schema USAGE."""
    return {"role": result["role"],
            "tables": {r: [p for p in ps if p in READ_ONLY_TABLE_PRIVS] for r, ps in result["tables"].items()},
            "lock_access_exclusive": [], "columns": result["columns"],
            "sequences": {s: [p for p in ps if p == "SELECT"] for s, ps in result["sequences"].items()},
            "functions": [], "schema": [p for p in result["schema"] if p == "USAGE"]}


def probe(conn: Any, role: str, schema: str = "public", *, read_only: bool = False) -> dict[str, Any]:
    """Observed privileges of `role` ('public' for PUBLIC) on the schema, in the shape of `declared()`.
    `conn` must be a local connection inside a transaction, as a role that may create roles and schemas (the table
    owner); the database is left exactly as it was (sequence values apart).

    read_only=True (hosted staging): only EXPLAIN statements, which the server checks without executing, inside the
    caller's READ ONLY transaction; nothing is created, called or locked. Column probes only where the catalogue shows a
    column grant; PUBLIC, functions, TRUNCATE, REFERENCES, TRIGGER, MAINTAIN, LOCK, nextval and CREATE come from the
    catalogue (their behaviour was proven equal to it offline on the same PostgreSQL version). Compare the result with
    read_only_view(declared(...))."""
    if read_only:
        return _probe_read_only(conn, role, schema)
    pg17 = int(conn.execute("select current_setting('server_version_num')").fetchone()[0]) >= 170000
    tprivs = [p for p in privileges.TABLE_PRIVS_17 if pg17 or p != "MAINTAIN"]
    s = _Session(conn, role)
    out: dict[str, Any] = {"role": role, "tables": {}, "lock_access_exclusive": [], "columns": [], "sequences": {},
                           "functions": [], "schema": [], "not_probed": []}
    conn.execute("savepoint gc3_probe_all")
    try:
        if role == "public":
            conn.execute(sql.SQL("create role {} nologin noinherit").format(sql.Identifier(PUBLIC_PROBE_ROLE)))
        conn.execute(sql.SQL("grant {} to current_user with inherit false, set true").format(sql.Identifier(s.as_role)))
        conn.execute(sql.SQL("create schema {}").format(sql.Identifier(SCHEMA)))
        conn.execute(sql.SQL("grant usage, create on schema {} to {}").format(sql.Identifier(SCHEMA), sql.Identifier(s.as_role)))
        conn.execute(sql.SQL("create function {}.noop() returns trigger language plpgsql as $f$ begin return null; end $f$")
                     .format(sql.Identifier(SCHEMA)))
        rels = relations(conn, schema)
        _progress(f"  probing as {role}: {len(rels)} tables and views")
        usage = True
        for rel, kind in rels:
            q = sql.Identifier(schema, rel)
            cols = _columns(conn, schema, rel)
            col_ids = sql.SQL(", ").join(sql.Identifier(c) for c in cols)
            defaults = sql.SQL(", ").join(sql.SQL("default") for _ in cols)
            got: list[str] = []
            if s.allowed(sql.SQL("explain select * from {}").format(q), own=rel, label=f"SELECT on {rel}"):
                got.append("SELECT")
            elif s.refusals and s.refusals[-1].startswith(f"permission denied for schema {schema}"):
                usage = False
            if s.allowed(sql.SQL("explain insert into {} ({}) values ({})").format(q, col_ids, defaults), own=rel, label=f"INSERT on {rel}"):
                got.append("INSERT")
            if s.allowed(sql.SQL("explain update {} set {}").format(
                    q, sql.SQL(", ").join(sql.SQL("{} = default").format(sql.Identifier(c)) for c in cols)), own=rel, label=f"UPDATE on {rel}"):
                got.append("UPDATE")
            if s.allowed(sql.SQL("explain delete from {}").format(q), own=rel, label=f"DELETE on {rel}"):
                got.append("DELETE")
            if kind == "v":
                out["not_probed"] += [f"{p} on view {rel}" for p in ("TRUNCATE", "REFERENCES", "MAINTAIN") if p in tprivs]
                if s.allowed(sql.SQL("create trigger gc3_probe_trg instead of insert on {} for each row execute function {}.noop()")
                             .format(q, sql.Identifier(SCHEMA)), own=rel, label=f"TRIGGER on {rel}"):
                    got.append("TRIGGER")
            else:
                if s.allowed(sql.SQL("truncate {}").format(q), own=rel, label=f"TRUNCATE on {rel}"):
                    got.append("TRUNCATE")
                pk = _pk(conn, schema, rel)
                if pk:
                    fk = sql.SQL("create table {}.gc3_fk ({}, foreign key ({}) references {} ({}))").format(
                        sql.Identifier(SCHEMA),
                        sql.SQL(", ").join(sql.SQL("{} {}").format(sql.Identifier(f"c{i}"), sql.SQL(t)) for i, (_, t) in enumerate(pk)),
                        sql.SQL(", ").join(sql.Identifier(f"c{i}") for i in range(len(pk))), q,
                        sql.SQL(", ").join(sql.Identifier(c) for c, _ in pk))
                    if s.allowed(fk, own=rel, label=f"REFERENCES on {rel}"):
                        got.append("REFERENCES")
                else:
                    out["not_probed"].append(f"REFERENCES on {rel} (no primary key)")
                if s.allowed(sql.SQL("create trigger gc3_probe_trg after insert on {} for each statement execute function {}.noop()")
                             .format(q, sql.Identifier(SCHEMA)), own=rel, label=f"TRIGGER on {rel}"):
                    got.append("TRIGGER")
                if pg17 and s.allowed(sql.SQL("reindex table {}").format(q), own=rel, label=f"MAINTAIN on {rel}"):
                    got.append("MAINTAIN")
                for priv in COLUMN_PRIVS:
                    if priv in got:
                        continue
                    for c in cols:
                        stmt = sql.SQL(_COLUMN_PROBE[priv]).format(rel=q, col=sql.Identifier(c))
                        if s.allowed(stmt, own=rel, label=f"{priv} ({c}) on {rel}"):
                            out["columns"].append([rel, c, priv])
            if s.allowed(sql.SQL("lock table {} in access exclusive mode").format(q), own=rel, label=f"LOCK on {rel}"):
                out["lock_access_exclusive"].append(rel)
            out["tables"][rel] = sorted(got)
        seqs = sequences(conn, schema)
        _progress(f"  probing as {role}: {len(seqs)} sequences")
        for seq in seqs:
            got = []
            if s.allowed(sql.SQL("select last_value from {}").format(sql.Identifier(schema, seq)), own=seq, label=f"SELECT on {seq}"):
                got.append("SELECT")
            if s.allowed("select nextval(%s::regclass)", (f"{schema}.{seq}",), own=seq, label=f"nextval {seq}"):
                got.append("NEXTVAL")
            out["sequences"][seq] = got
        funcs = functions(conn, schema)
        _progress(f"  probing as {role}: {len(funcs)} functions")
        for sig, args, trigger in funcs:
            if trigger:
                continue
            name = sig.split("(", 1)[0].split(".")[-1]
            call = sql.SQL("select {}({})").format(sql.Identifier(schema, name),
                                                   sql.SQL(", ").join(sql.SQL(("variadic null::" + a[9:]) if a.startswith("variadic ")
                                                                              else "null::" + a) for a in args))
            if s.allowed(call, own=name, label=f"EXECUTE {sig}"):
                out["functions"].append(sig)
        if usage:
            out["schema"].append("USAGE")
        if s.allowed(sql.SQL("create table {} (i int)").format(sql.Identifier(schema, "gc3_probe_created"))):
            out["schema"].append("CREATE")
    except BaseException:
        _back_to(conn, "gc3_probe_all", in_flight=True)
        raise
    _back_to(conn, "gc3_probe_all", in_flight=False)
    out["refusals"] = len(s.refusals)
    out["ineffective"] = sorted(set(s.ineffective))
    return out


def _probe_read_only(conn: Any, role: str, schema: str) -> dict[str, Any]:
    if role == "public":
        raise ValueError("PUBLIC needs a throwaway role; a read-only probe takes PUBLIC from the catalogue")
    if not conn.execute("select pg_has_role(current_user, %s, 'SET')", (role,)).fetchone()[0]:
        raise PermissionError(f"the connecting role may not SET ROLE {role}")
    s = _Session(conn, role)
    out: dict[str, Any] = {"role": role, "tables": {}, "lock_access_exclusive": [], "columns": [], "sequences": {},
                           "functions": [], "schema": [], "mode": "read-only"}
    usage = True
    conn.execute("savepoint gc3_probe_all")
    try:
        rels = relations(conn, schema)
        _progress(f"  probing as {role}, read-only: {len(rels)} tables and views")
        for rel, kind in rels:
            q = sql.Identifier(schema, rel)
            cols = _columns(conn, schema, rel)
            got: list[str] = []
            if s.allowed(sql.SQL("explain select * from {}").format(q), own=rel, label=f"SELECT on {rel}"):
                got.append("SELECT")
            elif s.refusals and s.refusals[-1].startswith(f"permission denied for schema {schema}"):
                usage = False
            if s.allowed(sql.SQL("explain insert into {} ({}) values ({})").format(
                    q, sql.SQL(", ").join(sql.Identifier(c) for c in cols), sql.SQL(", ").join(sql.SQL("default") for _ in cols)),
                    own=rel, label=f"INSERT on {rel}"):
                got.append("INSERT")
            if s.allowed(sql.SQL("explain update {} set {}").format(
                    q, sql.SQL(", ").join(sql.SQL("{} = default").format(sql.Identifier(c)) for c in cols)), own=rel, label=f"UPDATE on {rel}"):
                got.append("UPDATE")
            if s.allowed(sql.SQL("explain delete from {}").format(q), own=rel, label=f"DELETE on {rel}"):
                got.append("DELETE")
            if kind != "v":
                for priv in COLUMN_PRIVS:
                    if priv in got or not conn.execute("select has_any_column_privilege(%s, format('%%I.%%I', %s::text, %s::text), %s)",
                                                       (role, schema, rel, priv)).fetchone()[0]:
                        continue
                    for c in cols:
                        stmt = sql.SQL(_COLUMN_PROBE[priv]).format(rel=q, col=sql.Identifier(c))
                        if s.allowed(stmt, own=rel, label=f"{priv} ({c}) on {rel}"):
                            out["columns"].append([rel, c, priv])
            out["tables"][rel] = sorted(got)
        seqs = sequences(conn, schema)
        _progress(f"  probing as {role}, read-only: {len(seqs)} sequences")
        for seq in seqs:
            ok = s.allowed(sql.SQL("explain select last_value from {}").format(sql.Identifier(schema, seq)), own=seq, label=f"SELECT on {seq}")
            out["sequences"][seq] = ["SELECT"] if ok else []
        if usage:
            out["schema"].append("USAGE")
    except BaseException:
        _back_to(conn, "gc3_probe_all", in_flight=True)
        raise
    _back_to(conn, "gc3_probe_all", in_flight=False)
    out["refusals"] = len(s.refusals)
    out["ineffective"] = sorted(set(s.ineffective))
    return out


def declared(conn: Any, role: str, schema: str = "public") -> dict[str, Any]:
    """What the catalogue grants `role`, in the same shape as `probe()` (views: what a statement could use)."""
    _progress(f"  reading what the catalogue grants {role}")
    m = privileges.matrix(conn, schema)
    pg17 = m["server_version_num"] >= 170000
    out: dict[str, Any] = {"role": role, "tables": {}, "lock_access_exclusive": [], "columns": [], "sequences": {},
                           "functions": [], "schema": sorted(m["schema"].get(role, []), key=["USAGE", "CREATE"].index)}
    kinds = dict(relations(conn, schema))
    for rel, entry in m["tables"].items():
        have = set(entry.get(role, []))
        if kinds.get(rel) == "v":
            have -= {"TRUNCATE", "REFERENCES", "MAINTAIN"}
        out["tables"][rel] = sorted(have)
        lock = {"UPDATE", "DELETE", "TRUNCATE"} | ({"MAINTAIN"} if pg17 else set())
        if set(entry.get(role, [])) & lock:
            out["lock_access_exclusive"].append(rel)
        if kinds.get(rel) != "v":
            for priv in COLUMN_PRIVS:
                if priv in have:
                    continue
                for c in _columns(conn, schema, rel):
                    if conn.execute("select has_column_privilege(%s, format('%%I.%%I', %s::text, %s::text), %s, %s)",
                                    (role, schema, rel, c, priv)).fetchone()[0]:
                        out["columns"].append([rel, c, priv])
    for seq, entry in m["sequences"].items():
        have = set(entry.get(role, []))
        out["sequences"][seq] = [p for p, need in (("SELECT", {"SELECT"}), ("NEXTVAL", {"USAGE", "UPDATE"})) if have & need]
    trig = {sig for sig, _, t in functions(conn, schema) if t}
    out["functions"] = sorted(sig for sig, e in m["functions"].items() if role in e["execute"] and sig not in trig)
    out["lock_access_exclusive"].sort()
    return out


def compare(observed: dict[str, Any], expected: dict[str, Any]) -> list[str]:
    """Every difference between two results of probe()/declared() for the same role (empty = identical)."""
    out: list[str] = []
    role = observed["role"]
    for rel in sorted(set(observed["tables"]) | set(expected["tables"])):
        a, b = set(observed["tables"].get(rel, [])), set(expected["tables"].get(rel, []))
        out += [f"{role}: {p} on {rel} observed, not expected" for p in sorted(a - b)]
        out += [f"{role}: {p} on {rel} expected, not observed" for p in sorted(b - a)]
    for key in ("lock_access_exclusive", "functions", "schema"):
        a, b = set(observed[key]), set(expected[key])
        out += [f"{role}: {key} {x} observed, not expected" for x in sorted(a - b)]
        out += [f"{role}: {key} {x} expected, not observed" for x in sorted(b - a)]
    a, b = {tuple(x) for x in observed["columns"]}, {tuple(x) for x in expected["columns"]}
    out += [f"{role}: column {x[2]} on {x[0]}.{x[1]} observed, not expected" for x in sorted(a - b)]
    out += [f"{role}: column {x[2]} on {x[0]}.{x[1]} expected, not observed" for x in sorted(b - a)]
    for seq in sorted(set(observed["sequences"]) | set(expected["sequences"])):
        if set(observed["sequences"].get(seq, [])) != set(expected["sequences"].get(seq, [])):
            out.append(f"{role}: sequence {seq} observed {observed['sequences'].get(seq)}, expected {expected['sequences'].get(seq)}")
    return out


def target_009(role: str, conn: Any, schema: str = "public") -> dict[str, Any]:
    """Proposal 009's matrix for `role`, in the shape of probe() (TARGET_009 has no LOCK, sequence or CREATE rights)."""
    return _target(privileges.TARGET_009, role, conn, schema)


def target_007(role: str, conn: Any, schema: str = "public") -> dict[str, Any]:
    """Proposal 009's matrix plus what proposal 007 grants on its own objects (privileges.TARGET_007), in the shape of
    probe(): still no LOCK, sequence or CREATE right for any role."""
    return _target(privileges.TARGET_007, role, conn, schema)


def target_008(role: str, conn: Any, schema: str = "public") -> dict[str, Any]:
    """The 009 + 007 matrix plus proposal 008's function for the signed-in owner's role (privileges.TARGET_008)."""
    return _target(privileges.TARGET_008, role, conn, schema)


def target_010(role: str, conn: Any, schema: str = "public") -> dict[str, Any]:
    """The 009 + 007 + 008 matrix plus proposal 010's two functions for service_role (privileges.TARGET_010)."""
    return _target(privileges.TARGET_010, role, conn, schema)


def _target(t: dict[str, Any], role: str, conn: Any, schema: str) -> dict[str, Any]:
    trig = {sig for sig, _, tr in functions(conn, schema) if tr}
    kinds = dict(relations(conn, schema))
    return {"role": role,
            "tables": {rel: sorted(t["tables"].get(role, {}).get(rel, [])) for rel in kinds},
            "lock_access_exclusive": [],
            "columns": sorted([c[0], c[1], c[3]] for c in t["columns"] if c[2] == role),
            "sequences": {seq: [] for seq in sequences(conn, schema)},
            "functions": sorted(f for f in t["functions"].get(role, []) if f not in trig),
            "schema": sorted(t["schema"].get(role, []), key=["USAGE", "CREATE"].index)}


_OUTSIDE_SQL = {
    "schemas": "select nspname, coalesce(nspacl::text, '') from pg_namespace "
               "where nspname !~ '^pg_temp_' and nspname !~ '^pg_toast_temp_' order by 1",
    "relations": "select n.nspname, c.relname, c.relkind::text, coalesce(c.relacl::text, '') from pg_class c "
                 "join pg_namespace n on n.oid = c.relnamespace where n.nspname <> %(s)s and n.nspname !~ '^pg_(toast|temp)' "
                 "order by 1, 2",
    "columns": "select n.nspname, c.relname, a.attname, a.attacl::text from pg_attribute a join pg_class c on c.oid = a.attrelid "
               "join pg_namespace n on n.oid = c.relnamespace where n.nspname <> %(s)s and a.attacl is not null order by 1, 2, 3",
    "functions": "select n.nspname, p.oid::regprocedure::text, coalesce(p.proacl::text, ''), p.prosecdef, "
                 "coalesce(array_to_string(p.proconfig, ','), ''), md5(p.prosrc) from pg_proc p "
                 "join pg_namespace n on n.oid = p.pronamespace where n.nspname <> %(s)s order by 1, 2",
    "types": "select n.nspname, t.typname, coalesce(t.typacl::text, '') from pg_type t join pg_namespace n on n.oid = t.typnamespace "
             "where n.nspname <> %(s)s and n.nspname !~ '^pg_(toast|temp)' order by 1, 2",
    "default_acl": "select pg_get_userbyid(d.defaclrole), coalesce(nullif(d.defaclnamespace, 0)::regnamespace::text, ''), "
                   "d.defaclobjtype::text, d.defaclacl::text from pg_default_acl d "
                   "where not (pg_get_userbyid(d.defaclrole) = %(o)s and d.defaclnamespace = %(s)s::regnamespace) order by 1, 2, 3",
    "roles": "select rolname, rolsuper, rolinherit, rolcreaterole, rolcreatedb, rolcanlogin, rolreplication, rolbypassrls, "
             "rolconnlimit from pg_roles order by 1",
    "memberships": "select pg_get_userbyid(roleid), pg_get_userbyid(member), admin_option, inherit_option, set_option "
                   "from pg_auth_members order by 1, 2",
    "databases": "select datname, coalesce(datacl::text, '') from pg_database order by 1",
    "languages": "select lanname, coalesce(lanacl::text, '') from pg_language order by 1",
    "policies_outside": "select schemaname, tablename, policyname, cmd, array_to_string(roles, ','), coalesce(qual, ''), "
                        "coalesce(with_check, '') from pg_policies where schemaname <> %(s)s order by 1, 2, 3",
    "event_triggers": "select evtname, evtevent, evtenabled::text from pg_event_trigger order by 1",
}


def outside_snapshot(conn: Any, schema: str = "public", owner: str = "postgres") -> dict[str, list[list[Any]]]:
    """Everything a privilege change limited to `schema`'s own objects and `owner`'s default privileges there must
    leave untouched: every schema's privileges (including `schema`'s own), the privileges and definitions of relations,
    columns, functions and types in every other schema, every other default-privilege entry, role attributes and
    memberships, database and language privileges, policies outside `schema` and event triggers."""
    return {k: [list(r) for r in conn.execute(q, {"s": schema, "o": owner}).fetchall()] for k, q in _OUTSIDE_SQL.items()}


def snapshot_differences(a: dict[str, list[list[Any]]], b: dict[str, list[list[Any]]]) -> list[str]:
    out: list[str] = []
    for k in sorted(set(a) | set(b)):
        ra, rb = {tuple(map(str, r)) for r in a.get(k, [])}, {tuple(map(str, r)) for r in b.get(k, [])}
        out += [f"{k}: only before: {' | '.join(r)[:200]}" for r in sorted(ra - rb)[:5]]
        out += [f"{k}: only after: {' | '.join(r)[:200]}" for r in sorted(rb - ra)[:5]]
    return out
