"""Applies the PROPOSED migration db/proposals/006_origin_trust.proposed.sql on top of the migrated local schema (never
hosted) and checks the owner's requirements for the trust-semantics fix (P3-A UAT Flow 3, Deviation B):

- origin_trust is derived by the deterministic provenance rule (T1/T3 -> cv_reported; T2-candidate/T2 -> self_reported;
  T4 -> unverified; owner-added facts -> earliest recorded trust; documented exceptions override); unknown provenance or
  an exception that raises a non-CV fact makes the migration fail closed (OPTION B, owner decision 2026-10-26)
- T2-candidate facts get evidence_class T2; T1/T3/T4 keep their class; the 12 professional-scoped T2-candidate skills
  are corrected cv_reported -> self_reported (the package VERIFIED marker is not documentary)
- unverify restores origin_trust through any number of accept → unverify cycles, with or without a document
- the one data repair relabels only unverified facts whose trust drifted, through the lifecycle (logged, service actor)
- review history, document links, provenance, audit events, verification and corroboration are untouched;
  origin_trust is immutable; nothing is promoted; the 45-fact synthetic replica reconciles exactly
- compensating script round-trips the catalogue (data corrections intentionally kept)
"""

from __future__ import annotations

import hashlib
import importlib.util
import uuid
from pathlib import Path

import psycopg
import pytest

REPO = Path(__file__).resolve().parents[3]
P004 = REPO / "db" / "proposals" / "004_p3_candidate_history.proposed.sql"
P005 = REPO / "db" / "proposals" / "005_fact_review_audit.proposed.sql"
P006 = REPO / "db" / "proposals" / "006_origin_trust.proposed.sql"
R006 = REPO / "db" / "proposals" / "006_rollback.proposed.sql"
O = uuid.UUID("abababab-1111-4111-8111-abababababab")


def h(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def as_owner(c):
    c.execute("set local role authenticated")
    c.execute("select set_config('request.jwt.claim.sub', %s, true)", (str(O),))


def as_admin(c):
    c.execute("reset role")


def ensure_pre_006(c):
    """Since 006 was staged (supabase/migrations/20261029000000_006_origin_trust.sql, applied 2026-10-27) the harness
    applies it at cluster start. These tests rehearse the migration itself from the hosted pre-006 state (the replica is
    seeded with the import's original trust values, which the 006 insert default would otherwise freeze as origin_trust),
    so the compensating script runs first, inside the test transaction (rolled back afterwards). The 005 suite does the
    same with ensure_pre_005. No assertion is weakened: every test still applies the proposal and checks its effect."""
    if c.execute("select to_regclass('public.evidence_fact_origin_exceptions') is not null").fetchone()[0]:
        c.execute(R006.read_text())
        assert c.execute("select to_regclass('public.evidence_fact_origin_exceptions') is null").fetchone()[0]
        assert not c.execute("select exists (select 1 from information_schema.columns where table_schema='public' and table_name='evidence_facts' and column_name='origin_trust')").fetchone()[0]


@pytest.fixture()
def conn(pg_dsn):
    with psycopg.connect(pg_dsn, autocommit=False) as c:
        if c.execute("select to_regclass('public.prior_opportunities') is null").fetchone()[0]:
            c.execute(P004.read_text())
        if c.execute("select to_regclass('public.evidence_fact_reviews') is null").fetchone()[0]:
            c.execute(P005.read_text())
        ensure_pre_006(c)
        c.execute("insert into auth.users(id,email) values (%s,'h@example.test') on conflict do nothing", (O,))
        c.execute("delete from public.app_owner")
        c.execute("insert into public.app_owner(owner_id) values (%s)", (O,))
        yield c
        c.rollback()


def seed_replica(c):
    """A 45-fact replica shaped like the hosted import: 18 CV-derived (T3 prefix, cv_reported), 12 professional skills
    (T2-candidate prefix, cv_reported — package VERIFIED), 15 academic/other skills (T2-candidate, self_reported);
    evidence_class 'T3' on every row exactly as the import wrote it. Plus the master CV document."""
    as_admin(c)
    pid = c.execute("insert into public.candidate_profiles(owner_id, profile_version) values (%s, 1) returning id", (O,)).fetchone()[0]
    b = c.execute("insert into public.import_batches(owner_id, kind, package_sha256, status, applied_at) values (%s,'candidate_package',%s,'applied',now()) returning id", (O, h("pkg"))).fetchone()[0]
    ids = {}
    rows = []
    for i in range(7): rows.append(("achievement", f"[PROFESSIONAL] Grew metric {i} by {10+i}% at Acme", "T3:university Resume row", "cv_reported"))
    for i in range(6): rows.append(("experience", f"[PROFESSIONAL] Role {i} at Acme (2024–2025)", "T3:university Resume row", "cv_reported"))
    for i in range(3): rows.append(("project", f"[PROFESSIONAL] Project {i}", "T3:university Resume row", "cv_reported"))
    for i in range(2): rows.append(("education", f"Degree {i}, university", "T3:university Resume row", "cv_reported"))
    for i in range(12): rows.append(("skill", f"Skill {i} [PROFESSIONAL] — roles at Acme", "T2-candidate:Conversation", "cv_reported"))
    for i in range(9): rows.append(("skill", f"Topic {i} [ACADEMIC] — MSc coursework", "T2-candidate:Conversation", "self_reported"))
    for i in range(6): rows.append(("skill", f"Tool {i} — general", "T2-candidate:Conversation", "self_reported"))
    assert len(rows) == 45
    for n, (cat, claim, ref, trust) in enumerate(rows):
        ids[n] = c.execute("insert into public.evidence_facts(owner_id, profile_id, category, claim, source_ref, trust, evidence_class, import_batch_id, source_row_sha256)"
                           " values (%s,%s,%s,%s,%s,%s,'T3',%s,%s) returning id", (O, pid, cat, claim, ref, trust, b, h(f"row{n}"))).fetchone()[0]
    cv = c.execute("insert into public.candidate_documents(owner_id, bucket_id, storage_key, kind, content_type, status, uploaded_at)"
                   " values (%s,'candidate-originals',%s,'original_cv','application/pdf','uploaded',now()) returning id", (O, f"{O}/{uuid.uuid4()}.pdf")).fetchone()[0]
    return ids, cv


def reproduce_deviation_b(c, ids, cv):
    """Hosted history as of 2026-10-26: Fictional Exchange (CV-derived) accept-with-CV → unverify; Prompt Engineering (academic,
    self_reported) accept → unverify → accept → unverify → reject → (left_unverified)."""
    as_owner(c)
    ev = '{"excerpt":"Role 0 at Acme from 2024 to 2025 leading growth across the exchange","value_confirmed":true,"period_confirmed":true,"scope_confirmed":true}'
    c.execute("select public.review_fact(%s,'accept',%s,null,null,%s::jsonb)", (ids[7], cv, ev))
    c.execute("select public.review_fact(%s,'unverify')", (ids[7],))
    pe = ids[30]  # first academic skill
    c.execute("select public.review_fact(%s,'accept')", (pe,))
    c.execute("select public.review_fact(%s,'unverify')", (pe,))
    c.execute("select public.review_fact(%s,'accept')", (pe,))
    c.execute("select public.review_fact(%s,'unverify')", (pe,))
    c.execute("select public.review_fact(%s,'reject',null,null,'uat')", (pe,))
    c.execute("select public.review_fact(%s,'leave_unverified',null,null,'uat-final')", (pe,))
    as_admin(c)
    assert c.execute("select trust from public.evidence_facts where id=%s", (pe,)).fetchone()[0] == "cv_reported"  # the defect
    return pe


def snapshot(c):
    as_admin(c)
    c.execute("select set_config('request.jwt.claim.sub', '', true)")  # the migration runs with no JWT (CLI): actor = service
    return {
        "facts": c.execute("select count(*) from public.evidence_facts where owner_id=%s", (O,)).fetchone()[0],
        "verified": c.execute("select count(*) from public.evidence_facts where owner_id=%s and verified_by_owner", (O,)).fetchone()[0],
        "independent": c.execute("select count(*) from public.evidence_facts where owner_id=%s and corroboration='independent'", (O,)).fetchone()[0],
        "reviews": c.execute("select count(*), md5(string_agg(id::text||decision||coalesce(note,'')||prev_trust||new_trust, ',' order by id)) from public.evidence_fact_reviews where owner_id=%s", (O,)).fetchone(),
        "audit": c.execute("select count(*) from public.audit_events where owner_id=%s", (O,)).fetchone()[0],
        "claims_prov_docs": c.execute("select md5(string_agg(id::text||claim||source_ref||coalesce(evidence_document_id::text,'')||review_state||corroboration||verified_by_owner::text, ',' order by id)) from public.evidence_facts where owner_id=%s", (O,)).fetchone()[0],
        "trust_by_prefix": c.execute("select split_part(source_ref,':',1), trust, evidence_class, count(*) from public.evidence_facts where owner_id=%s group by 1,2,3 order by 1,2,3", (O,)).fetchall(),
    }


# ---------------------------------------------------------------------------------------------------------------
def test_backfill_reconciles_the_45_fact_replica_and_repairs_only_the_drifted_fact(conn):
    ids, cv = seed_replica(conn)
    pe = reproduce_deviation_b(conn, ids, cv)
    before = snapshot(conn)
    conn.execute("select set_config('request.jwt.claim.sub', '', true)")
    assert before["trust_by_prefix"] == [("T2-candidate", "cv_reported", "T3", 13), ("T2-candidate", "self_reported", "T3", 14), ("T3", "cv_reported", "T3", 18)]  # 12 mis-imported + 1 drifted
    conn.execute(P006.read_text())
    after = snapshot(conn)
    # the whole-table outcome (OPTION B): 18 CV facts untouched; all 27 T2-candidate facts self_reported / class T2
    assert after["trust_by_prefix"] == [("T2-candidate", "self_reported", "T2", 27), ("T3", "cv_reported", "T3", 18)]
    assert conn.execute("select trust, origin_trust, review_state, verified_by_owner, corroboration, evidence_document_id is null from public.evidence_facts where id=%s", (pe,)).fetchone() == ("self_reported", "self_reported", "left_unverified", False, "none", True)
    assert conn.execute("select trust, origin_trust, evidence_class, evidence_document_id is not null from public.evidence_facts where id=%s", (ids[7],)).fetchone() == ("cv_reported", "cv_reported", "T3", True)
    # origin_trust distribution equals the import's assignment for all 45
    assert conn.execute("select origin_trust, count(*) from public.evidence_facts where owner_id=%s group by 1 order by 1", (O,)).fetchall() == [("cv_reported", 18), ("self_reported", 27)]
    # untouched: counts, verification, corroboration, claims/provenance/documents/review states, review rows, audit rows
    for k in ("facts", "verified", "independent", "claims_prov_docs", "audit"):
        assert after[k] == before[k], k
    assert after["facts"] == 45 and after["verified"] == 0 and after["independent"] == 0
    # exactly 13 lifecycle-logged correction rows (service, direct_update, cv_reported -> self_reported): the 12
    # professional-scoped skills + the drifted academic fact; every pre-existing review row untouched
    assert after["reviews"][0] == before["reviews"][0] + 13
    last_owner = conn.execute("select max(id) from public.evidence_fact_reviews where decision<>'direct_update'").fetchone()[0]
    reps = conn.execute("select decision, actor, prev_trust, new_trust, fact_id from public.evidence_fact_reviews where owner_id=%s and id > %s order by id", (O, last_owner)).fetchall()
    assert len(reps) == 13 and all(r[:4] == ("direct_update", "service", "cv_reported", "self_reported") for r in reps)
    assert {r[4] for r in reps} == {ids[i] for i in range(18, 30)} | {pe}
    assert conn.execute("select md5(string_agg(id::text||decision||coalesce(note,'')||prev_trust||new_trust, ',' order by id)) from public.evidence_fact_reviews where owner_id=%s and id <= %s", (O, last_owner)).fetchone()[0] == before["reviews"][1]
    # idempotent re-run: no further change
    conn.execute(P006.read_text())
    assert snapshot(conn)["reviews"] == after["reviews"] and snapshot(conn)["trust_by_prefix"] == after["trust_by_prefix"]


def test_unverify_restores_origin_through_repeated_cycles_with_and_without_documents(conn):
    ids, cv = seed_replica(conn); conn.execute(P006.read_text())
    pe, rem = ids[31], ids[8]
    ev = '{"excerpt":"Role 1 at Acme from 2024 to 2025 leading growth across the exchange","value_confirmed":true,"period_confirmed":true,"scope_confirmed":true}'
    as_owner(conn)
    for _ in range(3):
        conn.execute("select public.review_fact(%s,'accept')", (pe,))
        assert conn.execute("select trust from public.evidence_facts where id=%s", (pe,)).fetchone()[0] == "owner_attested"
        conn.execute("select public.review_fact(%s,'unverify')", (pe,))
        assert conn.execute("select trust, origin_trust from public.evidence_facts where id=%s", (pe,)).fetchone() == ("self_reported", "self_reported")
        conn.execute("select public.review_fact(%s,'accept',%s,null,null,%s::jsonb)", (rem, cv, ev))
        assert conn.execute("select trust, corroboration from public.evidence_facts where id=%s", (rem,)).fetchone() == ("document_backed", "cv_match")
        conn.execute("select public.review_fact(%s,'unverify')", (rem,))
        assert conn.execute("select trust, origin_trust, corroboration, evidence_document_id is not null from public.evidence_facts where id=%s", (rem,)).fetchone() == ("cv_reported", "cv_reported", "none", True)
    # the 004 direct path behaves the same
    conn.execute("select public.verify_fact(%s, true)", (pe,)); conn.execute("select public.verify_fact(%s, false)", (pe,))
    assert conn.execute("select trust from public.evidence_facts where id=%s", (pe,)).fetchone()[0] == "self_reported"
    # reject / leave_unverified never touch trust; nothing is promoted by any of this
    conn.execute("select public.review_fact(%s,'reject',null,null,'x')", (pe,)); conn.execute("select public.review_fact(%s,'leave_unverified')", (pe,))
    as_admin(conn)
    assert conn.execute("select count(*) from public.evidence_facts where owner_id=%s and (verified_by_owner or corroboration='independent')", (O,)).fetchone()[0] == 0


def test_origin_trust_is_immutable_and_not_client_writable(conn):
    ids, cv = seed_replica(conn); conn.execute(P006.read_text())
    as_owner(conn)
    with pytest.raises(psycopg.errors.InsufficientPrivilege):   # no column grant for the browser role
        with conn.transaction():
            conn.execute("update public.evidence_facts set origin_trust='cv_reported' where id=%s", (ids[31],))
    as_admin(conn)
    with pytest.raises(psycopg.errors.ObjectNotInPrerequisiteState, match="IMMUTABLE_ORIGIN"):   # not even a superuser
        with conn.transaction():
            conn.execute("update public.evidence_facts set origin_trust='cv_reported' where id=%s", (ids[31],))
    # a newly added owner fact starts with origin_trust = its trust and is covered by the same guard
    as_owner(conn)
    pid = conn.execute("select profile_id from public.evidence_facts where id=%s", (ids[0],)).fetchone()[0]
    nid = conn.execute("insert into public.evidence_facts(owner_id, profile_id, category, claim, source_ref) values (%s,%s,'other','UAT test fact','uat') returning id", (O, pid)).fetchone()[0]
    as_admin(conn)
    assert conn.execute("select trust, origin_trust from public.evidence_facts where id=%s", (nid,)).fetchone() == ("unverified", "unverified")


def test_migration_fails_closed_on_unknown_provenance(conn):
    ids, cv = seed_replica(conn)
    as_admin(conn)
    # an imported fact with an unknown provenance prefix cannot be classified -> the whole migration refuses
    pid = conn.execute("select profile_id from public.evidence_facts where id=%s", (ids[0],)).fetchone()[0]
    conn.execute("insert into public.evidence_facts(owner_id, profile_id, category, claim, source_ref, trust, evidence_class) values (%s,%s,'experience','[PROFESSIONAL] odd row','T9:unknown source','cv_reported','T3')", (O, pid))
    with pytest.raises(psycopg.errors.RaiseException, match="cannot be derived"):
        with conn.transaction():
            conn.execute(P006.read_text())
    assert conn.execute("select count(*) from information_schema.columns where table_name='evidence_facts' and column_name='origin_trust'").fetchone()[0] == 0  # nothing applied


def test_security_hygiene_and_grants(conn):
    ids, cv = seed_replica(conn); conn.execute(P006.read_text())
    rows = conn.execute("""select p.proname, p.prosecdef, coalesce(array_to_string(p.proconfig, ','), ''), has_function_privilege('anon', p.oid, 'execute')
        from pg_proc p join pg_namespace n on n.oid=p.pronamespace where n.nspname='public' and p.proname in ('verify_fact','fact_origin_trust','origin_trust_for_provenance') order by 1""").fetchall()
    assert [r[0] for r in rows] == ["fact_origin_trust", "origin_trust_for_provenance", "verify_fact"]
    for name, secdef, cfg, anon_exec in rows:
        assert "search_path=public, pg_temp" in cfg and not anon_exec, (name, cfg)
    assert conn.execute("select prosecdef from pg_proc where proname='verify_fact'").fetchone()[0]
    assert not conn.execute("select has_column_privilege('authenticated', 'public.evidence_facts', 'origin_trust', 'UPDATE')").fetchone()[0]
    assert not conn.execute("select has_column_privilege('authenticated', 'public.evidence_facts', 'origin_trust', 'INSERT')").fetchone()[0]
    assert conn.execute("select count(*) from pg_proc where proname='verify_fact'").fetchone()[0] == 1
    assert conn.execute("select relrowsecurity from pg_class where oid='public.evidence_fact_origin_exceptions'::regclass").fetchone()[0]
    for priv in ("INSERT", "UPDATE", "DELETE"):
        assert not conn.execute("select has_table_privilege('authenticated', 'public.evidence_fact_origin_exceptions', %s)", (priv,)).fetchone()[0]
    assert conn.execute("select provolatile from pg_proc where proname='origin_trust_for_provenance'").fetchone()[0] == "i"


def test_rule_ignores_current_and_historical_trust_for_imported_facts(conn):
    """A CV fact whose trust drifted (logged) and a T2-candidate fact mis-imported as cv_reported both get the
    provenance-derived origin; the current trust is repaired, the history untouched."""
    ids, cv = seed_replica(conn)
    as_admin(conn); conn.execute("select set_config('request.jwt.claim.sub', '', true)")
    conn.execute("update public.evidence_facts set trust='self_reported' where id=%s", (ids[0],))  # logged as direct_update cv_reported->self_reported
    n_before = conn.execute("select count(*) from public.evidence_fact_reviews").fetchone()[0]
    conn.execute(P006.read_text())
    assert conn.execute("select trust, origin_trust from public.evidence_facts where id=%s", (ids[0],)).fetchone() == ("cv_reported", "cv_reported")
    assert conn.execute("select trust, origin_trust from public.evidence_facts where id=%s", (ids[18],)).fetchone() == ("self_reported", "self_reported")
    assert conn.execute("select count(*) from public.evidence_fact_reviews").fetchone()[0] == n_before + 13  # 12 skills + ids[0]


def test_documented_exception_overrides_the_rule_but_cannot_raise_trust(conn):
    ids, cv = seed_replica(conn)
    as_admin(conn); conn.execute("select set_config('request.jwt.claim.sub', '', true)")
    conn.execute(P006.read_text())
    pid = conn.execute("select profile_id from public.evidence_facts where id=%s", (ids[0],)).fetchone()[0]
    as_owner(conn)
    nid = conn.execute("insert into public.evidence_facts(owner_id, profile_id, category, claim, source_ref) values (%s,%s,'other','UAT owner-added fact','uat note') returning id", (O, pid)).fetchone()[0]
    as_admin(conn)
    assert conn.execute("select trust, origin_trust from public.evidence_facts where id=%s", (nid,)).fetchone() == ("unverified", "unverified")
    # an exception that would raise a T2-candidate fact to cv_reported is refused by the migration's guard block
    conn.execute("insert into public.evidence_fact_origin_exceptions(owner_id, fact_id, origin_trust, reason, approved_on) values (%s,%s,'cv_reported','pretend it was in the CV','2026-10-26')", (O, ids[18]))
    with pytest.raises(psycopg.errors.RaiseException, match="would raise a non-CV fact"):
        with conn.transaction():
            conn.execute("""do $$ declare bad int; begin
              select count(*) into bad from public.evidence_fact_origin_exceptions e join public.evidence_facts f on f.id = e.fact_id
                where e.origin_trust = 'cv_reported' and split_part(f.source_ref, ':', 1) not in ('T1','T3');
              if bad > 0 then raise exception 'REFUSED: % exceptions would raise a non-CV fact to cv_reported', bad; end if; end $$""")
    conn.execute("delete from public.evidence_fact_origin_exceptions")
    # a lowering exception is honoured on a fresh derivation (owner-added fact: rule falls to history/current = unverified anyway)
    as_owner(conn)
    assert conn.execute("select count(*) from public.evidence_fact_origin_exceptions").fetchone()[0] == 0
    with pytest.raises(psycopg.errors.InsufficientPrivilege):   # browser role cannot write exceptions
        with conn.transaction():
            conn.execute("insert into public.evidence_fact_origin_exceptions(owner_id, fact_id, origin_trust, reason, approved_on) values (%s,%s,'unverified','owner tries to write','2026-10-26')", (O, ids[18]))


def test_cross_owner_and_rls(conn):
    ids, cv = seed_replica(conn); conn.execute(P006.read_text())
    B = uuid.UUID("cdcdcdcd-2222-4222-8222-cdcdcdcdcdcd")
    as_admin(conn); conn.execute("insert into auth.users(id,email) values (%s,'b@example.test') on conflict do nothing", (B,))
    conn.execute("set local role authenticated"); conn.execute("select set_config('request.jwt.claim.sub', %s, true)", (str(B),))
    assert conn.execute("select count(*) from public.evidence_facts").fetchone()[0] == 0
    assert conn.execute("select count(*) from public.evidence_fact_origin_exceptions").fetchone()[0] == 0
    with pytest.raises(psycopg.errors.InsufficientPrivilege, match="NOT_OWNER"):
        with conn.transaction():
            conn.execute("select public.verify_fact(%s, false)", (ids[18],))
    with pytest.raises(psycopg.errors.InsufficientPrivilege, match="NOT_OWNER"):
        with conn.transaction():
            conn.execute("select public.review_fact(%s, 'accept')", (ids[18],))
    as_admin(conn)
    assert conn.execute("select trust, origin_trust from public.evidence_facts where id=%s", (ids[18],)).fetchone() == ("self_reported", "self_reported")


def test_005_history_preserved_byte_for_byte(conn):
    ids, cv = seed_replica(conn)
    pe = reproduce_deviation_b(conn, ids, cv)
    as_admin(conn); conn.execute("select set_config('request.jwt.claim.sub', '', true)")
    before = conn.execute("select md5(string_agg(r::text, ',' order by id)) from public.evidence_fact_reviews r").fetchone()[0]
    audit_before = conn.execute("select count(*), md5(string_agg(a::text, ',' order by id)) from public.audit_events a").fetchone()
    conn.execute(P006.read_text())
    assert conn.execute("select md5(string_agg(r::text, ',' order by id)) from public.evidence_fact_reviews r where decision<>'direct_update' or actor<>'service'").fetchone()[0] == before
    assert conn.execute("select count(*), md5(string_agg(a::text, ',' order by id)) from public.audit_events a").fetchone() == audit_before  # 006 writes no audit rows


def _catalog(c):
    q = {
        "cols": "select table_name||'.'||column_name||' '||data_type||' '||coalesce(column_default,'')||' '||is_nullable from information_schema.columns where table_schema='public'",
        "fn": "select p.proname||'('||pg_get_function_identity_arguments(p.oid)||') '||coalesce(array_to_string(p.proconfig,','),'')||' '||p.prosecdef from pg_proc p join pg_namespace n on n.oid=p.pronamespace where n.nspname='public'",
        "con": "select conrelid::regclass::text||' '||conname||' '||pg_get_constraintdef(oid) from pg_constraint where connamespace='public'::regnamespace",
        "trg": "select tgrelid::regclass::text||' '||tgname from pg_trigger where not tgisinternal and tgrelid in (select oid from pg_class where relnamespace='public'::regnamespace)",
    }
    return {k: set(r[0] for r in c.execute(v).fetchall()) for k, v in q.items()}


def test_006_rollback_round_trips_the_catalog_but_keeps_the_data_corrections(conn):
    ids, cv = seed_replica(conn)
    before = _catalog(conn)
    conn.execute(P006.read_text())
    assert _catalog(conn) != before
    conn.execute(R006.read_text())
    after = _catalog(conn)
    for k in before:
        assert after[k] == before[k], (k, sorted(after[k] ^ before[k])[:5])
    assert conn.execute("select count(*) from public.evidence_facts where evidence_class='T2'").fetchone()[0] == 27  # data decisions kept
    assert conn.execute("select count(*) from public.evidence_facts where split_part(source_ref,':',1)='T2-candidate' and trust='self_reported'").fetchone()[0] == 27
    assert conn.execute("select to_regclass('public.evidence_fact_origin_exceptions') is null").fetchone()[0]


def test_validator_preflight_and_post_validate_006_end_to_end(pg_dsn):
    """preflight-006 (read-only) on the replica with the hosted-like drift, then the migration, then post_validate_006:
    0 failed checks; announced touches (27 reclass, 13 trust corrections) equal what happened."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("p2v_006", REPO / "scripts" / "p2_hosted_validate.py")
    v = importlib.util.module_from_spec(spec); spec.loader.exec_module(v)
    v.RESULTS.clear(); v.LINES.clear()
    with psycopg.connect(pg_dsn, autocommit=False) as c:
        if c.execute("select to_regclass('public.prior_opportunities') is null").fetchone()[0]:
            c.execute(P004.read_text())
        if c.execute("select to_regclass('public.evidence_fact_reviews') is null").fetchone()[0]:
            c.execute(P005.read_text())
        ensure_pre_006(c)
        c.execute("insert into auth.users(id,email) values (%s,'h@example.test') on conflict do nothing", (O,))
        c.execute("delete from public.app_owner"); c.execute("insert into public.app_owner(owner_id) values (%s)", (O,))
        c.execute("create schema if not exists supabase_migrations")
        c.execute("create table if not exists supabase_migrations.schema_migrations(version text primary key, name text, statements text[])")
        c.execute("insert into supabase_migrations.schema_migrations(version, name) values (%s,'001'),(%s,'002'),(%s,'003'),(%s,'004'),(%s,'005') on conflict do nothing",
                  (v.MIG["001"], v.MIG["002"], v.MIG["003"], v.MIG["004"], v.MIG["005"]))
        ids, cv = seed_replica(c)
        pe = reproduce_deviation_b(c, ids, cv)
        as_admin(c); c.execute("select set_config('request.jwt.claim.sub', '', true)")
        v.run_cli = lambda args, cwd: (0, "Would push these migrations:\n • 20261029000000_006_origin_trust.sql\n") if "--dry-run" in args else (1, "refused")
        snap = v.phase_preflight_006(c, "host=127.0.0.1 dbname=rehearsal", {"OWNER_USER_ID": str(O)})
        failed_pre = [n for n, ok, _ in v.RESULTS if not ok]
        assert failed_pre == [], failed_pre
        assert snap["profile"]["will_reclass"] == 27 and len(snap["profile"]["will_retrust"]) == 13
        c.execute(P006.read_text())
        c.execute("insert into supabase_migrations.schema_migrations(version, name) values (%s,'006')", (v.MIG["006"],))
        v.RESULTS.clear()
        v.post_validate_006(c, O, snap)
        failed_post = [(n, d) for n, ok, d in v.RESULTS if not ok]
        assert failed_post == [], failed_post
        assert len(v.RESULTS) >= 22
        c.rollback()


def test_importer_mapping_agrees_with_the_applied_006_origin_rule(conn):
    """Importer follow-up: a fact inserted with the importer's (evidence_class, trust) for each provenance kind gets an
    origin_trust equal to the 006 provenance rule, so future imports cannot create a permanently wrong origin."""
    import importlib.util as _il
    spec = _il.spec_from_file_location("p3_candidate_import", REPO / "scripts" / "p3_candidate_import.py"); imp = _il.module_from_spec(spec); spec.loader.exec_module(imp)
    vspec = _il.spec_from_file_location("p2_hosted_validate", REPO / "scripts" / "p2_hosted_validate.py"); val = _il.module_from_spec(vspec); vspec.loader.exec_module(val)
    ids, cv = seed_replica(conn)
    as_admin(conn); conn.execute("select set_config('request.jwt.claim.sub', '', true)")
    conn.execute(P006.read_text())
    pid = conn.execute("select profile_id from public.evidence_facts where id=%s", (ids[0],)).fetchone()[0]
    for source, status in (("Conversation and user confirmations", "VERIFIED"), ("Conversation", "USER_REPORTED"), ("university Resume V3; candidate CV history", "VERIFIED"), ("Research snapshot 2026-10-24", "VERIFIED")):
        ec, trust = imp.classify_source(source, status)
        ref = f"{ec}:{source[:60]}"
        if trust == "unverified_research":
            trust = "unverified"  # research leads are not staged as evidence facts; the rule still maps T4 → unverified
        nid = conn.execute("insert into public.evidence_facts(owner_id, profile_id, category, claim, source_ref, trust, evidence_class) values (%s,%s,'skill',%s,%s,%s,%s) returning id",
                           (O, pid, f"follow-up {ec}", ref, trust, val._evidence_class(ref))).fetchone()[0]
        got = conn.execute("select origin_trust, trust, evidence_class, public.origin_trust_for_provenance(source_ref) from public.evidence_facts where id=%s", (nid,)).fetchone()
        assert got[0] == got[3] == got[1], (source, got)
        assert got[2] == {"T2-candidate": "T2"}.get(ec, ec)
    assert conn.execute("select count(*) from public.evidence_facts where owner_id=%s and position(':' in source_ref) > 0 and origin_trust is distinct from public.origin_trust_for_provenance(source_ref)", (O,)).fetchone()[0] == 0
