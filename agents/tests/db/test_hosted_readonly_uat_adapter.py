"""Local test of the READ-ONLY hosted adapter (scripts/p3b_hosted_readonly_uat.py) against the harness: sample selection,
owner scoping, privacy of the printed summary, contract validation of every evaluation, and zero writes (row counts
and full-row digests identical before and after; the script text contains no write statement)."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import re
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import jsonschema
import psycopg

REPO = Path(__file__).resolve().parents[3]
SCRIPT = REPO / "scripts" / "p3b_hosted_readonly_uat.py"
SCHEMA = json.loads((REPO / "agents" / "src" / "internpilot" / "schemas" / "job_evaluation.schema.json").read_text())
O = uuid.UUID("abababab-1111-4111-8111-abababababab")
TABLES = ("jobs", "job_sources", "candidate_profiles", "evidence_facts", "prior_opportunities", "prior_opportunity_events", "audit_events", "job_evaluations", "evidence_fact_reviews")


def _h(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def _digest(c):
    return {t: c.execute(f"select count(*), md5(coalesce(string_agg(x::text, '|' order by x.id), '')) from public.{t} x").fetchone() for t in TABLES}


OTHER = uuid.UUID("cdcdcdcd-2222-4222-8222-cdcdcdcdcdcd")
CLEAN_TABLES = ("prior_opportunity_events", "prior_opportunities", "evidence_fact_reviews", "evidence_facts", "candidate_profiles", "jobs", "job_sources", "import_batches")  # audit_events are append-only (immutable trigger) and stay


def _cleanup(c):
    """Leave the shared harness database exactly as the other suites expect it: nothing for either owner."""
    for t in CLEAN_TABLES:
        c.execute(f"delete from public.{t} where owner_id in (%s, %s)", (O, OTHER))
    c.execute("delete from auth.users where id=%s", (OTHER,))  # the stranger exists only for this test
    c.execute("delete from public.app_owner")  # singleton; the suites that need it insert their own


def _seed(c):
    _cleanup(c)
    c.execute("insert into auth.users(id,email) values (%s,'h@example.test') on conflict do nothing", (O,))
    c.execute("delete from public.app_owner"); c.execute("insert into public.app_owner(owner_id) values (%s)", (O,))
    for t in ("jobs", "job_sources", "candidate_profiles", "evidence_facts", "prior_opportunities"):
        c.execute(f"delete from public.{t} where owner_id=%s", (O,))
    c.execute("select set_config('request.jwt.claim.sub', %s, false)", (str(O),))
    checklist = {f"E{i}": {"status": "needs_review", "evidence_type": "none"} for i in range(1, 12)}
    checklist["E8"] = {"status": "owner_confirmed", "evidence_type": "owner_attestation", "confirmed_on": "2026-10-28", "note": "Expected graduation July 2027 (anticipated)."}
    checklist["E5"] = {"status": "needs_review", "evidence_type": "none", "note": "PRIVATE NOTE MUST NOT PRINT"}
    c.execute("select public.create_profile_version(%s::jsonb)", (json.dumps({"tracks": ["growth"], "excluded_companies": ["Blocked Co"], "excluded_tracks": [], "preferred_companies": [], "eligibility_checklist": checklist}),))
    c.execute("select set_config('request.jwt.claim.sub', '', false)")
    pid = c.execute("select id from public.candidate_profiles where owner_id=%s order by profile_version desc limit 1", (O,)).fetchone()[0]
    c.execute("insert into public.evidence_facts(owner_id, profile_id, category, claim, source_ref, trust, evidence_class) values (%s,%s,'skill','Growth Strategy [PROFESSIONAL] — SECRET-CLAIM-TEXT funnel analytics','T2-candidate:Conversation','self_reported','T2')", (O, pid))
    src_real = c.execute("insert into public.job_sources(owner_id, provider, site_token) values (%s,'greenhouse','acme') returning id", (O,)).fetchone()[0]
    src_fix = c.execute("insert into public.job_sources(owner_id, provider, site_token) values (%s,'fixture','synthetic-board') returning id", (O,)).fetchone()[0]
    now = datetime.now(UTC)
    def job(src, ext, key, emp, title, status, itype, signal, jd, seen=now - timedelta(days=2), synthetic=False):
        meta = {"location_signal": signal}
        if synthetic: meta["synthetic"] = True
        c.execute("insert into public.jobs(owner_id, source_id, external_job_id, canonical_key, employer, title, original_url, description_text, status, internship_type, last_seen_at, raw_metadata)"
                  " values (%s,%s,%s,%s,%s,%s,'https://jobs.example/x',%s,%s,%s,%s,%s)", (O, src, ext, key, emp, title, jd, status, itype, seen, json.dumps(meta)))
    job(src_real, "1", "greenhouse:acme:1", "Acme", "Growth Intern", "open", "internship", "singapore", None)                       # S1 only (no JD)
    job(src_real, "2", "greenhouse:acme:2", "Acme", "Growth Analyst Intern", "unverified", "unknown", "singapore", "Run growth experiments. Singaporeans only.")  # S2 only
    job(src_real, "3", "greenhouse:acme:3", "Blocked Co", "Growth Intern", "open", "internship", "singapore", "Growth experiments with SQL.")   # S1 ∩ S2, excluded
    job(src_real, "4", "greenhouse:acme:4", "Acme", "Growth Intern", "open", "internship", "elsewhere", "JD present but not Singapore")         # excluded by filter
    job(src_real, "5", "greenhouse:acme:5", "Acme", "Growth Associate", "open", "non_internship", "singapore", None)                             # excluded: stored non-internship
    job(src_fix, "6", "fixture:synthetic-board:6", "Acme", "Growth Intern", "open", "internship", "singapore", "synthetic", synthetic=True)      # excluded (synthetic)
    job(src_real, "7", "greenhouse:acme:7", "Acme", "Software Engineer, New Grad", "open", "unknown", "singapore", "New graduates join full-time. Prior internship experience is a plus.")  # excluded: title non-internship
    job(src_real, "8", "greenhouse:acme:8", "Acme", "Financial Data Analyst", "open", "unknown", "singapore", "This 6-month internship sits in finance. You will use SQL.")         # included: description role statement
    job(src_real, "9", "greenhouse:acme:9", "Acme", "Deal Strategist", "open", "unknown", "singapore", "You will negotiate pricing.")                                            # excluded: ambiguous, listed
    job(src_real, "10", "greenhouse:acme:10", "Acme", "Marketing Intern", "closed", "internship", "singapore", "Old posting.")                                                # excluded: closed
    other = OTHER
    c.execute("insert into auth.users(id,email) values (%s,'p3b-other@example.test') on conflict do nothing", (other,))
    src_o = c.execute("insert into public.job_sources(owner_id, provider, site_token) values (%s,'greenhouse','other') on conflict do nothing returning id", (other,)).fetchone()
    if src_o:
        c.execute("insert into public.jobs(owner_id, source_id, external_job_id, canonical_key, employer, title, original_url, description_text, status, internship_type, raw_metadata)"
                  " values (%s,%s,'9','greenhouse:other:9','Other Owner Co','Growth Intern','https://jobs.example/o','jd','open','internship',%s)", (other, src_o[0], json.dumps({"location_signal": "singapore"})))
    b = c.execute("insert into public.import_batches(owner_id, kind, package_sha256, status, applied_at) values (%s,'candidate_package',%s,'applied',now()) returning id", (O, _h("p3b-adapter-test-pkg"))).fetchone()[0]
    c.execute("insert into public.prior_opportunities(owner_id, import_batch_id, source_ref, employer, employer_normalized, role_title, title_normalized, research_stage, source_row_sha256)"
              " values (%s,%s,'APP-777','Acme','acme','Growth Intern','growth intern','cv_drafted',%s)", (O, b, _h("APP-777")))


def test_adapter_is_read_only_owner_scoped_private_and_contract_valid(pg_dsn):
    try:
        _run_adapter_case(pg_dsn)
    finally:
        with psycopg.connect(pg_dsn, autocommit=True) as c:
            _cleanup(c)


def _run_adapter_case(pg_dsn):
    with psycopg.connect(pg_dsn, autocommit=True) as c:
        _seed(c)
        before = _digest(c)
    import sys
    spec = importlib.util.spec_from_file_location("p3b_ro", SCRIPT); m = importlib.util.module_from_spec(spec); sys.modules["p3b_ro"] = m; spec.loader.exec_module(m)
    v = m._module("p2v_ro_t", "scripts/p2_hosted_validate.py")
    now = datetime(2026, 10, 29, 0, 0, tzinfo=UTC)
    with v.connect(pg_dsn) as conn:
        lines, evaluations = m.run(conn, now, 20, ["zzz"])
        # any write in this session must be refused
        try:
            conn.execute("update public.jobs set title = title where false"); raised = False
        except psycopg.errors.ReadOnlySqlTransaction:
            raised = True
        assert raised
    text = "\n".join(lines)
    # pool = 8 real Singapore rows (jobs 1, 2, 3, 5, 7, 8, 9, 10); selected = 1 (stored+title), 3 (stored+title), 2 (title), 8 (description)
    assert "real Singapore-signal rows = 8; selected = 4" in text
    assert "excluded: non-internship (stored_non_internship)" in text and "excluded: non-internship (title_non_internship)" in text
    assert "excluded: ambiguous role type (no_signal)" in text and "Deal Strategist" in text and "excluded: posting closed" in text
    order = [ln.split("key=")[1].split()[0] for ln in lines if "key=" in ln]
    assert order == ["greenhouse:acme:1", "greenhouse:acme:3", "greenhouse:acme:2", "greenhouse:acme:8"]  # priority, then canonical_key
    assert "[description_role_statement]" in text and "New Grad" not in "\n".join(ln for ln in lines if "key=" in ln)
    keys = {e["job_id"] for e in evaluations}
    assert len(keys) == 4 and all(jsonschema.validate(e, SCHEMA) is None for e in evaluations)
    assert "Other Owner Co" not in text and "greenhouse:other:9" not in text  # owner scoping
    assert "SECRET-CLAIM-TEXT" not in text and "PRIVATE NOTE MUST NOT PRINT" not in text and "https://" not in text  # privacy
    assert "distribution: eligible=0" in text  # unknown hard statuses never become eligible
    assert "actions ranked" in text and "candidate-side gaps" in text and "job-side gaps" in text
    by = {e["job_id"]: e for e in evaluations}
    excluded = [e for e in evaluations if e["owner_excluded"]]
    assert len(excluded) == 1 and excluded[0]["eligibility"] != "ineligible"
    assert any(e["prior_history_flags"] and e["prior_history_flags"][0]["source_ref"] == "APP-777" for e in evaluations)
    assert all(e["profile_version"] == 1 and e["model_version"] is None for e in evaluations)
    with psycopg.connect(pg_dsn, autocommit=True) as c:
        assert _digest(c) == before  # zero writes, including job_evaluations and audit_events
    assert by


def test_adapter_script_contains_no_write_statements():
    src = SCRIPT.read_text()
    code = src.split('"""', 2)[2]  # module docstring excluded; comments stripped
    code = "\n".join(line.split("#", 1)[0] for line in code.splitlines()).lower()
    sql_writes = r"\binsert\s+into\b|\bupdate\s+\S+\s+set\b|\bdelete\s+from\b|\btruncate\b|\bcopy\s+\S+\s+from\b|\bcall\s+\w|\bcreate\s+(table|function|index|schema|trigger|policy)|\balter\s+table\b|\bdrop\s+(table|function|index|schema|trigger|policy)|\bgrant\b|\brevoke\b|\bon\s+conflict\b|\breturning\b|\bselect\s+public\.\w+\("
    assert not re.search(sql_writes, code), "write statement or function call present"
    assert "job_evaluations" not in code  # never referenced outside the docstring
    assert "default_transaction_read_only = on" in src
