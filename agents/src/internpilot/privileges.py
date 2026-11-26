"""Effective privileges of the Data API roles on the application schema (P4.4 G-C0). Read-only helpers.

For PUBLIC, ``anon``, ``authenticated`` and ``service_role`` it measures, with PostgreSQL's own ``has_*_privilege()``
functions: every table and view in ``public`` (SELECT, INSERT, UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER and, on
PostgreSQL 17, MAINTAIN), column grants, sequences (USAGE, SELECT, UPDATE), functions (EXECUTE, SECURITY DEFINER),
schema USAGE and CREATE, row-level security and policies. ``audit()`` compares a measured matrix with an explicit
target and lists every difference; nothing is assumed from RLS (TRUNCATE is never filtered by row-level security).

``TARGET_009`` is the explicit least-privilege matrix of proposal 009 (db/proposals/009_least_privilege.proposed.sql);
``acl_snapshot()`` / ``acl_restore_sql()`` record and restore the exact grants of the four roles, which is how the
proposal's rollback is generated and verified. Functions that belong to an extension (pgcrypto in ``public`` on a bare
local server) are not application objects and are left out everywhere.
"""

from __future__ import annotations

from typing import Any

ROLES = ("public", "anon", "authenticated", "service_role")
TABLE_PRIVS_16 = ("SELECT", "INSERT", "UPDATE", "DELETE", "TRUNCATE", "REFERENCES", "TRIGGER")
TABLE_PRIVS_17 = (*TABLE_PRIVS_16, "MAINTAIN")
SEQUENCE_PRIVS = ("USAGE", "SELECT", "UPDATE")
SCHEMA_PRIVS = ("USAGE", "CREATE")
NOT_EXTENSION_MEMBER = ("not exists (select 1 from pg_depend d where d.classid = 'pg_proc'::regclass and d.objid = p.oid "
                        "and d.deptype = 'e')")


def _rows(conn: Any, sql: str, params: tuple[Any, ...] = ()) -> list[tuple[Any, ...]]:
    return [tuple(r) for r in conn.execute(sql, params).fetchall()]


def table_privileges_for(conn: Any) -> tuple[str, ...]:
    v = int(conn.execute("select current_setting('server_version_num')").fetchone()[0])
    return TABLE_PRIVS_17 if v >= 170000 else TABLE_PRIVS_16


def present_roles(conn: Any) -> list[str]:
    have = {r[0] for r in _rows(conn, "select rolname from pg_roles where rolname = any(%s)", (list(ROLES[1:]),))}
    return ["public", *[r for r in ROLES[1:] if r in have]]


def matrix(conn: Any, schema: str = "public") -> dict[str, Any]:
    """The measured privilege picture of one schema (plus storage policies, which reference application functions)."""
    roles, tprivs = present_roles(conn), list(table_privileges_for(conn))
    out: dict[str, Any] = {"server_version_num": int(conn.execute("select current_setting('server_version_num')").fetchone()[0]),
                           "roles": roles, "table_privileges": tprivs}
    tables: dict[str, dict[str, list[str]]] = {}
    for rel, kind, role, priv, ok in _rows(conn, """
            select c.relname, c.relkind::text, r.role, p.priv, has_table_privilege(r.role, c.oid, p.priv)
            from pg_class c cross join unnest(%s::text[]) r(role) cross join unnest(%s::text[]) p(priv)
            where c.relnamespace = %s::regnamespace and c.relkind in ('r','p','v','m','f')
            order by 1, 3, 4""", (roles, tprivs, schema)):
        entry = tables.setdefault(rel, {"kind": kind, **{r: [] for r in roles}})
        if ok:
            entry[role].append(priv)
    out["tables"] = tables
    out["columns"] = [list(r) for r in _rows(conn, """
            select c.relname, a.attname, coalesce(g.rolname, 'public'), x.privilege_type
            from pg_attribute a join pg_class c on c.oid = a.attrelid
            cross join lateral aclexplode(a.attacl) x left join pg_roles g on g.oid = x.grantee
            where c.relnamespace = %s::regnamespace and a.attnum > 0 and not a.attisdropped and a.attacl is not null
            order by 1, 2, 3, 4""", (schema,))]
    seqs: dict[str, dict[str, list[str]]] = {}
    for rel, role, priv, ok in _rows(conn, """
            select c.relname, r.role, p.priv, has_sequence_privilege(r.role, c.oid, p.priv)
            from pg_class c cross join unnest(%s::text[]) r(role) cross join unnest(%s::text[]) p(priv)
            where c.relnamespace = %s::regnamespace and c.relkind = 'S' order by 1, 2, 3""",
            (roles, list(SEQUENCE_PRIVS), schema)):
        entry = seqs.setdefault(rel, {r: [] for r in roles})
        if ok:
            entry[role].append(priv)
    out["sequences"] = seqs
    funcs: dict[str, dict[str, Any]] = {}
    for sig, secdef, trig, config, role, ok in _rows(conn, """
            select p.oid::regprocedure::text, p.prosecdef, p.prorettype = 'trigger'::regtype,
                   coalesce(array_to_string(p.proconfig, ','), ''), r.role, has_function_privilege(r.role, p.oid, 'EXECUTE')
            from pg_proc p cross join unnest(%s::text[]) r(role)
            where p.pronamespace = %s::regnamespace and p.prokind in ('f','p') and """ + NOT_EXTENSION_MEMBER + """
            order by 1, 5""", (roles, schema)):
        entry = funcs.setdefault(sig, {"security_definer": secdef, "trigger": trig, "config": config, "execute": []})
        if ok:
            entry["execute"].append(role)
    out["functions"] = funcs
    out["schema"] = {role: [p for p in SCHEMA_PRIVS
                            if conn.execute("select has_schema_privilege(%s, %s, %s)", (role, schema, p)).fetchone()[0]]
                     for role in roles}
    out["rls"] = {r[0]: {"enabled": r[1], "forced": r[2]} for r in _rows(conn, """
            select relname, relrowsecurity, relforcerowsecurity from pg_class
            where relnamespace = %s::regnamespace and relkind in ('r','p') order by 1""", (schema,))}
    out["policies"] = [list(r) for r in _rows(conn, """
            select schemaname, tablename, policyname, cmd, array_to_string(roles, ','), permissive
            from pg_policies where schemaname = %s or (schemaname = 'storage' and tablename in ('objects','buckets'))
            order by 1, 2, 3""", (schema,))]
    out["role_attributes"] = {r[0]: {"login": r[1], "bypassrls": r[2], "superuser": r[3]} for r in _rows(conn, """
            select rolname, rolcanlogin, rolbypassrls, rolsuper from pg_roles where rolname = any(%s) order by 1""",
            (list(ROLES[1:]),))}
    return out


def audit(measured: dict[str, Any], target: dict[str, Any]) -> list[str]:
    """Every difference between a measured matrix and a target (empty list = exactly as intended).

    target = {"tables": {role: {table: [privs]}}, "columns": {(table, column, role, priv), ...} as lists,
              "sequences": {role: {seq: [privs]}}, "functions": {role: [signature, ...]},
              "schema": {role: [privs]}, "rls_required": True}
    Roles or objects missing from the target get nothing.
    """
    out: list[str] = []
    for table, entry in sorted(measured["tables"].items()):
        for role in measured["roles"]:
            want = set(target.get("tables", {}).get(role, {}).get(table, []))
            got = set(entry.get(role, []))
            if got - want:
                out.append(f"table {table}: {role} has {sorted(got - want)} beyond the target")
            if want - got:
                out.append(f"table {table}: {role} lacks {sorted(want - got)}")
    want_cols = {tuple(x) for x in target.get("columns", [])}
    got_cols = {tuple(x) for x in measured["columns"] if x[2] in measured["roles"]}
    for x in sorted(got_cols - want_cols):
        out.append(f"column grant {x[0]}.{x[1]}: {x[2]} has {x[3]} beyond the target")
    for x in sorted(want_cols - got_cols):
        out.append(f"column grant {x[0]}.{x[1]}: {x[2]} lacks {x[3]}")
    for seq, entry in sorted(measured["sequences"].items()):
        for role in measured["roles"]:
            want = set(target.get("sequences", {}).get(role, {}).get(seq, []))
            got = set(entry.get(role, []))
            if got != want:
                out.append(f"sequence {seq}: {role} has {sorted(got)}, target {sorted(want)}")
    for sig, entry in sorted(measured["functions"].items()):
        for role in measured["roles"]:
            may = sig in set(target.get("functions", {}).get(role, []))
            can = role in entry["execute"]
            if can and not may:
                out.append(f"function {sig}{' (SECURITY DEFINER)' if entry['security_definer'] else ''}: {role} can execute")
            elif may and not can:
                out.append(f"function {sig}: {role} cannot execute")
    for role in measured["roles"]:
        got, want = set(measured["schema"].get(role, [])), set(target.get("schema", {}).get(role, []))
        if got != want:
            out.append(f"schema public: {role} has {sorted(got)}, target {sorted(want)}")
    if target.get("rls_required", True):
        out += [f"table {t}: row-level security is off" for t, r in sorted(measured["rls"].items()) if not r["enabled"]]
    return out


def exposures(measured: dict[str, Any]) -> list[str]:
    """Target-independent red flags: anything anon or PUBLIC can do to application tables, TRUNCATE for any API role
    (row-level security never filters TRUNCATE), SECURITY DEFINER functions executable by PUBLIC or anon, CREATE on
    the schema for an API role, and tables without row-level security."""
    out: list[str] = []
    for table, entry in sorted(measured["tables"].items()):
        for role in ("public", "anon"):
            if entry.get(role):
                out.append(f"{role} has {entry[role]} on {table}")
        for role in ("authenticated", "service_role"):
            risky = [p for p in entry.get(role, []) if p in ("TRUNCATE", "REFERENCES", "TRIGGER", "MAINTAIN")]
            if risky:
                out.append(f"{role} has {risky} on {table}")
    for sig, entry in sorted(measured["functions"].items()):
        if entry["security_definer"]:
            for role in ("public", "anon"):
                if role in entry["execute"]:
                    out.append(f"{role} can execute SECURITY DEFINER {sig}")
    for role, privs in measured["schema"].items():
        if "CREATE" in privs:
            out.append(f"{role} has CREATE on schema public")
    out += [f"row-level security is off on {t}" for t, r in sorted(measured["rls"].items()) if not r["enabled"]]
    return out


# ---- proposal 009: the explicit least-privilege target for the 001-006 schema ---------------------------------------
# Browser (authenticated, RLS owner-only): exactly what apps/web reads, plus the SELECT grants 004-006 already made
# explicitly. Column grants: the two the web writes through PostgREST (evidence_facts INSERT/UPDATE) and the explicit
# job_sources.config grant from 002. No INSERT/UPDATE/DELETE/TRUNCATE/REFERENCES/TRIGGER/MAINTAIN anywhere, no sequence
# privileges, nothing for anon, and service_role keeps only the SELECT grants 004-006 made explicitly.
WEB_READ_TABLES = ("agent_runs", "app_owner", "audit_events", "candidate_documents", "candidate_profiles", "evidence_facts",
                   "job_sources", "jobs", "work_items")
EXPLICIT_AUTHENTICATED_SELECT = ("confirmed_prior_applications", "evidence_fact_origin_exceptions", "evidence_fact_reviews",
                                 "import_batches", "prior_opportunities", "prior_opportunity_events")
EXPLICIT_SERVICE_SELECT = ("confirmed_prior_applications", "evidence_fact_origin_exceptions", "evidence_fact_reviews")
BASELINE_RELATIONS = ("agent_runs", "app_owner", "application_packages", "applications", "approvals", "audit_events",
                      "candidate_documents", "candidate_profiles", "confirmed_prior_applications",
                      "evidence_fact_origin_exceptions", "evidence_fact_reviews", "evidence_facts", "execution_permissions",
                      "import_batches", "job_evaluations", "job_sources", "jobs", "notifications", "prior_opportunities",
                      "prior_opportunity_events", "resume_versions", "work_items")
BASELINE_SEQUENCES = ("audit_events_id_seq", "evidence_fact_reviews_id_seq", "prior_opportunity_events_id_seq")
COLUMN_GRANTS_009 = tuple(sorted(
    [("evidence_facts", c, "authenticated", "INSERT") for c in ("category", "claim", "owner_id", "profile_id", "source_ref")]
    + [("evidence_facts", c, "authenticated", "UPDATE") for c in ("category", "claim", "source_ref")]
    + [("job_sources", "config", "authenticated", "UPDATE")]))
AUTHENTICATED_FUNCTIONS = (
    "approve_package(uuid,text,text,text,integer,text,boolean,text)", "compute_package_sha256(text,text,text,integer,text)",
    "confirm_application_receipt(uuid,text,text,text,text)", "create_profile_version(jsonb)",
    "document_compatibility(text,text,text)", "enqueue_work_item(text,jsonb,text)", "excerpt_states_claim(text,text)",
    "fact_origin_trust(uuid)", "is_owner()", "is_service_context()", "link_fact_document(uuid,uuid)",
    "link_prior_opportunity(uuid,text,text,text,uuid,uuid)", "log_owner_event(text,text,uuid,jsonb)",
    "mark_candidate_document_uploaded(uuid,text)", "origin_trust_for_provenance(text)",
    "prior_application_match(uuid,text,text,text,text)", "record_prior_submission(uuid,date,uuid,text)",
    "register_candidate_document(text,text,integer,text)", "reject_package(uuid,text)",
    "request_package_revision(uuid,text)", "require_owner()", "review_fact(uuid,text,uuid,text,text,jsonb)",
    "rollback_candidate_import(uuid)", "set_prior_not_submitted(uuid,text)", "set_prior_progress(uuid,text,date,text)",
    "set_profile_eligibility(text,text,date,date,boolean,text)", "upsert_job_source(text,text,boolean,jsonb)",
    "verify_fact(uuid,boolean)")
SERVICE_ONLY_FUNCTIONS = ("enqueue_system_work(uuid,text,jsonb,text)", "log_audit(uuid,text,text,text,uuid,jsonb,text)")
TRIGGER_FUNCTIONS = ("applications_insert_check()", "applications_transition_check()", "approvals_bind_check()",
                     "evidence_facts_origin_default()", "evidence_facts_origin_guard()", "evidence_facts_review_log()",
                     "evidence_facts_review_normalise()", "immutable_row()", "packages_transition_check()",
                     "prior_opportunities_guard()", "prior_opportunity_events_guard()", "resume_versions_freeze()",
                     "set_updated_at()", "work_items_guard()")
BASELINE_FUNCTIONS = tuple(sorted(AUTHENTICATED_FUNCTIONS + SERVICE_ONLY_FUNCTIONS + TRIGGER_FUNCTIONS))
TARGET_009: dict[str, Any] = {
    "tables": {"authenticated": {t: ["SELECT"] for t in WEB_READ_TABLES + EXPLICIT_AUTHENTICATED_SELECT},
               "service_role": {t: ["SELECT"] for t in EXPLICIT_SERVICE_SELECT}},
    "columns": [list(c) for c in COLUMN_GRANTS_009],
    "sequences": {},
    "functions": {"anon": ["is_owner()"], "authenticated": list(AUTHENTICATED_FUNCTIONS),
                  "service_role": list(AUTHENTICATED_FUNCTIONS + SERVICE_ONLY_FUNCTIONS)},
    "schema": {r: ["USAGE"] for r in ROLES},      # Supabase's own schema USAGE grants are left as they are
    "rls_required": True,
}
# Reviewed exceptions that exposures() still reports after 009: an explicit 002 grant kept on purpose (is_owner()
# answers "false" for a visitor; nothing in the browser calls it signed out, so it is a candidate for later removal).
ACCEPTED_EXPOSURES_009 = ("anon can execute SECURITY DEFINER is_owner()",)

# ---- proposal 007 on top of 009: what section 8 of the proposal grants explicitly, and nothing else (P4.4 G-D) ----
# The browser reads the six pipeline tables (row-level security: owner rows; the transitions are reference data).
# service_role gets column grants only on opportunity_pipeline: SELECT on the two row keys an evaluation update reads
# and UPDATE on the 11 evaluation columns (design option A, docs/v2/19 section 2). The five pipeline functions are for
# authenticated and service_role; the two trigger functions and the identity sequence are for nobody.
PIPELINE_TABLES_007 = ("candidate_screening_profiles", "job_snapshots", "notification_attempts", "opportunity_events",
                       "opportunity_pipeline", "pipeline_transitions")
EVALUATION_COLUMNS_007 = ("conditions", "document_attempts", "eligibility", "evaluation_sha256", "hard_conflict", "history_ref",
                          "inputs_sha256", "jd_changed_since_cv", "jd_read_attempts", "reasons", "score")
COLUMN_GRANTS_007 = tuple(sorted(
    [("opportunity_pipeline", c, "service_role", "SELECT") for c in ("job_id", "owner_id")]
    + [("opportunity_pipeline", c, "service_role", "UPDATE") for c in EVALUATION_COLUMNS_007]))
PIPELINE_FUNCTIONS_007 = ("pipeline_actor()", "pipeline_event(uuid,text,jsonb,text)", "pipeline_register(uuid)",
                          "pipeline_transition(uuid,text,jsonb,text)", "save_screening_profile(jsonb,text)")
TRIGGER_FUNCTIONS_007 = ("notification_attempt_owner_check()", "opportunity_pipeline_guard()")
TARGET_007: dict[str, Any] = {
    "tables": {"authenticated": {**TARGET_009["tables"]["authenticated"], **{t: ["SELECT"] for t in PIPELINE_TABLES_007}},
               "service_role": dict(TARGET_009["tables"]["service_role"])},
    "columns": [list(c) for c in sorted(COLUMN_GRANTS_009 + COLUMN_GRANTS_007)],
    "sequences": {},
    "functions": {"anon": ["is_owner()"],
                  "authenticated": list(AUTHENTICATED_FUNCTIONS + PIPELINE_FUNCTIONS_007),
                  "service_role": list(AUTHENTICATED_FUNCTIONS + SERVICE_ONLY_FUNCTIONS + PIPELINE_FUNCTIONS_007)},
    "schema": {r: ["USAGE"] for r in ROLES},
    "rls_required": True,
}

# ---- proposal 008 on top of 009 and 007: one more function, for the signed-in owner's role only (docs/v2/22) ----
FUNCTION_008 = "reject_candidate_document(uuid,text)"
TARGET_008: dict[str, Any] = {
    **TARGET_007,
    "functions": {**TARGET_007["functions"], "authenticated": [*TARGET_007["functions"]["authenticated"], FUNCTION_008]},
}

# ---- proposal 010 on top of 009, 007 and 008: the daily CV cap (docs/v2/55, section 31) ----------------------------
# Two tables with no privilege for any API role (row-level security on); two functions for service_role only.
TABLES_010 = ("cv_daily_counts", "cv_daily_ledger")
FUNCTIONS_010 = ("cv_cap_today()", "reserve_cv_slot(text,integer)")
TARGET_010: dict[str, Any] = {
    **TARGET_008,
    "functions": {**TARGET_008["functions"], "service_role": [*TARGET_008["functions"]["service_role"], *FUNCTIONS_010]},
}


# ---- exact grants of the four roles: snapshot and restore (rollback generation) -------------------------------------
_KIND_SQL = {"table": "table", "view": "table", "sequence": "sequence", "function": "function"}
_DEFAULT_OBJ = {"r": "tables", "S": "sequences", "f": "functions", "T": "types", "n": "schemas"}


def acl_snapshot(conn: Any, schema: str = "public", default_roles: tuple[str, ...] = ("postgres",)) -> list[list[Any]]:
    """Every privilege PUBLIC, anon, authenticated and service_role hold on the schema's tables, views, sequences,
    columns and functions, plus the schema's default privileges of `default_roles` (the role that runs the migrations
    and owns their objects; Supabase's own supabase_admin defaults are not ours to snapshot or restore):
    [kind, object, grantee, privilege, grantable] rows. NULL ACLs are expanded to PostgreSQL's built-in defaults (e.g.
    EXECUTE for PUBLIC on a new function)."""
    sql = """
      with g(name, oid) as (select 'public', 0::oid union all select rolname, oid from pg_roles where rolname = any(%(roles)s))
      select case c.relkind when 'S' then 'sequence' when 'v' then 'view' else 'table' end, format('%%I.%%I', n.nspname, c.relname),
             g.name, x.privilege_type, x.is_grantable
        from pg_class c join pg_namespace n on n.oid = c.relnamespace
        cross join lateral aclexplode(coalesce(c.relacl, acldefault((case when c.relkind = 'S' then 's' else 'r' end)::"char",
                                                                c.relowner))) x
        join g on g.oid = x.grantee
       where n.nspname = %(schema)s and c.relkind in ('r','p','v','m','f','S')
      union all
      select 'column', format('%%I.%%I.%%I', n.nspname, c.relname, a.attname), g.name, x.privilege_type, x.is_grantable
        from pg_attribute a join pg_class c on c.oid = a.attrelid join pg_namespace n on n.oid = c.relnamespace
        cross join lateral aclexplode(a.attacl) x join g on g.oid = x.grantee
       where n.nspname = %(schema)s and a.attnum > 0 and not a.attisdropped and a.attacl is not null
      union all
      select 'function', format('%%I.%%I(%%s)', n.nspname, p.proname, pg_get_function_identity_arguments(p.oid)), g.name,
             x.privilege_type, x.is_grantable
        from pg_proc p join pg_namespace n on n.oid = p.pronamespace
        cross join lateral aclexplode(coalesce(p.proacl, acldefault('f'::"char", p.proowner))) x join g on g.oid = x.grantee
       where n.nspname = %(schema)s and """ + NOT_EXTENSION_MEMBER + """
      union all
      select 'default:' || d.defaclobjtype::text, pg_get_userbyid(d.defaclrole), g.name, x.privilege_type, x.is_grantable
        from pg_default_acl d join pg_namespace n on n.oid = d.defaclnamespace
        cross join lateral aclexplode(d.defaclacl) x join g on g.oid = x.grantee
       where n.nspname = %(schema)s and pg_get_userbyid(d.defaclrole) = any(%(default_roles)s)
      order by 1, 2, 3, 4"""
    return [list(r) for r in conn.execute(sql, {"roles": list(ROLES[1:]), "schema": schema,
                                                "default_roles": list(default_roles)}).fetchall()]


def _grantee(name: str) -> str:
    return "public" if name == "public" else '"' + name.replace('"', '""') + '"'


def acl_restore_sql(snapshot: list[list[Any]], objects: list[list[Any]] | None = None, schema: str = "public") -> str:
    """SQL that gives the four roles exactly the privileges in `snapshot` on every object it names (and on every object
    in `objects`, the current snapshot, so grants added since are removed too). Order matters: REVOKE ALL on a table
    also revokes its column grants, so table revokes come first, then table grants, then column grants."""
    roles = ", ".join(_grantee(r) for r in ROLES)
    names: dict[tuple[str, str], None] = {}
    for kind, obj, *_ in (objects or []) + snapshot:
        names[(kind, obj)] = None
    out = ["-- generated by internpilot.privileges.acl_restore_sql(); restores the exact grants of PUBLIC, anon,",
           "-- authenticated and service_role recorded before the change"]
    for kind, obj in sorted(k for k in names if k[0] in _KIND_SQL):
        out.append(f"revoke all on {_KIND_SQL[kind]} {obj} from {roles};")
    for kind, obj in sorted(k for k in names if k[0].startswith("default:")):
        objtype = _DEFAULT_OBJ[kind.split(":", 1)[1]]
        out.append(f"alter default privileges for role {_grantee(obj)} in schema {schema} revoke all on {objtype} from {roles};")
    grants: dict[tuple[str, str, str, bool], list[str]] = {}
    for kind, obj, grantee, priv, grantable in snapshot:
        grants.setdefault((kind, obj, grantee, bool(grantable)), []).append(priv)
    for (kind, obj, grantee, grantable), privs in sorted(grants.items()):
        opt = " with grant option" if grantable else ""
        if kind in _KIND_SQL:
            out.append(f"grant {', '.join(sorted(privs))} on {_KIND_SQL[kind]} {obj} to {_grantee(grantee)}{opt};")
        elif kind.startswith("default:"):
            objtype = _DEFAULT_OBJ[kind.split(":", 1)[1]]
            out.append(f"alter default privileges for role {_grantee(obj)} in schema {schema} grant {', '.join(sorted(privs))} "
                       f"on {objtype} to {_grantee(grantee)}{opt};")
    for (kind, obj, grantee, grantable), privs in sorted(grants.items()):
        if kind == "column":
            nsp, table, column = obj.split(".", 2)
            opt = " with grant option" if grantable else ""
            out.append(f"grant {', '.join(f'{p} ({column})' for p in sorted(privs))} on table {nsp}.{table} to {_grantee(grantee)}{opt};")
    return "\n".join(out) + "\n"


ROLLBACK_009_HEADER = """\
-- Rollback for proposal 009 on a project created with the 2026 defaults (the staging project).
--
-- STATUS: PROPOSAL. NOT APPLIED ANYWHERE. GENERATED: internpilot.privileges.render_rollback_009() from a local
-- rehearsal database (2026 profile: Supabase stub, migrations 001-006), before and after 009; a test regenerates it
-- and fails if this file is stale. It restores exactly the grants that PUBLIC, anon, authenticated and service_role
-- held after the G-C2 baseline: privileges only, no object or row is touched.
--
-- Only for a 2026-default project. For any other project (production keeps the legacy defaults) the rollback is
-- generated from that project's own grants recorded immediately before 009 (acl_snapshot / acl_restore_sql).
do $pre$
begin
  if to_regclass('public.app_owner') is null or to_regprocedure('public.is_owner()') is null then
    raise exception 'PRECONDITION: this is not a 001-006 database' using errcode = '55000';
  end if;
end $pre$;
"""
ROLLBACK_009_FOOTER = """\
do $post$
begin
  -- the 2026 picture: the browser role cannot read 001 tables but holds TRUNCATE (the reason 009 exists)
  if has_table_privilege('authenticated', 'public.jobs', 'SELECT')
     or not has_table_privilege('authenticated', 'public.jobs', 'TRUNCATE') then
    raise exception 'POSTCHECK: grants are not the 2026 baseline picture' using errcode = '55000';
  end if;
end $post$;
"""


def render_rollback_009(before: list[list[Any]], after: list[list[Any]]) -> str:
    return ROLLBACK_009_HEADER + "\n" + acl_restore_sql(before, after) + "\n" + ROLLBACK_009_FOOTER


def grant_model(conn: Any) -> str:
    """Which grant picture the 001-006 tables are in, read from the database itself: 'legacy' (default ALL: the browser
    role can read and TRUNCATE), '2026' (defaults without SELECT: TRUNCATE but no SELECT), '009' (explicit least
    privilege: SELECT, no TRUNCATE), or 'unknown'."""
    sel, trunc = conn.execute("select has_table_privilege('authenticated', 'public.jobs', 'SELECT'), "
                              "has_table_privilege('authenticated', 'public.jobs', 'TRUNCATE')").fetchone()
    return {(True, True): "legacy", (False, True): "2026", (True, False): "009"}.get((bool(sel), bool(trunc)), "unknown")
