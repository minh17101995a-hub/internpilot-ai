"""Read-only catalogue, privilege and record checks for migration 007 (P4.4 G-A).

The same functions run against the local throwaway database (tests) and the disposable staging project (G-D), so the
staging evidence is produced by code that was exercised offline first. Nothing here writes, except `apply_sql`, which
the caller uses deliberately (inside a transaction it controls).
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterable
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[3]
PROPOSAL_007 = REPO / "db" / "proposals" / "007_internpilot2_pipeline.proposed.sql"
ROLLBACK_007 = REPO / "db" / "proposals" / "007_rollback.proposed.sql"
MIGRATIONS_DIR = REPO / "supabase" / "migrations"
APPLIED_MIGRATIONS = (
    "20261025000000_001_initial.sql",
    "20261025000100_002_p0_review.sql",
    "20261025000200_003_p2_scout.sql",
    "20261027000000_004_p3_candidate_history.sql",
    "20261028000000_005_fact_review_audit.sql",
    "20261029000000_006_origin_trust.sql",
)
# SHA-256 of each applied migration file, pinned (P4.4 G-C2): identical to `main` 9f35ce5, i.e. the files the live
# project applied in October 2026. The staging baseline refuses to push anything else.
APPLIED_MIGRATION_SHA256 = {
    "20261025000000_001_initial.sql": "aff772c12d0c76406bcf440a9ac67040cdbbbea067fa392faa5b3f202700381e",
    "20261025000100_002_p0_review.sql": "d2fd33912ca4d9d874926c49b9497ddf21bc2105748cb9179ccf330828511c1a",
    "20261025000200_003_p2_scout.sql": "b2f36738ce0f1a4a86a4d6aef7d4f48502ccbda3ef771834129b6c020df5d73e",
    "20261027000000_004_p3_candidate_history.sql": "46359acd9ea70a28a91591dd8ac83ee5adecd2d9bf63fc6d2437594f522611c6",
    "20261028000000_005_fact_review_audit.sql": "d10039040336ce91ca0e6cb613fc629fd4fd41f2ee32acd3f05775c99c1fcd41",
    "20261029000000_006_origin_trust.sql": "0860023a4fe359915b13ef830039abcae69a2046ed67dc0dad97e63df66dee15",
}


def staged_007_name() -> str:
    """The name 007 gets when it is staged for `supabase db push`: `<version>_007_internpilot2_pipeline.sql`. The version
    is the one approved for G-D in db/release/sequence.json, later than every applied version (the Supabase CLI refuses a
    file that sorts before an applied migration), so it is read from the manifest and never fixed here."""
    from internpilot import release

    return release.entry("007").filename


PIPELINE_TABLES = ("pipeline_transitions", "opportunity_pipeline", "opportunity_events", "job_snapshots",
                   "notification_attempts", "candidate_screening_profiles")
APPEND_ONLY_TABLES = ("opportunity_events", "job_snapshots", "notification_attempts", "candidate_screening_profiles")
OWNER_TABLES = PIPELINE_TABLES[1:]
PIPELINE_FUNCTIONS = ("pipeline_actor()", "pipeline_register(uuid)", "pipeline_transition(uuid,text,jsonb,text)",
                      "pipeline_event(uuid,text,jsonb,text)", "save_screening_profile(jsonb,text)")
TRIGGER_FUNCTIONS = ("opportunity_pipeline_guard()", "notification_attempt_owner_check()")
TRIGGERS = {("opportunity_pipeline", "trg_opportunity_pipeline_guard"),
            ("opportunity_events", "trg_opportunity_events_immutable"),
            ("job_snapshots", "trg_job_snapshots_immutable"),
            ("notification_attempts", "trg_notification_attempts_immutable"),
            ("notification_attempts", "trg_notification_attempts_owner"),
            ("candidate_screening_profiles", "trg_candidate_screening_profiles_immutable")}
EVALUATION_COLUMNS = frozenset({"score", "eligibility", "hard_conflict", "evaluation_sha256", "inputs_sha256", "conditions",
                                "reasons", "history_ref", "jd_read_attempts", "document_attempts", "jd_changed_since_cv"})
# Existing candidate and application records that 007 (and its rollback) must leave exactly as they were.
PROTECTED_TABLES = ("app_owner", "candidate_profiles", "evidence_facts", "evidence_fact_reviews",
                    "evidence_fact_origin_exceptions", "candidate_documents", "applications", "application_packages",
                    "approvals", "execution_permissions", "resume_versions", "notifications", "jobs", "job_sources",
                    "job_evaluations", "prior_opportunities", "prior_opportunity_events", "import_batches",
                    "audit_events", "work_items", "agent_runs")

Check = tuple[str, bool, str]


def _rows(conn: Any, sql: str, args: Any = None) -> list[Any]:
    return list(conn.execute(sql, args).fetchall())


def _one(conn: Any, sql: str, args: Any = None) -> Any:
    row = conn.execute(sql, args).fetchone()
    return row[0] if row else None


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def apply_sql(conn: Any, path: Path) -> None:
    conn.execute(path.read_text(encoding="utf-8"))


# ---- static checks of the SQL files ----------------------------------------------------------------------------------
def strip_function_bodies(sql: str) -> str:
    return re.sub(r"\$\$.*?\$\$", "$$BODY$$", sql, flags=re.DOTALL)


def additive_violations(sql: str) -> list[str]:
    """Statements outside function bodies that would change or remove something that already exists."""
    bad: list[str] = []
    for stmt in strip_function_bodies(sql).split(";"):
        flat = re.sub(r"\s+", " ", " ".join(line.split("--")[0] for line in stmt.splitlines())).strip().lower()
        if not flat:
            continue
        if re.match(r"^(drop|truncate|delete|reset|update|insert into public\.(?!pipeline_transitions))", flat) or re.match(r"^alter table", flat) and re.search(r"\b(drop|rename|alter column|disable)\b", flat):
            bad.append(flat[:120])
        elif re.match(r"^alter table (if exists )?(only )?public\.(\w+)", flat):
            t = re.match(r"^alter table (?:if exists )?(?:only )?public\.(\w+)", flat)
            if t and t.group(1) not in PIPELINE_TABLES:
                bad.append(flat[:120])
    return bad


def staged_copy_matches(staged: Path, proposal: Path = PROPOSAL_007) -> bool:
    return staged.read_bytes() == proposal.read_bytes()


# ---- catalogue snapshot ----------------------------------------------------------------------------------------------
def catalogue_snapshot(conn: Any) -> dict[str, list[Any]]:
    """Deterministic description of the public schema (plus storage policies): tables and columns, RLS, constraints,
    indexes, triggers, functions, policies and privileges. Two snapshots compare equal only if nothing changed."""
    snap: dict[str, list[Any]] = {}
    snap["tables"] = [list(r) for r in _rows(conn, """
        select c.relname, c.relkind::text, c.relrowsecurity from pg_class c
        where c.relnamespace = 'public'::regnamespace and c.relkind in ('r','v','m','p') order by 1""")]
    snap["columns"] = [list(r) for r in _rows(conn, """
        select c.relname, a.attname, format_type(a.atttypid, a.atttypmod), a.attnotnull,
               coalesce(pg_get_expr(d.adbin, d.adrelid), ''), a.attidentity::text
        from pg_attribute a join pg_class c on c.oid = a.attrelid
        left join pg_attrdef d on d.adrelid = a.attrelid and d.adnum = a.attnum
        where c.relnamespace = 'public'::regnamespace and c.relkind in ('r','v','p') and a.attnum > 0 and not a.attisdropped
        order by 1, 2""")]
    snap["constraints"] = [list(r) for r in _rows(conn, """
        select c.relname, k.conname, pg_get_constraintdef(k.oid) from pg_constraint k join pg_class c on c.oid = k.conrelid
        where c.relnamespace = 'public'::regnamespace order by 1, 2""")]
    snap["indexes"] = [list(r) for r in _rows(conn, """
        select tablename, indexname, indexdef from pg_indexes where schemaname = 'public' order by 1, 2""")]
    snap["triggers"] = [list(r) for r in _rows(conn, """
        select c.relname, t.tgname, pg_get_triggerdef(t.oid), t.tgenabled::text from pg_trigger t join pg_class c on c.oid = t.tgrelid
        where c.relnamespace = 'public'::regnamespace and not t.tgisinternal order by 1, 2""")]
    snap["functions"] = [list(r) for r in _rows(conn, """
        select p.proname || '(' || pg_get_function_identity_arguments(p.oid) || ')', md5(p.prosrc), p.prosecdef,
               coalesce(array_to_string(p.proconfig, ','), '')
        from pg_proc p where p.pronamespace = 'public'::regnamespace
          and not exists (select 1 from pg_depend d where d.classid = 'pg_proc'::regclass and d.objid = p.oid
                          and d.deptype = 'e')   -- extension functions (pgcrypto in public on a bare server)
        order by 1""")]
    snap["policies"] = [list(r) for r in _rows(conn, """
        select schemaname, tablename, policyname, cmd, array_to_string(roles, ','), coalesce(qual, ''), coalesce(with_check, '')
        from pg_policies where schemaname in ('public', 'storage') order by 1, 2, 3""")]
    snap["table_grants"] = [list(r) for r in _rows(conn, """
        select table_name, grantee, privilege_type from information_schema.role_table_grants
        where table_schema = 'public' and grantee in ('anon','authenticated','service_role','PUBLIC') order by 1, 2, 3""")]
    snap["column_grants"] = [list(r) for r in _rows(conn, """
        select table_name, column_name, grantee, privilege_type from information_schema.role_column_grants
        where table_schema = 'public' and grantee in ('anon','authenticated','service_role','PUBLIC')
          and (table_name, grantee, privilege_type) not in (
              select table_name, grantee, privilege_type from information_schema.role_table_grants where table_schema = 'public')
        order by 1, 2, 3, 4""")]
    snap["function_grants"] = [list(r) for r in _rows(conn, """
        select p.proname || '(' || pg_get_function_identity_arguments(p.oid) || ')', r.rolname,
               has_function_privilege(r.oid, p.oid, 'execute')
        from pg_proc p cross join pg_roles r
        where p.pronamespace = 'public'::regnamespace and r.rolname in ('anon','authenticated','service_role')
          and not exists (select 1 from pg_depend d where d.classid = 'pg_proc'::regclass and d.objid = p.oid
                          and d.deptype = 'e')
        order by 1, 2""")]
    return snap


def snapshot_digest(snap: dict[str, list[Any]]) -> str:
    return hashlib.sha256(repr(sorted(snap.items())).encode()).hexdigest()


def without_007(snap: dict[str, list[Any]]) -> dict[str, list[Any]]:
    """The snapshot minus every object 007 creates: what must equal the pre-007 snapshot."""
    tables = set(PIPELINE_TABLES)
    funcs = {f.split("(", 1)[0] for f in PIPELINE_FUNCTIONS + TRIGGER_FUNCTIONS}
    out: dict[str, list[Any]] = {}
    for k, rows in snap.items():
        if k in ("functions", "function_grants"):
            out[k] = [r for r in rows if str(r[0]).split("(", 1)[0] not in funcs]
        elif k == "policies":
            out[k] = [r for r in rows if not (r[0] == "public" and r[1] in tables)]
        else:
            out[k] = [r for r in rows if r[0] not in tables]
    return out


def snapshot_diff(a: dict[str, list[Any]], b: dict[str, list[Any]]) -> list[str]:
    diffs: list[str] = []
    for k in sorted(set(a) | set(b)):
        ra = {tuple(map(str, r)) for r in a.get(k, [])}
        rb = {tuple(map(str, r)) for r in b.get(k, [])}
        for r in sorted(ra - rb)[:5]:
            diffs.append(f"{k}: only before: {' | '.join(r)[:160]}")
        for r in sorted(rb - ra)[:5]:
            diffs.append(f"{k}: only after: {' | '.join(r)[:160]}")
    return diffs


# ---- existing records ------------------------------------------------------------------------------------------------
def records_fingerprint(conn: Any, tables: Iterable[str] = PROTECTED_TABLES) -> dict[str, list[Any]]:
    """Row count and an order-independent digest per table. Values never leave the database: only md5 digests do."""
    out: dict[str, list[Any]] = {}
    for t in tables:
        if not _one(conn, "select to_regclass(%s) is not null", (f"public.{t}",)):
            out[t] = [None, None]
            continue
        row = conn.execute(f"select count(*), md5(coalesce(string_agg(md5(x::text), '' order by md5(x::text)), '')) "
                           f"from public.{t} x").fetchone()
        out[t] = [int(row[0]), row[1]]
    return out


# ---- 007 checks ------------------------------------------------------------------------------------------------------
def objects_present(conn: Any) -> dict[str, bool]:
    present = {f"table {t}": bool(_one(conn, "select to_regclass(%s) is not null", (f"public.{t}",))) for t in PIPELINE_TABLES}
    for f in PIPELINE_FUNCTIONS + TRIGGER_FUNCTIONS:
        present[f"function {f}"] = bool(_one(conn, "select to_regprocedure(%s) is not null", (f"public.{f}",)))
    return present


def no_007_objects(conn: Any) -> Check:
    found = [k for k, v in objects_present(conn).items() if v]
    return ("no 007 object exists yet", not found, ", ".join(found[:6]))


def verify_007_schema(conn: Any) -> list[Check]:
    checks: list[Check] = []
    present = objects_present(conn)
    missing = [k for k, v in present.items() if not v]
    checks.append(("all 007 tables and functions exist", not missing, ", ".join(missing)))
    trig = {(r[0], r[1]) for r in _rows(conn, """
        select c.relname, t.tgname from pg_trigger t join pg_class c on c.oid = t.tgrelid
        where c.relnamespace = 'public'::regnamespace and not t.tgisinternal and t.tgenabled <> 'D'""")}
    checks.append(("guard, owner-check and immutability triggers exist and are enabled", TRIGGERS <= trig,
                   ", ".join(sorted(f"{a}.{b}" for a, b in TRIGGERS - trig))))
    rls = {r[0]: r[1] for r in _rows(conn, "select relname, relrowsecurity from pg_class where relnamespace = 'public'::regnamespace and relname = any(%s)", (list(PIPELINE_TABLES),))}
    checks.append(("RLS enabled on all six 007 tables", all(rls.get(t) for t in PIPELINE_TABLES), str({t: rls.get(t) for t in PIPELINE_TABLES})))
    pol = {(r[0], r[1], r[2], r[3], r[4]) for r in _rows(conn, """
        select tablename, policyname, cmd, array_to_string(roles, ','), coalesce(qual, '') from pg_policies
        where schemaname = 'public' and tablename = any(%s)""", (list(PIPELINE_TABLES),))}
    want = {("pipeline_transitions", "read_pipeline_transitions", "SELECT", "authenticated")}
    want |= {(t, f"owner_select_{t}", "SELECT", "authenticated") for t in OWNER_TABLES}
    have = {(a, b, c, d) for a, b, c, d, _ in pol}
    checks.append(("policies: read-only, authenticated only, one per table", have == want,
                   f"missing={sorted(want - have)} extra={sorted(have - want)}"))
    owner_quals = {a: q for a, b, c, d, q in pol if b.startswith("owner_select_")}
    checks.append(("owner policies filter on owner_id = auth.uid()",
                   all("owner_id" in q and "auth.uid()" in q for q in owner_quals.values()) and len(owner_quals) == len(OWNER_TABLES),
                   str(sorted(owner_quals))))
    pub = _one(conn, "select to_regclass('pg_catalog.pg_publication_tables') is not null")
    realtime: list[str] = []
    if pub:
        realtime = [r[0] for r in _rows(conn, "select tablename from pg_publication_tables where pubname = 'supabase_realtime' and schemaname = 'public' and tablename = any(%s)", (list(PIPELINE_TABLES),))]
    checks.append(("no 007 table is published to realtime", not realtime, ", ".join(realtime)))
    return checks


def _table_privs(conn: Any, table: str, role: str) -> set[str]:
    privs = set()
    for p in ("SELECT", "INSERT", "UPDATE", "DELETE", "TRUNCATE"):
        if _one(conn, "select has_table_privilege(%s, %s, %s)", (role, f"public.{table}", p)):
            privs.add(p)
    return privs


def verify_007_privileges(conn: Any) -> list[Check]:
    """Effective privileges, measured with has_*_privilege, whatever the project's default grants are."""
    checks: list[Check] = []
    roles = {r[0] for r in _rows(conn, "select rolname from pg_roles where rolname in ('anon','authenticated','service_role')")}
    if roles != {"anon", "authenticated", "service_role"}:
        return [("Supabase API roles exist", False, str(sorted(roles)))]
    for t in PIPELINE_TABLES:
        anon = _table_privs(conn, t, "anon")
        checks.append((f"anon has no privilege on {t}", not anon, str(sorted(anon))))
        auth = _table_privs(conn, t, "authenticated")
        checks.append((f"authenticated may only read {t}", auth == {"SELECT"}, str(sorted(auth))))
        svc = _table_privs(conn, t, "service_role")
        if t in APPEND_ONLY_TABLES:
            checks.append((f"service_role cannot rewrite or empty {t}", not ({"UPDATE", "DELETE", "TRUNCATE"} & svc), str(sorted(svc))))
        if t == "opportunity_pipeline":
            checks.append(("service_role cannot insert, delete or truncate opportunity_pipeline", not ({"INSERT", "DELETE", "TRUNCATE"} & svc), str(sorted(svc))))
            cols = [r[0] for r in _rows(conn, "select attname from pg_attribute where attrelid = 'public.opportunity_pipeline'::regclass and attnum > 0 and not attisdropped")]
            upd = {c for c in cols if _one(conn, "select has_column_privilege('service_role', 'public.opportunity_pipeline', %s, 'UPDATE')", (c,))}
            checks.append(("service_role may update the evaluation columns only", upd == set(EVALUATION_COLUMNS),
                           f"extra={sorted(upd - EVALUATION_COLUMNS)} missing={sorted(EVALUATION_COLUMNS - upd)}"))
    for f in PIPELINE_FUNCTIONS:
        ex = {r: bool(_one(conn, "select has_function_privilege(%s, %s, 'execute')", (r, f"public.{f}"))) for r in ("anon", "authenticated", "service_role")}
        checks.append((f"execute {f}: authenticated and service_role only", ex == {"anon": False, "authenticated": True, "service_role": True}, str(ex)))
    for f in TRIGGER_FUNCTIONS:
        ex = {r: bool(_one(conn, "select has_function_privilege(%s, %s, 'execute')", (r, f"public.{f}"))) for r in ("anon", "authenticated")}
        checks.append((f"trigger function {f} not executable by API roles", not any(ex.values()), str(ex)))
    return checks


def expected_007_grants() -> list[list[str]]:
    """The exact grants section 8 of proposal 007 leaves PUBLIC and the API roles on 007's own objects, as
    [kind, object, grantee, privilege] with function arguments left out: 29 rows, whatever the project's default
    privileges were (legacy, 2026 or proposal 009)."""
    rows = [["table", f"public.{t}", "authenticated", "SELECT"] for t in PIPELINE_TABLES]
    rows += [["column", f"public.opportunity_pipeline.{c}", "service_role", "SELECT"] for c in ("job_id", "owner_id")]
    rows += [["column", f"public.opportunity_pipeline.{c}", "service_role", "UPDATE"] for c in sorted(EVALUATION_COLUMNS)]
    rows += [["function", f"public.{f.split('(', 1)[0]}", role, "EXECUTE"]
             for f in PIPELINE_FUNCTIONS for role in ("authenticated", "service_role")]
    return sorted(rows)


def split_007_acl(acl: Iterable[Iterable[Any]]) -> tuple[list[list[Any]], list[list[str]]]:
    """An exact-grant snapshot (privileges.acl_snapshot) split in two: the rows on everything 001-006 created, exactly
    as given, and the rows on 007's own tables, columns, sequences and functions, in the shape of
    expected_007_grants(). A grant option on a 007 object is kept visible, so it can never compare equal."""
    funcs = {f.split("(", 1)[0] for f in PIPELINE_FUNCTIONS + TRIGGER_FUNCTIONS}
    rest: list[list[Any]] = []
    seven: list[list[str]] = []
    for row in acl:
        kind, obj, grantee, priv, grantable = list(row)
        name = str(obj).split("(", 1)[0]
        leaf = name.split(".")[1] if "." in name else name
        mine = ((kind in ("table", "view", "column") and leaf in PIPELINE_TABLES)
                or (kind == "function" and leaf in funcs)
                or (kind == "sequence" and any(leaf.startswith(f"{t}_") for t in PIPELINE_TABLES)))
        if mine:
            seven.append([str(kind), name, str(grantee), str(priv) + (" WITH GRANT OPTION" if grantable else "")])
        else:
            rest.append([kind, obj, grantee, priv, grantable])
    return rest, sorted(seven)


# ---- proposal 008: upload verification (docs/v2/22) -----------------------------------------------------------------
PROPOSAL_008 = REPO / "db" / "proposals" / "008_upload_verification.proposed.sql"
ROLLBACK_008 = REPO / "db" / "proposals" / "008_rollback.proposed.sql"
PROPOSAL_010 = REPO / "db" / "proposals" / "010_daily_cv_cap.proposed.sql"      # the daily CV cap (docs/v2/55, s. 31)
ROLLBACK_010 = REPO / "db" / "proposals" / "010_rollback.proposed.sql"
FUNCTION_008 = "reject_candidate_document(uuid,text)"
POLICY_008 = ("storage", "objects", "owner_delete_unverified_objects")
UPLOAD_LIMIT_BYTES = 10485760
_PDF, _DOCX = "application/pdf", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
BUCKETS_SQL = "select id, public, file_size_limit, allowed_mime_types from storage.buckets order by id"
BUCKETS_BEFORE_008 = [["application-receipts", False, None, None], ["candidate-originals", False, None, None],
                      ["tailored-resumes", False, None, None]]
BUCKETS_AFTER_008 = [["application-receipts", False, UPLOAD_LIMIT_BYTES, [_PDF, _DOCX, "image/png", "image/jpeg"]],
                     ["candidate-originals", False, UPLOAD_LIMIT_BYTES, [_PDF, _DOCX]],
                     ["tailored-resumes", False, UPLOAD_LIMIT_BYTES, [_PDF, _DOCX]]]
# What 008 adds to the schema inventory, recorded from the offline rehearsal (scripts/g008_rehearsal.py
# --write-expected): its function row (body digest, SECURITY DEFINER, search path), the function's grant rows and its
# policy on storage.objects with the definition as PostgreSQL stores it. A test keeps the file current.
EXPECTED_008 = REPO / "agents" / "src" / "internpilot" / "data" / "inventory_008_2026.json"


def staged_008_name() -> str:
    """`<version>_008_upload_verification.sql`, the version approved for the 008 gate in db/release/sequence.json."""
    from internpilot import release

    return release.entry("008").filename


def buckets(conn: Any) -> list[list[Any]]:
    """The storage buckets with their limits (three rows on a project with 002 applied)."""
    return [list(r) for r in _rows(conn, BUCKETS_SQL)]


def split_008(snap: dict[str, list[Any]]) -> tuple[dict[str, list[Any]], dict[str, list[Any]]]:
    """A schema inventory split in two: everything except 008's objects, and 008's own rows (its function, the
    function's grant rows, its policy on storage.objects)."""
    name = FUNCTION_008.split("(", 1)[0]

    def mine(kind: str, row: Any) -> bool:
        if kind in ("functions", "function_grants"):
            return str(row[0]).split("(", 1)[0] == name
        return kind == "policies" and tuple(row[:3]) == POLICY_008

    rest = {k: [r for r in rows if not mine(k, r)] for k, rows in snap.items()}
    own = {k: [r for r in rows if mine(k, r)] for k, rows in snap.items()}
    return rest, {k: v for k, v in own.items() if v}


def without_008(snap: dict[str, list[Any]]) -> dict[str, list[Any]]:
    return split_008(snap)[0]


def expected_008() -> dict[str, list[Any]]:
    data: dict[str, list[Any]] = json.loads(EXPECTED_008.read_text(encoding="utf-8"))
    return data


def expected_008_grants() -> list[list[str]]:
    """The one grant 008 leaves PUBLIC and the API roles: EXECUTE on its function for the signed-in owner's role."""
    return [["function", f"public.{FUNCTION_008.split('(', 1)[0]}", "authenticated", "EXECUTE"]]


def split_008_acl(acl: Iterable[Iterable[Any]]) -> tuple[list[list[Any]], list[list[str]]]:
    """An exact-grant snapshot split in two: the rows on everything else, exactly as given, and the rows on 008's
    function in the shape of expected_008_grants() (a grant option stays visible)."""
    want = f"public.{FUNCTION_008.split('(', 1)[0]}"
    rest: list[list[Any]] = []
    eight: list[list[str]] = []
    for row in acl:
        kind, obj, grantee, priv, grantable = list(row)
        if kind == "function" and str(obj).split("(", 1)[0] == want:
            eight.append([str(kind), want, str(grantee), str(priv) + (" WITH GRANT OPTION" if grantable else "")])
        else:
            rest.append([kind, obj, grantee, priv, grantable])
    return rest, sorted(eight)


def objects_present_008(conn: Any) -> dict[str, bool]:
    return {
        f"function {FUNCTION_008}": bool(_one(conn, "select to_regprocedure(%s) is not null", (f"public.{FUNCTION_008}",))),
        f"policy {POLICY_008[2]} on storage.objects": bool(_one(
            conn, "select exists (select 1 from pg_policies where schemaname = %s and tablename = %s and policyname = %s)", POLICY_008)),
        "bucket limits": buckets(conn) != BUCKETS_BEFORE_008,
    }


def no_008_objects(conn: Any) -> Check:
    found = [k for k, v in objects_present_008(conn).items() if v]
    return ("proposal 008 is not applied: no function, no delete policy, the three private buckets without limits",
            not found, ", ".join(found))


def no_010_objects(conn: Any) -> Check:
    """Before 010: neither of its tables nor its functions exists."""
    names = [n for n, q in (("cv_daily_counts", "select to_regclass('public.cv_daily_counts') is not null"),
                            ("cv_daily_ledger", "select to_regclass('public.cv_daily_ledger') is not null"),
                            ("cv_cap_today()", "select to_regprocedure('public.cv_cap_today()') is not null"),
                            ("reserve_cv_slot(text,integer)",
                             "select to_regprocedure('public.reserve_cv_slot(text,integer)') is not null")) if _one(conn, q)]
    return ("no object of 010 exists yet", not names, ", ".join(names))


def verify_010(conn: Any) -> list[Check]:
    """What 010 must leave (docs/v2/55, section 31): two tables with row-level security and no API-role privilege, two
    SECURITY DEFINER functions with a fixed search_path, executable by service_role only, and the cap of 10. Read-only."""
    checks: list[Check] = []
    rls = _rows(conn, "select relname, relrowsecurity from pg_class where oid in "
                      "(to_regclass('public.cv_daily_counts'), to_regclass('public.cv_daily_ledger')) order by 1")
    checks.append(("both tables exist with row-level security on", [list(x) for x in rls] ==
                   [["cv_daily_counts", True], ["cv_daily_ledger", True]], str(rls)))
    if len(rls) == 2:
        granted = [f"{r} {p} {t}" for r in ("public", "anon", "authenticated", "service_role")
                   for t in ("cv_daily_counts", "cv_daily_ledger") for p in ("SELECT", "INSERT", "UPDATE", "DELETE", "TRUNCATE")
                   if _one(conn, "select has_table_privilege(%s, %s, %s)", (r, f"public.{t}", p))]
        checks.append(("no API role has a privilege on either table", not granted, ", ".join(granted)[:120]))
    for sig in ("cv_cap_today()", "reserve_cv_slot(text,integer)"):
        row = _rows(conn, "select p.prosecdef, coalesce(array_to_string(p.proconfig, ','), '') from pg_proc p "
                          "where p.oid = to_regprocedure(%s)", (f"public.{sig}",))
        checks.append((f"{sig} is SECURITY DEFINER with search_path=public, pg_temp",
                       bool(row) and row[0][0] is True and row[0][1] == "search_path=public, pg_temp", str(row)))
        ex = {r: bool(_one(conn, "select has_function_privilege(%s, %s, 'execute')", (r, f"public.{sig}"))) if row else None
              for r in ("public", "anon", "authenticated", "service_role")}
        checks.append((f"execute {sig}: service_role only", ex == {"public": False, "anon": False, "authenticated": False,
                                                                   "service_role": True}, str(ex)))
    src = _one(conn, "select prosrc from pg_proc where oid = to_regprocedure('public.reserve_cv_slot(text,integer)')") or ""
    checks.append(("the cap is 10 and the day is the local date in Asia/Singapore",
                   "v_cap constant integer := 10" in src and "Asia/Singapore" in src, ""))
    return checks


def verify_008(conn: Any) -> list[Check]:
    """What 008 must leave: its function as reviewed and callable by the signed-in owner's role only, its delete policy
    with the rehearsed definition, and the three bucket rows with the reviewed limits. Read-only."""
    checks: list[Check] = []
    exp = expected_008()
    own = split_008(json.loads(json.dumps(catalogue_snapshot(conn), default=str)))[1]
    row = _rows(conn, """select p.prosecdef, coalesce(array_to_string(p.proconfig, ','), ''), pg_get_userbyid(p.proowner),
                                pg_get_userbyid((select relowner from pg_class where oid = 'public.app_owner'::regclass))
                           from pg_proc p where p.oid = to_regprocedure(%s)""", (f"public.{FUNCTION_008}",))
    ok = bool(row) and row[0][0] is True and row[0][1] == "search_path=public, pg_temp" and row[0][2] == row[0][3]
    checks.append((f"{FUNCTION_008} exists, is SECURITY DEFINER with search_path=public, pg_temp and belongs to the table owner",
                   ok, str(list(row[0])) if row else "missing"))
    checks.append(("its body is the reviewed one (same source digest as the rehearsal)", own.get("functions") == exp["functions"],
                   str([r[1] for r in own.get("functions", [])])[:60]))
    ex = {r: bool(_one(conn, "select has_function_privilege(%s, %s, 'execute')", (r, f"public.{FUNCTION_008}"))) if row else None
          for r in ("public", "anon", "authenticated", "service_role")}
    checks.append((f"execute {FUNCTION_008}: authenticated only", ex == {"public": False, "anon": False, "authenticated": True,
                                                                         "service_role": False}, str(ex)))
    pol = own.get("policies", [])
    checks.append((f"policy {POLICY_008[2]} exists on storage.objects: DELETE, authenticated only",
                   len(pol) == 1 and list(pol[0][3:5]) == ["DELETE", "authenticated"], str([p[3:5] for p in pol])))
    checks.append(("the policy's definition equals the rehearsed one (owner's folder, two buckets, pending or failed rows only)",
                   pol == exp["policies"], ""))
    deleting = [r[0] for r in _rows(conn, "select policyname from pg_policies where schemaname = 'storage' and tablename = 'objects' "
                                          "and cmd in ('DELETE', 'ALL') order by 1")]
    checks.append(("it is the only policy that lets anyone delete from storage.objects", deleting == [POLICY_008[2]], str(deleting)))
    checks.append(("the three private buckets carry the reviewed limits (10,485,760 bytes; PDF and DOCX; PNG and JPEG for receipts)",
                   buckets(conn) == BUCKETS_AFTER_008, str([b[:3] for b in buckets(conn)])))
    return checks


def transition_count() -> int:
    """How many reference rows 007 inserts into pipeline_transitions (generated from the state machine)."""
    from internpilot.pipeline.state import TRANSITIONS

    return sum(len(ts) for ts in TRANSITIONS.values())


def table_rows(conn: Any) -> dict[str, int]:
    """Row count of every table in public (names from the catalogue, never from input)."""
    return {r[0]: int(_one(conn, f'select count(*) from public."{r[0]}"')) for r in _rows(
        conn, "select relname from pg_class where relnamespace = 'public'::regnamespace and relkind = 'r' order by 1")}


def only_reference_rows(conn: Any) -> Check:
    """After 007 the only rows in public are the reference rows of pipeline_transitions; every other table is empty."""
    rows, want = table_rows(conn), transition_count()
    other = sorted(t for t, n in rows.items() if n and t != "pipeline_transitions")
    return (f"no data apart from the {want} reference rows of pipeline_transitions: every other application table is empty",
            rows.get("pipeline_transitions") == want and not other,
            f"pipeline_transitions={rows.get('pipeline_transitions')}" + (f"; rows in {', '.join(other)}" if other else ""))


def transitions_match_state_machine(conn: Any) -> Check:
    from internpilot.pipeline.state import OVERRIDES, OWNER_ONLY_TARGETS, TRANSITIONS

    rows = _rows(conn, "select from_state, to_state, owner_only, is_override from public.pipeline_transitions")
    db_all = {(a, b) for a, b, _, _ in rows}
    want = {(a.value, b.value) for a, ts in TRANSITIONS.items() for b in ts}
    db_owner = {(a, b) for a, b, o, _ in rows if o}
    want_owner = {(a.value, b.value) for a, ts in TRANSITIONS.items() for b in ts if b in OWNER_ONLY_TARGETS}
    db_over = {(a, b) for a, b, _, ov in rows if ov}
    want_over = {(a.value, b.value) for a, b in OVERRIDES}
    ok = db_all == want and db_owner == want_owner and db_over == want_over
    return ("pipeline_transitions equals the state machine (transitions, owner-only, overrides)", ok,
            f"{len(db_all)} transitions, {len(db_owner)} owner-only, {len(db_over)} overrides")


def migration_history(conn: Any) -> list[str] | None:
    if not _one(conn, "select to_regclass('supabase_migrations.schema_migrations') is not null"):
        return None
    return [r[0] for r in _rows(conn, "select version from supabase_migrations.schema_migrations order by 1")]


def versions(names: Iterable[str]) -> list[str]:
    return [n.split("_", 1)[0] for n in names]
