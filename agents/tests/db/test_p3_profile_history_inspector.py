"""C5-0: the read-only profile history / snapshot / comparison tool (scripts/p3_profile_history.py). Runs against the
local PostgreSQL harness with synthetic data only: privacy by default, read-only, deterministic snapshots, and the
outcome classes NO_WRITE / PARTIAL_W1 / COMPLETE / COMPLETE_WITH_UNEXPECTED_FIELDS / UNEXPECTED (never a retry)."""
from __future__ import annotations

import importlib.util
import json
import os
import re
import subprocess
import sys
import uuid
from pathlib import Path

import psycopg
import pytest

REPO = Path(__file__).resolve().parents[3]
SCRIPT = REPO / "scripts" / "p3_profile_history.py"
O = uuid.UUID("abababab-1111-4111-8111-abababababab")
SECRETS = ("Enrolled (anticipated) PRIVATE-E8-NOTE", "ATTESTATION-PRIVATE-TEXT", "SOURCE-PRIVATE-REF", "WORDING-PRIVATE", "HEADLINE-PRIVATE")
DOC = "11111111-2222-4333-8444-555555555555"


def _mod():
    spec = importlib.util.spec_from_file_location("p3_profile_history_t", SCRIPT)
    m = importlib.util.module_from_spec(spec)
    sys.modules["p3_profile_history_t"] = m
    spec.loader.exec_module(m)  # type: ignore[union-attr]
    return m


def _checklist(**over):
    cl = {f"E{i}": {"status": "needs_review", "evidence_type": "none", "source": "", "document_id": "", "confirmed_on": "", "note": ""} for i in range(1, 12)}
    cl["E8"] = {"status": "owner_confirmed", "evidence_type": "owner_attestation", "source": "", "document_id": "", "confirmed_on": "2026-10-28", "note": SECRETS[0]}
    cl["E3"] = {"status": "needs_review", "evidence_type": "official_source", "source": SECRETS[2], "document_id": DOC, "confirmed_on": "", "note": ""}
    cl.update(over)
    return cl


def _as_owner(c, sql, params):
    c.execute("select set_config('request.jwt.claim.sub', %s, false)", (str(O),))
    try:
        c.execute(sql, params)
    finally:
        c.execute("select set_config('request.jwt.claim.sub', '', false)")


def _save_w1(c, brief):
    _as_owner(c, "select public.create_profile_version(%s::jsonb)", (json.dumps(brief),))


def _save_w2(c, a0=None, a1=None, wa="unknown", se="unknown", attest=False, text=""):
    _as_owner(c, "select public.set_profile_eligibility(%s, %s, %s, %s, %s, %s)", (wa, se, a0, a1, attest, text))


@pytest.fixture
def seeded(pg_dsn):
    with psycopg.connect(pg_dsn, autocommit=True) as c:
        c.execute("insert into auth.users(id,email) values (%s,'h@example.test') on conflict do nothing", (O,))
        c.execute("delete from public.app_owner"); c.execute("insert into public.app_owner(owner_id) values (%s)", (O,))
        c.execute("delete from public.candidate_profiles where owner_id=%s", (O,))
        _save_w1(c, {"headline": SECRETS[4]})  # version 1: legacy, no checklist
        _save_w1(c, {"headline": SECRETS[4], "education": "kept", "eligibility_checklist": _checklist(), "eligibility_checklist_saved_on": "2026-10-28"})
        _save_w2(c, wa="owner_confirmed", attest=True, text=SECRETS[1])  # version 2 statuses (attestation text goes to audit metadata)
        _save_w2(c)  # back to unknown, still version 2
    yield pg_dsn
    with psycopg.connect(pg_dsn, autocommit=True) as c:
        c.execute("delete from public.candidate_profiles where owner_id=%s", (O,))
        c.execute("delete from public.app_owner where owner_id=%s", (O,))   # the singleton row must not leak into later tests


def _digest(dsn):
    with psycopg.connect(dsn, autocommit=True) as c:
        return c.execute("select (select count(*) from public.candidate_profiles), (select count(*) from public.audit_events),"
                         " (select md5(string_agg(a::text, ',' order by id)) from public.audit_events a),"
                         " (select md5(string_agg(p::text, ',' order by id)) from public.candidate_profiles p)").fetchone()


def _run(dsn, *args):
    r = subprocess.run([sys.executable, str(SCRIPT), *args], check=False, capture_output=True, text=True, env={**os.environ, "INTERNPILOT_RO_DSN": dsn}, cwd=str(REPO))
    return r


def _snap(dsn, path):
    r = _run(dsn, "--snapshot", str(path))
    assert r.returncode == 0, r.stderr
    return json.loads(path.read_text())


def test_history_is_private_read_only_and_old_versions_load(seeded):
    before = _digest(seeded)
    r = _run(seeded, "10")
    assert r.returncode == 0, r.stderr
    out = r.stdout
    assert "candidate_profiles versions (owner-scoped): 2" in out and "== version 1 " in out and "== version 2 " in out
    assert "(no eligibility_checklist stored in this version)" in out  # legacy version 1 still loads
    assert "E8   status=owner_confirmed" in out and "state=owner_attested" in out and "note=present" in out
    assert "E3   status=needs_review" in out and "state=documented" in out and "source=present document=present" in out
    assert "profile_version_created" in out and '"attestation_text": "present"' in out
    for s in (*SECRETS, DOC, str(O)):
        assert s not in out
    assert _digest(seeded) == before


def test_snapshot_is_deterministic_private_and_readonly(seeded, tmp_path):
    before = _digest(seeded)
    a, b = _snap(seeded, tmp_path / "a.json"), _snap(seeded, tmp_path / "b.json")
    assert a == b and a["contract"] == "profile_snapshot-1.0" and a["latest_version"] == 2
    text = (tmp_path / "a.json").read_text()
    for s in (*SECRETS, DOC, str(O)):
        assert s not in text
    assert a["versions"][0]["checklist"] is None and a["versions"][1]["checklist"]["E8"]["note"] == "present"
    assert _digest(seeded) == before


def test_tool_refuses_to_write():
    code = SCRIPT.read_text().split('"""', 2)[2].lower()
    code = "\n".join(line.split("#", 1)[0] for line in code.splitlines())
    assert not re.search(r"\binsert\s+into\b|\bupdate\s+\S+\s+set\b|\bdelete\s+from\b|\btruncate\b|\bcall\s+\w|create_profile_version|set_profile_eligibility", code)
    assert "default_transaction_read_only = on" in code


def _cl_after_e5(hours=40):
    e5 = {"status": "owner_confirmed", "evidence_type": "owner_attestation", "source": "", "document_id": "", "confirmed_on": "2026-10-31", "note": "", "hours_per_week": hours}
    return _checklist(E5=e5)


def _brief(cl):
    return {"headline": SECRETS[4], "education": "kept", "eligibility_checklist": cl, "eligibility_checklist_saved_on": "2026-10-31"}


def test_complete_save_is_classified_and_only_expected_fields_change(seeded, tmp_path):
    m = _mod()
    b = _snap(seeded, tmp_path / "before.json")
    with psycopg.connect(seeded, autocommit=True) as c:
        _save_w1(c, _brief(_cl_after_e5()))
        _save_w2(c, a0="2027-01-04", a1="2027-07-02")
    a = _snap(seeded, tmp_path / "after.json")
    r = m.compare(b, a, {"E5"}, {"availability_start", "availability_end"})
    assert r["outcome"] == "COMPLETE" and r["counts_delta"] == {"candidate_profiles": 1, "audit_events": 2}
    assert [e["event_type"] for e in r["new_audit_events"]] == ["profile_version_created", "profile_eligibility_set"]
    ch = r["changes_vs_previous_version"]
    assert set(ch["hard"]) == {"availability_start", "availability_end"} and list(ch["checklist_items"]) == ["E5"]
    assert any("hours_per_week: - → 40" in x for x in ch["checklist_items"]["E5"]) and any("state: missing → owner_attested" in x for x in ch["checklist_items"]["E5"])
    assert ch["career_brief_keys_changed"] == [] and ch["career_brief_keys_removed"] == []
    # the same save judged against a narrower expectation is flagged, never accepted
    assert m.compare(b, a, {"E1"}, {"availability_start", "availability_end"})["outcome"] == "COMPLETE_WITH_UNEXPECTED_FIELDS"
    cli = _run(seeded, "--compare", str(tmp_path / "before.json"), str(tmp_path / "after.json"), "--expect-items", "E5", "--expect-hard", "availability_start,availability_end")
    assert cli.returncode == 0 and "OUTCOME: COMPLETE" in cli.stdout
    for s in (*SECRETS, DOC):
        assert s not in cli.stdout


def test_partial_write_is_detected_and_stops(seeded, tmp_path):
    m = _mod()
    b = _snap(seeded, tmp_path / "before.json")
    with psycopg.connect(seeded, autocommit=True) as c:
        _save_w1(c, _brief(_cl_after_e5()))  # W2 never happens
    a = _snap(seeded, tmp_path / "after.json")
    r = m.compare(b, a, {"E5"}, {"availability_start", "availability_end"})
    assert r["outcome"] == "PARTIAL_W1" and r["counts_delta"] == {"candidate_profiles": 1, "audit_events": 1}
    assert r["action"].startswith("STOP") and "Do not retry" in r["action"] and "corrective save" in r["action"]
    cli = _run(seeded, "--compare", str(tmp_path / "before.json"), str(tmp_path / "after.json"))
    assert cli.returncode == 2 and "OUTCOME: PARTIAL_W1" in cli.stdout


def test_no_write_and_unexpected_outcomes(seeded, tmp_path):
    m = _mod()
    b = _snap(seeded, tmp_path / "before.json")
    assert m.compare(b, b)["outcome"] == "NO_WRITE"
    with psycopg.connect(seeded, autocommit=True) as c:  # an audit event without a new version
        _save_w2(c)
    a = _snap(seeded, tmp_path / "after.json")
    r = m.compare(b, a)
    assert r["outcome"] == "UNEXPECTED" and r["action"].startswith("STOP")
    # an existing version that changed (history must be immutable) is unexpected even without new rows
    tampered = json.loads(json.dumps(b))
    tampered["versions"][0]["hard"]["work_auth_status"] = "owner_confirmed"
    assert m.compare(b, tampered)["outcome"] == "UNEXPECTED"
    # an unrelated count change is unexpected
    other = json.loads(json.dumps(b))
    other["counts"]["evidence_facts"] += 1
    assert m.compare(b, other)["outcome"] == "UNEXPECTED"
    assert m.compare({"contract": "x"}, b)["outcome"] == "UNCERTAIN"


def test_unrelated_brief_key_change_is_flagged(seeded, tmp_path):
    m = _mod()
    b = _snap(seeded, tmp_path / "before.json")
    with psycopg.connect(seeded, autocommit=True) as c:
        brief = _brief(_cl_after_e5())
        brief.pop("education")  # a save that lost an unrelated key (Observation E class)
        _save_w1(c, brief)
        _save_w2(c, a0="2027-01-04", a1="2027-07-02")
    r = m.compare(b, _snap(seeded, tmp_path / "after.json"), {"E5"}, {"availability_start", "availability_end"})
    assert r["outcome"] == "COMPLETE_WITH_UNEXPECTED_FIELDS" and r["changes_vs_previous_version"]["career_brief_keys_removed"] == ["education"]


def test_free_text_changes_are_reported_without_content(seeded, tmp_path):
    m = _mod()
    b = _snap(seeded, tmp_path / "before.json")
    cl = _cl_after_e5()
    cl["E8"] = {**cl["E8"], "note": "a different PRIVATE note"}
    with psycopg.connect(seeded, autocommit=True) as c:
        _save_w1(c, _brief(cl))
        _save_w2(c, a0="2027-01-04", a1="2027-07-02")
    r = m.compare(b, _snap(seeded, tmp_path / "after.json"), {"E5"}, {"availability_start", "availability_end"})
    assert r["outcome"] == "COMPLETE_WITH_UNEXPECTED_FIELDS"
    assert r["changes_vs_previous_version"]["checklist_items"]["E8"] == ["note: changed (content not shown)"]
    assert "PRIVATE" not in "\n".join(m.compare_lines(r))
