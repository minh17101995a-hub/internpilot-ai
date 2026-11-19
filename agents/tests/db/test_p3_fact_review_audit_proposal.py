"""Applies the PROPOSED migration db/proposals/005_fact_review_audit.proposed.sql on top of the migrated local schema
(never hosted) and checks the owner's requirements for the evidence-review audit trail:

- source_ref is provenance only: no review decision ever changes it; P3-A markers are migrated out of it
- every change to claim / verification / trust / document / review state writes an immutable review row with prev + new values
- accept / edit / reject / leave_unverified / unverify semantics, excluded exercises refused, verified facts guarded
- compatibility (document kind x claim) is only a ceiling; corroboration is what the owner's review of the CONTENTS
  established: excerpt required, value/period/scope confirmed, deterministic figure/year checks; a CV is cv_match at
  most; a transcript never corroborates a business achievement; irrelevant pairings refused; nothing auto-promotes
- cross-owner reads and writes denied; browser roles cannot write the log; rollback refuses reviewed batches
- 005 compensating script round-trips the catalogue and refuses when review rows exist
"""

from __future__ import annotations

import re

import hashlib
import uuid
from pathlib import Path

import psycopg
import pytest

REPO = Path(__file__).resolve().parents[3]
P004 = REPO / "db" / "proposals" / "004_p3_candidate_history.proposed.sql"
P005 = REPO / "db" / "proposals" / "005_fact_review_audit.proposed.sql"
R005 = REPO / "db" / "proposals" / "005_rollback.proposed.sql"
# the excluded coursework exercises are named only in migration 005 itself; tests read them from there
EXERCISES = re.search(r"\\m\(([a-z|]+)\)\\M", P005.read_text()).group(1).split("|")
EXERCISE = EXERCISES[0].capitalize()
O = uuid.UUID("abababab-1111-4111-8111-abababababab")
B = uuid.UUID("cdcdcdcd-2222-4222-8222-cdcdcdcdcdcd")


def h(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def as_owner(c):
    c.execute("set local role authenticated")
    c.execute("select set_config('request.jwt.claim.sub', %s, true)", (str(O),))


def as_user(c, u):
    c.execute("set local role authenticated")
    c.execute("select set_config('request.jwt.claim.sub', %s, true)", (str(u),))


def as_anon(c):
    c.execute("set local role anon")
    c.execute("select set_config('request.jwt.claim.sub', '', true)")


def as_admin(c):
    c.execute("reset role")


@pytest.fixture()
def conn(pg_dsn):
    with psycopg.connect(pg_dsn, autocommit=False) as c:
        if c.execute("select to_regclass('public.prior_opportunities') is null").fetchone()[0]:
            c.execute(P004.read_text())
        c.execute("insert into auth.users(id,email) values (%s,'h@example.test'),(%s,'b@example.test') on conflict do nothing", (O, B))
        c.execute("delete from public.app_owner")
        c.execute("insert into public.app_owner(owner_id) values (%s)", (O,))
        yield c
        c.rollback()


def seed(c, with_marker=False):
    """One profile, one batch, four facts (cv_reported T3), a master CV, a transcript, a portfolio, a tailored CV."""
    as_admin(c)
    pid = c.execute("insert into public.candidate_profiles(owner_id, profile_version) values (%s, 1) returning id", (O,)).fetchone()[0]
    b = c.execute("insert into public.import_batches(owner_id, kind, package_sha256, status, applied_at) values (%s,'candidate_package',%s,'applied',now()) returning id",
                  (O, h("pkg"))).fetchone()[0]
    facts = {}
    rows = [("achievement", "[PROFESSIONAL] Grew partner revenue 25% at Acme", "pkg:row1"),
            ("skill", "[ACADEMIC] Python (course exercise)", "pkg:row2"),
            ("project", f"[ACADEMIC] {EXERCISE} pricing model (course exercise)", "pkg:row3"),
            ("education", "MSc, university, 2026–2027", "pkg:row4" + (" || review:rejected@2026-10-26:wrong year" if with_marker else ""))]
    for cat, claim, ref in rows:
        facts[cat] = c.execute("insert into public.evidence_facts(owner_id, profile_id, category, claim, source_ref, trust, evidence_class, import_batch_id, source_row_sha256)"
                               " values (%s,%s,%s,%s,%s,'cv_reported','T3',%s,%s) returning id", (O, pid, cat, claim, ref, b, h(ref))).fetchone()[0]
    docs = {}
    for kind in ("original_cv", "transcript", "portfolio", "prior_tailored_cv"):  # third_party_letter is added after 005 (new kind)
        docs[kind] = c.execute("insert into public.candidate_documents(owner_id, bucket_id, storage_key, kind, content_type, status, uploaded_at)"
                               " values (%s,'candidate-originals',%s,%s,'application/pdf','uploaded',now()) returning id",
                               (O, f"{O}/{uuid.uuid4()}.pdf", kind)).fetchone()[0]
    return pid, b, facts, docs


CV_EX = "Grew partner revenue 25% at Acme by launching a referral programme across three markets (2025)."
LETTER_OK = "We confirm that during 2025 the candidate grew partner revenue by 25% at Acme, leading the referral programme."


def ev(excerpt, value=True, period=True, scope=True, location="p.1"):
    import json
    return json.dumps({"excerpt": excerpt, "location": location, "value_confirmed": value, "period_confirmed": period, "scope_confirmed": scope})


def ensure_pre_005(c):
    """The harness applies supabase/migrations/..._005 since it was staged. Tests that rehearse the migration itself
    need the 004 state: run the compensating script inside the test transaction (refuses if any review row existed)."""
    as_admin(c)
    if c.execute("select to_regclass('public.evidence_fact_reviews') is not null").fetchone()[0]:
        c.execute(R005.read_text())
        assert c.execute("select to_regclass('public.evidence_fact_reviews') is null").fetchone()[0]


def apply_005(c, docs=None):
    as_admin(c)
    c.execute(P005.read_text())
    if docs is not None:  # the new kind exists only after 005
        docs["third_party_letter"] = c.execute("insert into public.candidate_documents(owner_id, bucket_id, storage_key, kind, content_type, status, uploaded_at)"
                                               " values (%s,'candidate-originals',%s,'third_party_letter','application/pdf','uploaded',now()) returning id",
                                               (O, f"{O}/{uuid.uuid4()}.pdf")).fetchone()[0]


def fact(c, fid):
    as_admin(c)
    return c.execute("select claim, source_ref, verified_by_owner, trust, review_state, corroboration, evidence_document_id from public.evidence_facts where id=%s", (fid,)).fetchone()


def reviews(c, fid):
    as_admin(c)
    return c.execute("select decision, actor, prev_claim, new_claim, prev_source_ref, new_source_ref, prev_verified, new_verified, prev_trust, new_trust,"
                     " prev_review_state, new_review_state, prev_corroboration, new_corroboration, note, decided_on from public.evidence_fact_reviews"
                     " where fact_id=%s order by id", (fid,)).fetchall()


# ---------------------------------------------------------------------------------------------------------------
def test_migration_is_additive_and_existing_rows_default_to_pending(conn):
    ensure_pre_005(conn)
    pid, b, facts, docs = seed(conn)
    before = conn.execute("select count(*), count(*) filter (where verified_by_owner) from public.evidence_facts").fetchone()
    apply_005(conn)
    assert conn.execute("select count(*), count(*) filter (where verified_by_owner) from public.evidence_facts").fetchone() == before
    assert conn.execute("select distinct review_state, corroboration, last_reviewed_at from public.evidence_facts").fetchall() == [("pending", "none", None)]
    assert conn.execute("select count(*) from public.evidence_fact_reviews").fetchone()[0] == 0
    # idempotent re-run (create if not exists / or replace everywhere); 004 / P2 rows untouched
    snap = lambda: conn.execute("select (select count(*) from public.prior_opportunities), (select count(*) from public.prior_opportunity_events), (select count(*) from public.import_batches), (select count(*) from public.jobs), (select md5(string_agg(id::text||claim||source_ref, ',' order by id)) from public.evidence_facts)").fetchone()
    s1 = snap(); conn.execute(P005.read_text()); assert snap() == s1


def test_markers_are_migrated_out_of_source_ref(conn):
    ensure_pre_005(conn)
    pid, b, facts, docs = seed(conn, with_marker=True)
    assert " || review:" in conn.execute("select source_ref from public.evidence_facts where id=%s", (facts["education"],)).fetchone()[0]
    apply_005(conn)
    claim, ref, verified, trust, state, corr, doc = fact(conn, facts["education"])
    assert ref == "pkg:row4" and state == "rejected" and not verified and trust == "cv_reported"
    r = reviews(conn, facts["education"])
    assert len(r) == 1
    assert r[0][0] == "marker_migrated" and r[0][1] == "service"
    assert r[0][4] == "pkg:row4 || review:rejected@2026-10-26:wrong year" and r[0][5] == "pkg:row4"
    assert r[0][10] == "pending" and r[0][11] == "rejected" and r[0][14] == "wrong year" and str(r[0][15]) == "2026-10-26"
    assert conn.execute("select count(*) from public.evidence_facts where source_ref like '%|| review:%'").fetchone()[0] == 0


def test_accept_with_master_cv_is_document_backed_cv_match_not_independent(conn):
    pid, b, facts, docs = seed(conn); apply_005(conn)
    fid = facts["achievement"]
    as_owner(conn)
    with pytest.raises(psycopg.errors.InvalidParameterValue, match="excerpt .* required"):  # a CV link without a reviewed excerpt is not a CV match
        with conn.transaction():
            conn.execute("select public.review_fact(%s, 'accept', %s, null, 'no excerpt')", (fid, docs["original_cv"]))
    rid = conn.execute("select public.review_fact(%s, 'accept', %s, null, 'matches CV line 12', %s::jsonb)", (fid, docs["original_cv"], ev(CV_EX))).fetchone()[0]
    claim, ref, verified, trust, state, corr, doc = fact(conn, fid)
    assert (verified, trust, state, corr, doc) == (True, "document_backed", "accepted", "cv_match", docs["original_cv"])
    assert ref == "pkg:row1"  # provenance untouched
    r = reviews(conn, fid)
    assert [x[0] for x in r] == ["accept"] * len(r) and len(r) >= 2
    assert r[0][6] is False and r[-1][7] is True and r[0][8] == "cv_reported" and r[-1][9] == "document_backed"
    assert r[-1][13] == "cv_match" and all(x[4] == x[5] == "pkg:row1" for x in r) and r[-1][14] == "matches CV line 12"
    exr = conn.execute("select evidence_excerpt, evidence_location, value_confirmed, content_checks->>'value' from public.evidence_fact_reviews where id=%s", (rid,)).fetchone()
    assert exr == (CV_EX, "p.1", True, "true")
    assert rid == max(conn.execute("select id from public.evidence_fact_reviews where fact_id=%s", (fid,)).fetchall())[0]
    # a CV match is not independent corroboration: the quantified achievement keeps the stronger-evidence recommendation
    assert corr != "independent"
    events = conn.execute("select event_type, metadata->>'decision' from public.audit_events where entity_id=%s order by id", (fid,)).fetchall()
    assert ("fact_reviewed", "accept") in events and ("fact_verified", None) in events


def test_accept_without_document_is_owner_attested_and_transcript_is_independent(conn):
    pid, b, facts, docs = seed(conn); apply_005(conn)
    as_owner(conn)
    conn.execute("select public.review_fact(%s, 'accept')", (facts["skill"],))
    assert fact(conn, facts["skill"])[2:6] == (True, "owner_attested", "accepted", "none")
    as_owner(conn)
    conn.execute("select public.review_fact(%s, 'accept', %s, null, null, %s::jsonb)", (facts["education"], docs["transcript"], ev("Master of Science (example programme) (MSc), Example University, enrolled 2026, expected 2027")))
    assert fact(conn, facts["education"])[2:6] == (True, "document_backed", "accepted", "independent")


def test_accept_refuses_excluded_exercises_tailored_cvs_and_double_accept(conn):
    pid, b, facts, docs = seed(conn); apply_005(conn)
    as_owner(conn)
    with pytest.raises(psycopg.errors.InvalidParameterValue, match="excluded exercise"):
        with conn.transaction():
            conn.execute("select public.review_fact(%s, 'accept', %s)", (facts["project"], docs["original_cv"]))
    with pytest.raises(psycopg.errors.InvalidParameterValue, match="original_cv/transcript/portfolio/eligibility_document"):
        with conn.transaction():
            conn.execute("select public.review_fact(%s, 'accept', %s)", (facts["skill"], docs["prior_tailored_cv"]))
    conn.execute("select public.review_fact(%s, 'accept')", (facts["skill"],))
    with pytest.raises(psycopg.errors.ObjectNotInPrerequisiteState, match="already verified"):
        with conn.transaction():
            conn.execute("select public.review_fact(%s, 'accept')", (facts["skill"],))
    with pytest.raises(psycopg.errors.InvalidParameterValue, match="unknown decision"):
        with conn.transaction():
            conn.execute("select public.review_fact(%s, 'auto_verify')", (facts["achievement"],))
    assert fact(conn, facts["project"])[2:5] == (False, "cv_reported", "pending")


def test_edit_reject_leave_unverified_never_verify_and_keep_source_ref(conn):
    pid, b, facts, docs = seed(conn); apply_005(conn)
    as_owner(conn)
    conn.execute("select public.review_fact(%s, 'edit', null, '[PROFESSIONAL] Grew partner revenue 20%% at Acme (corrected)', 'CV says 20%%')", (facts["achievement"],))
    conn.execute("select public.review_fact(%s, 'reject', null, null, 'not supported')", (facts["skill"],))
    conn.execute("select public.review_fact(%s, 'leave_unverified')", (facts["education"],))
    a = fact(conn, facts["achievement"]); assert a[0].endswith("(corrected)") and a[1] == "pkg:row1" and a[2] is False and a[4] == "edited"
    assert fact(conn, facts["skill"])[1:5] == ("pkg:row2", False, "cv_reported", "rejected")
    assert fact(conn, facts["education"])[1:5] == ("pkg:row4", False, "cv_reported", "left_unverified")
    r = reviews(conn, facts["achievement"])
    assert len(r) == 1 and r[0][2].endswith("at Acme") and r[0][3].endswith("(corrected)") and r[0][14] == "CV says 20%"
    assert reviews(conn, facts["skill"])[0][:2] == ("reject", "owner")
    with pytest.raises(psycopg.errors.InvalidParameterValue, match="claim required"):
        with conn.transaction():
            conn.execute("select public.review_fact(%s, 'edit', null, '   ')", (facts["achievement"],))
    assert conn.execute("select count(*) from public.confirmed_prior_applications").fetchone()[0] == 0  # unrelated surface untouched


def test_unverify_falls_back_to_origin_trust_and_guards_edit_on_verified(conn):
    pid, b, facts, docs = seed(conn); apply_005(conn)
    fid = facts["achievement"]
    as_owner(conn)
    conn.execute("select public.review_fact(%s, 'accept', %s, null, null, %s::jsonb)", (fid, docs["original_cv"], ev(CV_EX)))
    with pytest.raises(psycopg.errors.ObjectNotInPrerequisiteState, match="unverify the fact before"):
        with conn.transaction():
            conn.execute("select public.review_fact(%s, 'reject')", (fid,))
    conn.execute("select public.review_fact(%s, 'unverify', null, null, 'second look')", (fid,))
    claim, ref, verified, trust, state, corr, doc = fact(conn, fid)
    assert (verified, trust, state, corr) == (False, "cv_reported", "pending", "none")
    assert doc == docs["original_cv"]  # the link stays (provenance of the earlier accept); trust no longer claims it
    r = reviews(conn, fid)
    assert r[-1][0] == "unverify" and r[-1][9] == "cv_reported" and r[-1][12] == "cv_match" and r[-1][13] == "none"
    with pytest.raises(psycopg.errors.ObjectNotInPrerequisiteState, match="not verified"):
        with conn.transaction():
            conn.execute("select public.review_fact(%s, 'unverify')", (fid,))


def test_direct_paths_are_captured_too(conn):
    """verify_fact()/link_fact_document() (P1/004) and the owner's policy-permitted claim edit all leave review rows."""
    pid, b, facts, docs = seed(conn); apply_005(conn)
    fid = facts["skill"]
    as_owner(conn)
    conn.execute("update public.evidence_facts set claim = claim || ' (typo fixed)' where id=%s", (fid,))
    conn.execute("select public.link_fact_document(%s, %s)", (fid, docs["portfolio"]))
    conn.execute("select public.verify_fact(%s, true)", (fid,))
    claim, ref, verified, trust, state, corr, doc = fact(conn, fid)
    assert (verified, trust, state) == (True, "document_backed", "accepted")  # normaliser keeps review_state coherent
    assert corr == "none"  # corroboration is only set by review_fact(); the direct path records nothing it cannot prove
    # lifecycle guard: not even a superuser session can mark a claim corroborated by a direct UPDATE
    as_admin(conn)
    with pytest.raises(psycopg.errors.ObjectNotInPrerequisiteState, match="REVIEW_REQUIRED"):
        with conn.transaction():
            conn.execute("update public.evidence_facts set corroboration='independent' where id=%s", (fid,))
    assert fact(conn, fid)[5] == "none"
    r = reviews(conn, fid)
    assert [x[0] for x in r] == ["direct_update"] * 3
    assert r[0][2].endswith("exercise)") and r[0][3].endswith("(typo fixed)")
    assert r[2][6] is False and r[2][7] is True
    # the browser role cannot touch the derived columns or verification directly (column grants: category/claim/source_ref only)
    as_owner(conn)
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        with conn.transaction():
            conn.execute("update public.evidence_facts set review_state='accepted' where id=%s", (facts["achievement"],))


def test_review_rows_are_immutable_and_browser_roles_cannot_write_them(conn):
    pid, b, facts, docs = seed(conn); apply_005(conn)
    as_owner(conn)
    conn.execute("select public.review_fact(%s, 'reject')", (facts["skill"],))
    rid = conn.execute("select id from public.evidence_fact_reviews where fact_id=%s", (facts["skill"],)).fetchone()[0]
    for role_fn in (as_owner, as_admin):
        role_fn(conn)
        for sql in ("update public.evidence_fact_reviews set note='x' where id=%s", "delete from public.evidence_fact_reviews where id=%s"):
            with pytest.raises((psycopg.errors.InsufficientPrivilege, psycopg.errors.ObjectNotInPrerequisiteState)):
                with conn.transaction():
                    conn.execute(sql, (rid,))
    as_owner(conn)
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        with conn.transaction():
            conn.execute("insert into public.evidence_fact_reviews(owner_id, fact_id, decision, prev_claim, new_claim, prev_source_ref, new_source_ref, prev_verified, new_verified,"
                         " prev_trust, new_trust, prev_review_state, new_review_state, prev_corroboration, new_corroboration)"
                         " values (%s,%s,'accept','a','b','r','r',false,true,'cv_reported','document_backed','pending','accepted','none','independent')", (O, facts["skill"]))
    # deleting the fact (cascade) is refused as well: review evidence cannot disappear with its row
    as_admin(conn)
    with pytest.raises(psycopg.errors.ObjectNotInPrerequisiteState, match="IMMUTABLE_ROW"):
        with conn.transaction():
            conn.execute("delete from public.evidence_facts where id=%s", (facts["skill"],))


def test_cross_owner_reads_and_writes_are_denied(conn):
    pid, b, facts, docs = seed(conn); apply_005(conn)
    as_owner(conn)
    conn.execute("select public.review_fact(%s, 'reject')", (facts["skill"],))
    as_user(conn, B)
    assert conn.execute("select count(*) from public.evidence_fact_reviews").fetchone()[0] == 0
    assert conn.execute("select count(*) from public.evidence_facts").fetchone()[0] == 0
    with pytest.raises(psycopg.errors.InsufficientPrivilege, match="NOT_OWNER"):
        with conn.transaction():
            conn.execute("select public.review_fact(%s, 'accept')", (facts["achievement"],))
    as_anon(conn)
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        with conn.transaction():
            conn.execute("select count(*) from public.evidence_fact_reviews")
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        with conn.transaction():
            conn.execute("select public.review_fact(%s, 'accept')", (facts["achievement"],))
    # a document of another user can never become evidence for the owner's fact
    as_admin(conn)
    bdoc = conn.execute("insert into public.candidate_documents(owner_id, bucket_id, storage_key, kind, content_type, status, uploaded_at)"
                        " values (%s,'candidate-originals',%s,'original_cv','application/pdf','uploaded',now()) returning id", (B, f"{B}/{uuid.uuid4()}.pdf")).fetchone()[0]
    as_owner(conn)
    with pytest.raises(psycopg.errors.InvalidParameterValue, match="of the owner"):
        with conn.transaction():
            conn.execute("select public.review_fact(%s, 'accept', %s)", (facts["achievement"], bdoc))
    assert fact(conn, facts["achievement"])[2] is False


def test_document_compatibility_is_only_a_ceiling(conn):
    """Kind x category decides what a document COULD prove; it never sets corroboration by itself."""
    pid, b, facts, docs = seed(conn); apply_005(conn, docs)
    rule = lambda cat, claim, kind: conn.execute("select public.document_compatibility(%s,%s,%s)", (cat, claim, kind)).fetchone()[0]
    assert rule("achievement", "Grew revenue 25%", "original_cv") == "cv_match"
    assert rule("education", "MSc, university", "original_cv") == "cv_match"
    assert rule("achievement", "Grew revenue 25%", "transcript") is None
    assert rule("education", "MSc, university", "transcript") == "independent"
    assert rule("certification", "AWS CCP", "transcript") == "independent"
    assert rule("skill", "[ACADEMIC] Python (course exercise)", "transcript") == "independent"
    assert rule("skill", "[PROFESSIONAL] Python", "transcript") is None
    assert rule("achievement", "Grew revenue 25%", "third_party_letter") == "independent"
    assert rule("experience", "Analyst at Acme", "third_party_letter") == "independent"
    assert rule("achievement", "Grew revenue 25%", "portfolio") == "supporting_document"
    assert rule("achievement", "Grew revenue 25%", "eligibility_document") is None
    assert rule("education", "MSc, university", "eligibility_document") == "independent"
    assert rule("achievement", "x", "prior_tailored_cv") is None and rule("achievement", "x", "application_receipt") is None
    as_owner(conn)
    for kind, cat in (("transcript", "achievement"), ("portfolio", "education"), ("third_party_letter", "education")):
        with pytest.raises(psycopg.errors.InvalidParameterValue, match=f"{kind} cannot corroborate a {cat} claim"):
            with conn.transaction():
                conn.execute("select public.review_fact(%s, 'accept', %s, null, null, %s::jsonb)", (facts[cat], docs[kind], ev(LETTER_OK)))
    assert fact(conn, facts["achievement"])[2:6] == (False, "cv_reported", "pending", "none") and reviews(conn, facts["achievement"]) == []


def test_excerpt_states_claim_checks_value_and_period(conn):
    apply_005(conn)
    chk = lambda claim, ex: conn.execute("select public.excerpt_states_claim(%s,%s)", (claim, ex)).fetchone()[0]
    r = chk("Grew partner revenue 25% in 2025", "grew partner revenue by 25% during 2025")
    assert (r["value"], r["period"], r["figures"], r["years"]) == (True, True, ["25%"], ["2025"])
    assert chk("Grew partner revenue 25% in 2025", "grew partner revenue by 15% during 2025")["value"] is False   # wrong metric value
    assert chk("Grew partner revenue 25% in 2025", "grew partner revenue by 25% during FY2024")["period"] is False  # wrong period
    assert chk("Grew partner revenue 25% in 2025", "grew partner revenue by 25%")["period"] is True              # excerpt names no period: owner confirms
    assert chk("Handled SGD 1,200,000 in volume", "trading volume of SGD1200000 per month")["value"] is True       # thousands separators ignored
    assert chk("Led a team of analysts", "led the analyst team")["value"] is True                                   # no figures in the claim
    assert chk("Processed 4 reports in 2025 and 2026", "4 reports in 2026")["period"] is True                       # any of the claim's years


def test_negative_evidence_integrity_cases(conn):
    """Owner condition 2: none of these may clear the stronger-evidence warning (corroboration must not be 'independent')."""
    pid, b, facts, docs = seed(conn); apply_005(conn, docs)
    fid = facts["achievement"]  # quantified: "[PROFESSIONAL] Grew partner revenue 25% at Acme"
    as_owner(conn)

    def accept(kind, evidence):
        return conn.execute("select public.review_fact(%s, 'accept', %s, null, null, %s::jsonb)", (fid, docs[kind], evidence)).fetchone()[0]

    def undo():
        as_owner(conn); conn.execute("select public.review_fact(%s, 'unverify')", (fid,)); as_owner(conn)

    # (a) irrelevant third-party letter: employment dates only, owner ticks every box -> deterministic value check refuses
    with pytest.raises(psycopg.errors.InvalidParameterValue, match="does not contain the claim's figure"):
        with conn.transaction():
            accept("third_party_letter", ev("We confirm the candidate was employed as Partnerships Analyst from Jan 2024 to Dec 2025."))
    # (b) employment confirmation used for a business achievement, owner honestly does NOT confirm value -> partial, warning retained
    accept("third_party_letter", ev("We confirm the candidate was employed as Partnerships Analyst from Jan 2024 to Dec 2025.", value=False))
    assert fact(conn, fid)[3:6] == ("document_backed", "accepted", "partial")
    assert reviews(conn, fid)[-1][13] == "partial"
    undo()
    # (c) wrong metric value
    with pytest.raises(psycopg.errors.InvalidParameterValue, match="does not contain the claim's figure"):
        with conn.transaction():
            accept("third_party_letter", ev("During 2025 the candidate grew partner revenue by 15% at Acme."))
    # (d) wrong reporting period
    as_admin(conn)
    conn.execute("update public.evidence_facts set claim = '[PROFESSIONAL] Grew partner revenue 25%% at Acme in 2025' where id=%s", (fid,))
    as_owner(conn)
    with pytest.raises(psycopg.errors.InvalidParameterValue, match="different period"):
        with conn.transaction():
            accept("third_party_letter", ev("In FY2024 the candidate grew partner revenue by 25% at Acme."))
    # (e) unrelated transcript for a professional achievement -> refused by compatibility
    with pytest.raises(psycopg.errors.InvalidParameterValue, match="transcript cannot corroborate a achievement claim"):
        with conn.transaction():
            accept("transcript", ev(LETTER_OK))
    # (f) master CV with the exact sentence and all boxes ticked -> still only cv_match
    accept("original_cv", ev(CV_EX))
    assert fact(conn, fid)[3:6] == ("document_backed", "accepted", "cv_match")
    undo()
    # (g) letter with the right figure but a different scope, owner says scope not confirmed -> partial
    accept("third_party_letter", ev("During 2025 total company revenue grew 25%.", scope=False))
    assert fact(conn, fid)[5] == "partial"
    undo()
    # (h) excerpt too short
    with pytest.raises(psycopg.errors.InvalidParameterValue, match="excerpt"):
        with conn.transaction():
            accept("third_party_letter", ev("25%"))
    # nothing above left the fact independently corroborated
    assert fact(conn, fid)[2:6] == (False, "cv_reported", "pending", "none")
    assert conn.execute("select count(*) from public.evidence_fact_reviews where fact_id=%s and new_corroboration='independent'", (fid,)).fetchone()[0] == 0


def test_unauthorized_attempts_to_mark_corroborated_are_refused(conn):
    pid, b, facts, docs = seed(conn); apply_005(conn, docs)
    fid = facts["achievement"]
    as_owner(conn)  # browser role: no column grant
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        with conn.transaction():
            conn.execute("update public.evidence_facts set corroboration='independent' where id=%s", (fid,))
    as_user(conn, B)  # stranger via the function
    with pytest.raises(psycopg.errors.InsufficientPrivilege, match="NOT_OWNER"):
        with conn.transaction():
            conn.execute("select public.review_fact(%s, 'accept', %s, null, null, %s::jsonb)", (fid, docs["third_party_letter"], ev(LETTER_OK)))
    as_anon(conn)
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        with conn.transaction():
            conn.execute("select public.review_fact(%s, 'accept', %s, null, null, %s::jsonb)", (fid, docs["third_party_letter"], ev(LETTER_OK)))
    as_admin(conn)  # superuser direct update: lifecycle guard
    with pytest.raises(psycopg.errors.ObjectNotInPrerequisiteState, match="REVIEW_REQUIRED"):
        with conn.transaction():
            conn.execute("update public.evidence_facts set trust='document_backed', verified_by_owner=true, verified_at=now(), evidence_document_id=%s, corroboration='independent' where id=%s", (docs["third_party_letter"], fid))
    # a forged transaction-local setting outside review_fact() does not help the browser role (no column grant)
    as_owner(conn)
    conn.execute("select set_config('internpilot.fact_review_decision', 'accept', true)")
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        with conn.transaction():
            conn.execute("update public.evidence_facts set corroboration='independent' where id=%s", (fid,))
    conn.execute("select set_config('internpilot.fact_review_decision', '', true)")
    assert fact(conn, fid)[2:6] == (False, "cv_reported", "pending", "none")


def test_correct_claim_specific_evidence_with_explicit_owner_review_is_independent(conn):
    pid, b, facts, docs = seed(conn); apply_005(conn, docs)
    fid = facts["achievement"]
    as_owner(conn)
    rid = conn.execute("select public.review_fact(%s, 'accept', %s, null, 'letter from Acme CRO', %s::jsonb)", (fid, docs["third_party_letter"], ev(LETTER_OK, location="p.1 para 2"))).fetchone()[0]
    claim, ref, verified, trust, state, corr, doc = fact(conn, fid)
    assert (verified, trust, state, corr, doc, ref) == (True, "document_backed", "accepted", "independent", docs["third_party_letter"], "pkg:row1")
    row = conn.execute("select decision, new_corroboration, evidence_excerpt, evidence_location, value_confirmed, period_confirmed, scope_confirmed, content_checks from public.evidence_fact_reviews where id=%s", (rid,)).fetchone()
    assert row[:7] == ("accept", "independent", LETTER_OK, "p.1 para 2", True, True, True) and row[7]["value"] is True
    ev_audit = conn.execute("select metadata from public.audit_events where entity_id=%s and event_type='fact_reviewed'", (fid,)).fetchone()[0]
    assert ev_audit["corroboration"] == "independent" and len(ev_audit["excerpt_sha256"]) == 64
    # education with a transcript excerpt
    conn.execute("select public.review_fact(%s, 'accept', %s, null, null, %s::jsonb)", (facts["education"], docs["transcript"], ev("Example University - Master of Business Administration in Artificial Intelligence (MSc), AY2026-2027")))
    assert fact(conn, facts["education"])[5] == "independent"


def test_third_party_letter_kind_is_private_pdf_docx_only(conn):
    pid, b, facts, docs = seed(conn); apply_005(conn)
    as_owner(conn)
    conn.execute("select * from public.register_candidate_document('third_party_letter', 'application/pdf', 1000, 'Employer letter')")
    as_admin(conn)
    assert conn.execute("select bucket_id from public.candidate_documents where kind='third_party_letter'").fetchone()[0] == "candidate-originals"
    as_owner(conn)
    with pytest.raises(psycopg.errors.InvalidParameterValue, match="images are accepted only as application receipts"):
        with conn.transaction():
            conn.execute("select * from public.register_candidate_document('third_party_letter', 'image/png', 1000, 'photo of letter')")
    # a letter is never a submission receipt
    as_admin(conn)
    with pytest.raises(psycopg.errors.CheckViolation):
        with conn.transaction():
            conn.execute("insert into public.candidate_documents(owner_id, bucket_id, storage_key, kind, content_type, status) values (%s,'application-receipts',%s,'third_party_letter','application/pdf','uploaded')",
                         (O, f"{O}/{uuid.uuid4()}.pdf"))


def test_backfill_uses_the_claim_specific_rule(conn):
    """Rows already accepted through P3-A before 005 (document linked by verify_fact/link_fact_document)."""
    ensure_pre_005(conn)
    pid, b, facts, docs = seed(conn)
    as_owner(conn)
    conn.execute("select public.link_fact_document(%s, %s)", (facts["education"], docs["transcript"]))
    conn.execute("select public.verify_fact(%s, true)", (facts["education"],))
    conn.execute("select public.link_fact_document(%s, %s)", (facts["achievement"], docs["transcript"]))  # irrelevant pairing, pre-005
    conn.execute("select public.verify_fact(%s, true)", (facts["achievement"],))
    conn.execute("select public.link_fact_document(%s, %s)", (facts["skill"], docs["original_cv"]))
    conn.execute("select public.verify_fact(%s, true)", (facts["skill"],))
    apply_005(conn)
    assert fact(conn, facts["education"])[3:6] == ("document_backed", "accepted", "partial")  # compatible kind, contents never reviewed -> not independent
    assert fact(conn, facts["achievement"])[3:6] == ("document_backed", "accepted", "none")  # incompatible pairing, flagged for owner re-review
    assert fact(conn, facts["skill"])[3:6] == ("document_backed", "accepted", "cv_match")
    assert conn.execute("select count(*) from public.evidence_fact_reviews").fetchone()[0] == 0  # backfill is not a review action
    assert conn.execute("select count(*) from public.evidence_facts where corroboration='independent'").fetchone()[0] == 0


def test_security_definer_hygiene_and_grants(conn):
    pid, b, facts, docs = seed(conn); apply_005(conn)
    rows = conn.execute("""
        select p.proname, p.prosecdef, coalesce(array_to_string(p.proconfig, ','), ''),
               has_function_privilege('anon', p.oid, 'execute'), has_function_privilege('authenticated', p.oid, 'execute')
        from pg_proc p join pg_namespace n on n.oid = p.pronamespace
        where n.nspname='public' and p.proname in ('review_fact','evidence_facts_review_log','rollback_candidate_import','link_fact_document') order by 1""").fetchall()
    assert [r[0] for r in rows] == ["evidence_facts_review_log", "link_fact_document", "review_fact", "rollback_candidate_import"]
    assert conn.execute("select count(*) from pg_proc where proname='review_fact'").fetchone()[0] == 1  # the rev 2 five-argument overload is gone
    for name, secdef, cfg, anon_exec, auth_exec in rows:
        assert secdef and "search_path=public, pg_temp" in cfg and not anon_exec, (name, cfg)
    assert not conn.execute("select has_function_privilege('authenticated', 'public.evidence_facts_review_log()', 'execute')").fetchone()[0]
    for fn in ("public.document_compatibility(text,text,text)", "public.excerpt_states_claim(text,text)"):
        assert not conn.execute("select has_function_privilege('anon', %s, 'execute')", (fn,)).fetchone()[0], fn
    assert conn.execute("select provolatile from pg_proc where proname in ('document_compatibility','excerpt_states_claim') group by provolatile").fetchall() == [("i",)]  # immutable, pure
    assert conn.execute("select has_function_privilege('authenticated', 'public.review_fact(uuid,text,uuid,text,text,jsonb)', 'execute')").fetchone()[0]
    for role in ("anon", "authenticated"):
        for priv in ("INSERT", "UPDATE", "DELETE", "TRUNCATE"):
            assert not conn.execute("select has_table_privilege(%s, 'public.evidence_fact_reviews', %s)", (role, priv)).fetchone()[0], (role, priv)
    assert not conn.execute("select has_table_privilege('anon', 'public.evidence_fact_reviews', 'SELECT')").fetchone()[0]
    assert conn.execute("select has_table_privilege('authenticated', 'public.evidence_fact_reviews', 'SELECT')").fetchone()[0]
    for col in ("review_state", "corroboration", "last_reviewed_at"):
        assert not conn.execute("select has_column_privilege('authenticated', 'public.evidence_facts', %s, 'UPDATE')", (col,)).fetchone()[0], col
    assert conn.execute("select relrowsecurity from pg_class where oid='public.evidence_fact_reviews'::regclass").fetchone()[0]


def test_rollback_candidate_import_refuses_reviewed_batches(conn):
    pid, b, facts, docs = seed(conn); apply_005(conn)
    as_owner(conn)
    conn.execute("select public.review_fact(%s, 'reject', null, null, 'nope')", (facts["skill"],))  # no verification, no document
    with pytest.raises(psycopg.errors.ObjectNotInPrerequisiteState, match="reviewed facts"):
        with conn.transaction():
            conn.execute("select public.rollback_candidate_import(%s)", (b,))
    as_admin(conn)
    assert conn.execute("select status from public.import_batches where id=%s", (b,)).fetchone()[0] == "applied"
    assert conn.execute("select count(*) from public.evidence_facts where import_batch_id=%s", (b,)).fetchone()[0] == 4


def _catalog(c):
    q = {
        "cols": "select table_name||'.'||column_name||' '||data_type||' '||coalesce(column_default,'')||' '||is_nullable from information_schema.columns where table_schema='public'",
        "fn": "select p.proname||'('||pg_get_function_identity_arguments(p.oid)||') '||coalesce(array_to_string(p.proconfig,','),'')||' '||p.prosecdef from pg_proc p join pg_namespace n on n.oid=p.pronamespace where n.nspname='public'",
        "con": "select conrelid::regclass::text||' '||conname||' '||pg_get_constraintdef(oid) from pg_constraint where connamespace='public'::regnamespace",
        "trg": "select tgrelid::regclass::text||' '||tgname from pg_trigger where not tgisinternal and tgrelid in (select oid from pg_class where relnamespace='public'::regnamespace)",
        "pol": "select tablename||' '||policyname||' '||coalesce(qual,'')||' '||coalesce(with_check,'') from pg_policies where schemaname='public'",
        "grant": "select table_name::text||' '||grantee::text||' '||privilege_type::text from information_schema.role_table_grants where table_schema='public' and grantee in ('anon','authenticated','service_role')",
    }
    return {k: set(r[0] for r in c.execute(v).fetchall()) for k, v in q.items()}


def test_005_rollback_round_trips_the_catalog_and_refuses_when_rows_exist(pg_dsn):
    with psycopg.connect(pg_dsn, autocommit=False) as c:
        if c.execute("select to_regclass('public.prior_opportunities') is null").fetchone()[0]:
            c.execute(P004.read_text())
        ensure_pre_005(c)
        before = _catalog(c)
        c.execute(P005.read_text())
        assert _catalog(c) != before
        c.execute(R005.read_text())
        after = _catalog(c)
        for k in before:
            assert after[k] == before[k], (k, sorted(after[k] ^ before[k])[:5])
        c.rollback()
    with psycopg.connect(pg_dsn, autocommit=False) as c:
        if c.execute("select to_regclass('public.prior_opportunities') is null").fetchone()[0]:
            c.execute(P004.read_text())
        c.execute("insert into auth.users(id,email) values (%s,'h@example.test') on conflict do nothing", (O,))
        c.execute("delete from public.app_owner"); c.execute("insert into public.app_owner(owner_id) values (%s)", (O,))
        pid, b, facts, docs = seed(c); apply_005(c)
        as_owner(c); c.execute("select public.review_fact(%s, 'reject')", (facts["skill"],)); as_admin(c)
        with pytest.raises(psycopg.errors.RaiseException, match="REFUSED"):
            with c.transaction():
                c.execute(R005.read_text())
        assert c.execute("select count(*) from public.evidence_fact_reviews").fetchone()[0] == 1
        c.rollback()
    with psycopg.connect(pg_dsn, autocommit=False) as c:  # letters present, no reviews: still refused
        if c.execute("select to_regclass('public.prior_opportunities') is null").fetchone()[0]:
            c.execute(P004.read_text())
        c.execute("insert into auth.users(id,email) values (%s,'h@example.test') on conflict do nothing", (O,))
        c.execute("delete from public.app_owner"); c.execute("insert into public.app_owner(owner_id) values (%s)", (O,))
        pid, b, facts, docs = seed(c); apply_005(c, docs)  # (no ensure_pre_005: apply_005 is idempotent on a 005 harness)
        with pytest.raises(psycopg.errors.RaiseException, match="third_party_letter"):
            with c.transaction():
                c.execute(R005.read_text())
        c.rollback()


# ---------------------------------------------------------------------------------------------------------------
# Isolated migration rehearsal + validator phases (preflight-005 / post_validate_005) end to end on the harness.
# ---------------------------------------------------------------------------------------------------------------
def _load_validator():
    import importlib.util
    spec = importlib.util.spec_from_file_location("p2v_005", REPO / "scripts" / "p2_hosted_validate.py")
    v = importlib.util.module_from_spec(spec); spec.loader.exec_module(v)
    v.RESULTS.clear(); v.LINES.clear()
    return v


def _load_004_helpers():
    import importlib.util
    spec = importlib.util.spec_from_file_location("t004", REPO / "agents" / "tests" / "db" / "test_p3_candidate_history_proposal.py")
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


def _all_table_digests(c, owner):
    """md5 of every owner row of the P2 + 004 tables (full row text) — the rehearsal invariant."""
    out = {}
    for t in ("jobs", "job_sources", "candidate_profiles", "candidate_documents", "work_items", "agent_runs", "audit_events",
              "applications", "application_packages", "approvals", "job_evaluations", "resume_versions",
              "prior_opportunities", "prior_opportunity_events", "import_batches"):
        out[t] = c.execute(f"select count(*), coalesce(md5(string_agg(t::text, ',' order by t::text)),'') from public.{t} t where owner_id=%s", (owner,)).fetchone()
    # evidence_facts: everything except the columns 005 legitimately changes (markers in source_ref; new columns)
    out["evidence_facts"] = c.execute("select count(*), md5(string_agg(id::text||'|'||category||'|'||claim||'|'||verified_by_owner::text||'|'||trust||'|'||evidence_class||'|'||coalesce(evidence_document_id::text,'')||'|'||coalesce(import_batch_id::text,'')"
                                      "||'|'||regexp_replace(source_ref, ' \\|\\| review:.*$', ''), ',' order by id)) from public.evidence_facts where owner_id=%s", (owner,)).fetchone()
    return out


def test_isolated_rehearsal_preserves_p2_and_004_data_and_validator_phases_pass(pg_dsn):
    """Owner condition 4/5: a synthetic P2 + 004 state (jobs, sources, 46 opportunities + events, batch, facts incl. two
    legacy markers, documents, audit rows) is digested, 005 is applied, preflight-005 then post_validate_005 run, and
    every P2/004 digest is unchanged. Nothing here touches hosted."""
    v = _load_validator(); t004 = _load_004_helpers()
    with psycopg.connect(pg_dsn, autocommit=False) as c:
        if c.execute("select to_regclass('public.prior_opportunities') is null").fetchone()[0]:
            c.execute(P004.read_text())
        c.execute("insert into auth.users(id,email) values (%s,'h@example.test') on conflict do nothing", (O,))
        c.execute("delete from public.app_owner"); c.execute("insert into public.app_owner(owner_id) values (%s)", (O,))
        c.execute("create schema if not exists supabase_migrations")
        c.execute("create table if not exists supabase_migrations.schema_migrations(version text primary key, name text, statements text[])")
        c.execute("insert into supabase_migrations.schema_migrations(version, name) values (%s,'001'),(%s,'002'),(%s,'003'),(%s,'004') on conflict do nothing",
                  (v.MIG["001"], v.MIG["002"], v.MIG["003"], v.MIG["004"]))
        ensure_pre_005(c)
        # the 005 file is staged in this checkout, so preflight would call `supabase db push --dry-run`: answer it locally
        v.run_cli = lambda args, cwd: (0, "Would push these migrations:\n • 20261028000000_005_fact_review_audit.sql\n") if "--dry-run" in args else (1, "refused")
        # P2-like state: a fixture source and a few jobs; 004-like state: 46 opportunities + events in one batch; facts with 2 legacy markers
        sid = c.execute("insert into public.job_sources(owner_id, provider, site_token, enabled) values (%s,'fixture','synthetic-p2',false) returning id", (O,)).fetchone()[0]
        for i in range(5):
            c.execute("insert into public.jobs(owner_id, source_id, external_job_id, canonical_key, title, employer, original_url, raw_metadata) values (%s,%s,%s,%s,%s,'Example Co',%s,'{\"provider\":\"fixture\",\"synthetic\":\"true\"}')",
                      (O, sid, f"bench-{i}", f"fixture:synthetic-p2:bench-{i}", f"Role {i}", f"https://example.test/jobs/{i}"))
        pid, b, facts, docs = seed(c, with_marker=True)
        c.execute("update public.evidence_facts set source_ref = source_ref || ' || review:left_unverified@2026-10-25' where id=%s", (facts["skill"],))
        t004.simulate_import(c, O, "pkg-rehearsal")
        pre_digest = _all_table_digests(c, O)
        assert pre_digest["prior_opportunities"][0] == 46 and pre_digest["evidence_facts"][0] == 4
        # preflight (read-only) on the pre-005 database
        snap = v.phase_preflight_005(c, "host=127.0.0.1 dbname=rehearsal", {"OWNER_USER_ID": str(O)})
        pre_results = {n: ok for n, ok, _ in v.RESULTS}
        assert pre_results["migration history: exactly 001, 002, 003, 004 recorded"] and pre_results["no 005 objects present yet"]
        assert pre_results["005 is additive (only allow-listed idempotent re-creations drop anything)"]
        assert snap["breakdown"]["markers"] == 2 and snap["baseline"]["prior_opportunities"] == 46 and snap["baseline"]["evidence_facts"] == 4
        assert _all_table_digests(c, O) == pre_digest  # preflight changed nothing
        failed_pre = [n for n, ok, _ in v.RESULTS if not ok]
        # the only acceptable preflight failure in the harness: the 'local migrations dir' check when the 005 file is not staged is fine (it is), so expect none
        assert failed_pre == [], failed_pre
        # apply 005 (the rehearsal)
        c.execute(P005.read_text())
        c.execute("insert into supabase_migrations.schema_migrations(version, name) values (%s,'005')", (v.MIG["005"],))
        v.RESULTS.clear()
        v.post_validate_005(c, O, snap)
        failed_post = [(n, d) for n, ok, d in v.RESULTS if not ok]
        assert failed_post == [], failed_post
        assert len(v.RESULTS) >= 24
        # P2 + 004 data byte-identical (facts compared with markers stripped, which is exactly what 005 restores)
        assert _all_table_digests(c, O) == pre_digest
        assert c.execute("select source_ref from public.evidence_facts where id=%s", (facts["education"],)).fetchone()[0] == "pkg:row4"
        assert c.execute("select source_ref from public.evidence_facts where id=%s", (facts["skill"],)).fetchone()[0] == "pkg:row2"
        assert c.execute("select decision, count(*) from public.evidence_fact_reviews group by 1").fetchall() == [("marker_migrated", 2)]
        # idempotent second application: no new review rows, digests still equal
        c.execute(P005.read_text())
        assert c.execute("select count(*) from public.evidence_fact_reviews").fetchone()[0] == 2
        assert _all_table_digests(c, O) == pre_digest
        c.rollback()
