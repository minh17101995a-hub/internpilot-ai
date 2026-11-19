"""Local harness test of the bounded READ-ONLY explanation review (scripts/p3b_hosted_readonly_review.py): exact-prefix
resolution (zero or ambiguous matches refused), pinned profile-version check, only the named jobs evaluated, privacy of
the printed text, contract validation, diagnostic parity with the engine's skill extraction, and zero writes."""
from __future__ import annotations

import importlib.util
import json
import re
import sys
from datetime import UTC, datetime
from pathlib import Path

import jsonschema
import psycopg
import pytest

_spec = importlib.util.spec_from_file_location("p3b_adapter_test_helpers", Path(__file__).with_name("test_hosted_readonly_uat_adapter.py"))
_h = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_h)
O, _cleanup, _digest, _seed = _h.O, _h._cleanup, _h._digest, _h._seed

REPO = Path(__file__).resolve().parents[3]
SCRIPT = REPO / "scripts" / "p3b_hosted_readonly_review.py"
SCHEMA = json.loads((REPO / "agents" / "src" / "internpilot" / "schemas" / "job_evaluation.schema.json").read_text())
NOW = datetime(2026, 10, 28, 16, 0, tzinfo=UTC)


def _mod():
    spec = importlib.util.spec_from_file_location("p3b_review", SCRIPT)
    m = importlib.util.module_from_spec(spec)
    sys.modules["p3b_review"] = m
    spec.loader.exec_module(m)
    return m


def test_review_is_bounded_read_only_private_and_exact(pg_dsn):
    try:
        with psycopg.connect(pg_dsn, autocommit=True) as c:
            _seed(c)
            ids = {r[1]: str(r[0]) for r in c.execute("select id, canonical_key from public.jobs where owner_id=%s", (O,)).fetchall()}
            before = _digest(c)
        m = _mod()
        v = m._adapter()._module("p2v_rev_t", "scripts/p2_hosted_validate.py")
        target = [ids["greenhouse:acme:1"][:8], ids["greenhouse:acme:8"][:8]]
        with v.connect(pg_dsn) as conn:
            lines, evs = m.review(conn, NOW, target, 1)
            with pytest.raises(psycopg.errors.ReadOnlySqlTransaction):
                conn.execute("update public.jobs set title = title where false")
        text = "\n".join(lines)
        assert [e["job_id"] for e in evs] == [ids["greenhouse:acme:1"], ids["greenhouse:acme:8"]]  # exactly the named jobs, full ids
        for e in evs:
            jsonschema.validate(e, SCHEMA)
            assert e["profile_version"] == 1 and e["contract_version"] == "1.3" and e["evaluated_at"] == NOW.isoformat()
        assert "skill-extraction diagnostic" in text and "statement pieces:" in text and "vocabulary skills mentioned:" in text
        assert "SECRET-CLAIM-TEXT" not in text and "PRIVATE NOTE MUST NOT PRINT" not in text and "https://" not in text
        assert "Other Owner Co" not in text and text.count("=== ") == 2
        with v.connect(pg_dsn) as conn, pytest.raises(SystemExit, match="matches 0"):
            m.review(conn, NOW, ["ffffffff"], 1)
        with v.connect(pg_dsn) as conn, pytest.raises(SystemExit, match="profile version is 1, expected 4"):
                m.review(conn, NOW, target, 4)
        with v.connect(pg_dsn) as conn, pytest.raises(SystemExit, match="give 1"):
            m.review(conn, NOW, ["aaaaaaaa"] * 6, 1)  # more than five ids refused before any query
        with psycopg.connect(pg_dsn, autocommit=True) as c:
            assert _digest(c) == before
    finally:
        with psycopg.connect(pg_dsn, autocommit=True) as c:
            _cleanup(c)


def test_ambiguous_prefix_is_refused(pg_dsn):
    try:
        with psycopg.connect(pg_dsn, autocommit=True) as c:
            _seed(c)
            src = c.execute("select id from public.job_sources where owner_id=%s and provider='greenhouse' limit 1", (O,)).fetchone()[0]
            for n in (1, 2):  # two real jobs sharing the 8-char prefix 'abcd1234'
                c.execute("insert into public.jobs(id, owner_id, source_id, external_job_id, canonical_key, employer, title, original_url, status, internship_type, raw_metadata)"
                          " values (%s,%s,%s,%s,%s,'Acme','Twin Intern','https://jobs.example/t','open','internship',%s)",
                          (f"abcd1234-0000-4000-8000-00000000000{n}", O, src, f"t{n}", f"greenhouse:acme:t{n}", json.dumps({"location_signal": "singapore"})))
        m = _mod()
        v = m._adapter()._module("p2v_rev_t2", "scripts/p2_hosted_validate.py")
        with v.connect(pg_dsn) as conn, pytest.raises(SystemExit, match="matches 2 owner-scoped real jobs"):
                m.review(conn, NOW, ["abcd1234"], 1)
        with v.connect(pg_dsn) as conn:
            _lines, evs = m.review(conn, NOW, ["abcd1234-0000-4000-8000-000000000001"], 1)  # a longer prefix is exact
            assert len(evs) == 1
        with v.connect(pg_dsn) as conn, pytest.raises(SystemExit, match="8–36 lowercase"):
            m.review(conn, NOW, ["abcd"], 1)
    finally:
        with psycopg.connect(pg_dsn, autocommit=True) as c:
            _cleanup(c)


def test_diagnostic_mirrors_engine_statement_split():
    m = _mod()
    from internpilot.eligibility.skills import _statements
    jd = ("About us: we are great. You will build dashboards with SQL (e.g. in Looker).\nRequirements:\n• Python\n• Experience with Kubernetes and Terraform\n"
          "Nice to have: Tableau. We offer benefits.")
    engine = [s for lvl, s in _statements("Intern", jd) if lvl != "title"]
    diag = [s for kind, s in m.classify_pieces(jd) if kind == "statement"]
    assert engine == diag
    assert any("e.g. in Looker" in s for s in diag)  # D5: the abbreviation does not end the statement


def test_review_output_has_no_private_profile_text_at_source(pg_dsn, tmp_path):
    """D7: neither stdout lines nor a generated evidence file contain claim text (accepted or left-unverified), checklist
    notes (incl. E8), URLs or full job descriptions — enforced by the engine itself, not by post-export redaction."""
    try:
        with psycopg.connect(pg_dsn, autocommit=True) as c:
            _seed(c)
            pid = c.execute("select id from public.candidate_profiles where owner_id=%s order by profile_version desc limit 1", (O,)).fetchone()[0]
            c.execute("insert into public.evidence_facts(owner_id, profile_id, category, claim, source_ref, trust, evidence_class, review_state) values "
                      "(%s,%s,'skill','Prompt Engineering [ACADEMIC] — LEFTOVER-PRIVATE-CLAIM workflow','T2-candidate:Conversation','self_reported','T2','left_unverified')", (O, pid))
            ids = {r[1]: str(r[0]) for r in c.execute("select id, canonical_key from public.jobs where owner_id=%s", (O,)).fetchall()}
            descs = [r[0] for r in c.execute("select description_text from public.jobs where owner_id=%s and description_text is not null", (O,)).fetchall()]
            claims = [r[0] for r in c.execute("select claim from public.evidence_facts where owner_id=%s", (O,)).fetchall()]
            before = _digest(c)
        m = _mod()
        v = m._adapter()._module("p2v_rev_t3", "scripts/p2_hosted_validate.py")
        with v.connect(pg_dsn) as conn:
            lines, evs = m.review(conn, NOW, [ids["greenhouse:acme:1"][:8]], 1)
        out = tmp_path / "evidence.txt"
        out.write_text("\n".join(lines))
        text = out.read_text()
        assert any(g["kind"] == "excluded_evidence" for g in evs[0]["evidence_gaps"])  # the left-unverified fact is reported …
        for claim in claims:  # … by id and category only
            assert claim not in text and claim[:30] not in text
        for secret in ("LEFTOVER-PRIVATE-CLAIM", "SECRET-CLAIM-TEXT", "PRIVATE NOTE MUST NOT PRINT", "Expected graduation July 2027 (anticipated).", "https://", "http://"):
            assert secret not in text
        for d in descs:
            assert len(d) < 200 or d not in text  # never a full job description
        assert "present (not shown)" in text
        with pytest.raises(SystemExit, match="private profile text"):
            m.privacy_check(["gap: Engineering [ACADEMIC] — LEFTOVER-PRIVATE-CLAIM workflow"], ["Engineering [ACADEMIC] — LEFTOVER-PRIVATE-CLAIM workflow"])
        with pytest.raises(SystemExit, match="URL"):
            m.privacy_check(["see https://jobs.example/x"], [])
        assert "--- full evaluation (contract 1.3) ---" in text  # the section label follows the engine contract
        jd = "Synthetic posting text. " * 20  # 480 chars
        with pytest.raises(SystemExit, match="200\\+ character run"):
            m.privacy_check(["diagnostic"], [], [jd], [{"fit_rationale": jd[:260]}])
        m.privacy_check(["diagnostic"], [], [jd], [{"skill_requirements": {"items": [{"excerpt": jd[:120]}]}}])  # bounded excerpts pass
        with pytest.raises(SystemExit, match="exceeds 400"):
            m.privacy_check([], [], [], [{"eligibility_reasons": [{"posting_excerpt": "x" * 401}]}])
        m.privacy_check([], [], [], [{"score_breakdown": {"dimensions": [{"reason": "y" * 425}]}}])  # composite reasons are not job excerpts
        with psycopg.connect(pg_dsn, autocommit=True) as c:
            assert _digest(c) == before
    finally:
        with psycopg.connect(pg_dsn, autocommit=True) as c:
            _cleanup(c)


def test_review_script_has_no_write_statements():
    code = SCRIPT.read_text().split('"""', 2)[2]
    code = "\n".join(line.split("#", 1)[0] for line in code.splitlines()).lower()
    assert not re.search(r"\binsert\s+into\b|\bupdate\s+\S+\s+set\b|\bdelete\s+from\b|\btruncate\b|\bcall\s+\w|\bcreate\s+table|\balter\s+table|\bgrant\b|\bon\s+conflict\b", code)
    assert "job_evaluations" not in code
    assert "load_profile_facts" in code  # the read-only session is set and asserted by the shared adapter loader
