"""Fast-Track F1 shortlist (scripts/f1_shortlist.py) — synthetic fixtures only: input schema and malformed postings,
provenance states, deterministic relevance ranking, dedup across inputs, intended-window check, deadline extraction,
historical-opportunity labelling, unknown-gate preservation, privacy, no writes/fetches."""

from __future__ import annotations

import importlib.util
import json
import re
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
SCRIPT = REPO / "scripts" / "f1_shortlist.py"
FIX = REPO / "agents" / "src" / "internpilot" / "data" / "eligibility_fixtures"
NOW = datetime(2026, 11, 1, tzinfo=UTC)


def _mod():
    spec = importlib.util.spec_from_file_location("f1_shortlist_t", SCRIPT)
    m = importlib.util.module_from_spec(spec)
    sys.modules["f1_shortlist_t"] = m
    spec.loader.exec_module(m)
    return m


@pytest.fixture(scope="module")
def m():
    return _mod()


@pytest.fixture(scope="module")
def demo(m):
    profile, facts, sources, hist = m.load_fixture(FIX / "f1_demo.json")
    manual, problems = m.load_manual(FIX / "f1_manual_demo.json", NOW)
    ad = m._module("p3b_ro_adapter_f1_t", "scripts/p3b_hosted_readonly_uat.py")
    rows, decisions = m.shortlist(profile, facts, sources + manual, hist, NOW, 20, ad)
    return profile, facts, sources, manual, problems, rows, decisions


# ---- input schema / malformed postings ----------------------------------------------------------------------------

def test_manual_schema_rejects_malformed_entries_without_guessing(m, tmp_path, demo):
    _p, _f, _s, manual, problems, _r, _d = demo
    assert [s.key for s in manual] == ["manual:M1", "manual:M2", "manual:M5"]
    assert any("M3: url must start with https://" in p for p in problems) and any("M4: missing title" in p for p in problems)
    assert any("M5: verified_on needs verified_evidence" in p for p in problems)
    assert next(s for s in manual if s.key == "manual:M5").provenance == m.PROVENANCE_MANUAL  # not verified without evidence
    bad = tmp_path / "bad.json"
    bad.write_text("{not json")
    assert m.load_manual(bad, NOW) == ([], ["manual file unreadable: JSONDecodeError"])
    bad.write_text(json.dumps({"postings": [{"ref": "A", "employer": "X", "title": "Y", "url": "https://x", "location": "Singapore", "posting_start": "01/02/2027"}]}))
    srcs, probs = m.load_manual(bad, NOW)
    assert srcs[0].job.posting_start is None and "A: posting_start must be YYYY-MM-DD" in probs
    bad.write_text(json.dumps({"postings": [{"ref": "A", "employer": "X", "title": "Y", "url": "https://x", "location": "Singapore", "duration_months": 40}]}))
    assert m.load_manual(bad, NOW)[0][0].job.posting_duration_months is None
    bad.write_text(json.dumps({"postings": [{"ref": "A"}] * 26}))
    assert m.load_manual(bad, NOW)[1] == ["manual file has 26 postings; the limit is 25"]
    assert m.load_manual(tmp_path / "missing.json", NOW)[1] == ["manual file not found: missing.json"]
    assert m.load_manual(None, NOW) == ([], [])


def test_template_placeholder_is_not_a_description(m, tmp_path):
    t = tmp_path / "t.json"
    t.write_text(json.dumps(m.TEMPLATE))
    srcs, probs = m.load_manual(t, NOW)
    assert probs == [] and srcs[0].job.description_text is None and srcs[0].provenance == m.PROVENANCE_MANUAL


# ---- provenance ---------------------------------------------------------------------------------------------------

def test_provenance_states(m, demo):
    _p, _f, sources, manual, _pr, rows, _d = demo
    assert {s.provenance for s in sources} == {m.PROVENANCE_DB}
    assert next(s for s in manual if s.key == "manual:M1").provenance == m.PROVENANCE_VERIFIED
    assert next(s for s in manual if s.key == "manual:M2").provenance == m.PROVENANCE_MANUAL
    for r in rows:
        assert r.evaluation["posting_available"] in ("listed_open", "unknown")  # never "open" claimed from the snapshot
    manual_rows = [r for r in rows if r.source.provenance != m.PROVENANCE_DB]
    assert manual_rows and all(r.evaluation["posting_available"] == "unknown" for r in manual_rows)


# ---- ranking ------------------------------------------------------------------------------------------------------

def test_ranking_is_deterministic_domain_first_and_not_by_fit(m, demo):
    _p, _f, _s, _m, _pr, rows, _d = demo
    titles = [r.source.job.title for r in rows]
    assert titles[0] == "Data Analyst Intern, Business Intelligence"
    assert titles.index("Growth Product Intern") > titles.index("AI Solutions Intern")  # fit 60.8 (high) ranks below relevance
    acme = next(r for r in rows if r.source.job.employer == "Acme Pte Ltd")
    assert acme.evaluation["score"] > 50 and acme.rank > 3
    assert titles[-1] == "Software Engineer, Intern"  # possible exclusion ranks last but is NOT dropped
    swe = rows[-1]
    assert swe.evaluation["owner_exclusion"]["status"] == "possible_match" and swe.evaluation["owner_excluded"] is False
    assert swe.domain.endswith("(possible owner exclusion)")
    rel = [r.relevance for r in rows]
    assert rel == sorted(rel, reverse=True)
    again, _ = m.shortlist(*demo[:2], demo[2] + demo[3], m.load_fixture(FIX / "f1_demo.json")[3], NOW, 20, m._module("p3b_ro_adapter_f1_t2", "scripts/p3b_hosted_readonly_uat.py"))
    assert [(r.source.key, r.rank, r.relevance) for r in again] == [(r.source.key, r.rank, r.relevance) for r in rows]


def test_relevance_labels_are_readable(m):
    dom, score, why = m.relevance("Data Analyst Intern, Business Intelligence", "Build dashboards with SQL.")
    assert dom == "Data / business analytics" and score == 11 and "\\" not in why and "?" not in why and "business intelligence" in why
    assert m.relevance("Warehouse Associate", "Pick and pack.")[0] == "Unclassified"


# ---- dedup ----------------------------------------------------------------------------------------------------------

def test_duplicates_across_inputs_merge_without_losing_provenance(m, demo):
    _p, _f, _s, _m, _pr, rows, decisions = demo
    orbit = [r for r in rows if r.source.job.employer == "Orbit Pay"]
    assert len(orbit) == 1 and orbit[0].source.provenance == m.PROVENANCE_DB
    assert [x.key for x in orbit[0].merged] == ["manual:M1"] and orbit[0].merged[0].provenance == m.PROVENANCE_VERIFIED
    assert sum(decisions.values()) == 12  # 10 db + 3 manual − 1 merged = 12 decisions, nothing silently dropped


# ---- window, deadline, history -----------------------------------------------------------------------------------------

def test_window_check_against_intended_availability_not_profile(m, demo):
    _p, _f, _s, _m, _pr, rows, _d = demo
    by = {r.source.job.employer: r for r in rows}
    assert "inside the intended" in by["Sunrise Insurance"].window_check and "(structured)" in by["Sunrise Insurance"].window_check
    assert "OUTSIDE" in by["Helio Retail"].window_check
    assert by["Nimbus Analytics"].window_check.startswith("window not stated") and "duration stated 26 weeks" in by["Nimbus Analytics"].window_check
    # G4 itself stays candidate-unknown: the intended window is not in the profile
    for r in rows:
        g4 = next(g for g in r.evaluation["eligibility_reasons"] if g["gate"] == "G4")
        assert g4["result"] == "unknown" and g4["reason"] == "availability dates not set"


def test_deadline_extraction_is_conservative(m, demo):
    _p, _f, _s, _m, _pr, rows, _d = demo
    by = {r.source.job.employer: r for r in rows}
    assert by["Acme Pte Ltd"].deadline.startswith("posting states: 15 December 2026")
    assert by["Lumen Consulting"].deadline.startswith("posting states: 30 November 2026")
    assert by["Orbit Pay"].deadline == "posting states: rolling basis"
    assert by["Nimbus Analytics"].deadline == "not stated"


def test_history_rows_are_tracking_records_not_applications(m, demo):
    _p, _f, _s, _m, _pr, rows, _d = demo
    by = {r.source.job.employer: r for r in rows}
    assert "CV drafted, submission unknown (possibly applied)" in by["Acme Pte Ltd"].duplicate
    assert "confirmed submitted (history evidence)" in by["Orbit Pay"].duplicate
    assert "researched only, not a submission" in by["Nimbus Analytics"].duplicate
    assert all("never suppressed automatically" in r.duplicate for r in rows if r.duplicate != "none")
    assert by["Orbit Pay"].rank  # a confirmed submission is still shown, not suppressed


# ---- eligibility unknowns preserved -----------------------------------------------------------------------------------

def test_unknown_gates_stay_unknown_and_missing_evidence_never_excludes(m, demo):
    _p, _f, _s, _m, _pr, rows, decisions = demo
    assert all(r.evaluation["eligibility"] == "needs_review" for r in rows)
    for r in rows:
        g = {x["gate"]: x for x in r.evaluation["eligibility_reasons"]}
        assert g["G1"]["result"] == "unknown" and g["G2"]["result"] == "unknown"
    tango = next(r for r in rows if r.source.job.employer == "Tango Ops")
    assert tango.role_kind == "ambiguous"  # kept, labelled, not relabelled
    assert "excluded: non-internship (role classifier)" in decisions and "excluded: posting stale in the snapshot" in decisions
    text = m.report(rows, decisions, [], demo[0], NOW, 10, 3)
    assert "Unknown gates are unknown, not passes" in text and "never used to rank or drop" in text
    assert "G9 unknown" in text  # posting-side restriction families stay unknown (never inferred)


# ---- privacy / safety -------------------------------------------------------------------------------------------------

def test_outputs_carry_no_private_text_and_tool_has_no_writes_or_fetches(m, demo):
    _p, facts, _s, _m, problems, rows, decisions = demo
    text = m.report(rows, decisions, problems, demo[0], NOW, 10, 3)
    summ = m.sanitized_summary(rows, decisions, problems, 10, 3)
    for f in facts:
        assert f.claim not in text and f.claim[:30] not in summ
    assert "https://" not in summ  # the sanitised summary carries no URLs or JD text
    assert "Paste the posting text" not in text
    code = SCRIPT.read_text().split('"""', 2)[2].lower()
    code = "\n".join(line.split("#", 1)[0] for line in code.splitlines())
    assert not re.search(r"\binsert\s+into\b|\bupdate\s+\S+\s+set\b|\bdelete\s+from\b|\brequests\.|\burllib\b|\bhttpx\b|\bfetch\(", code)
    assert "job_evaluations" not in code and "load_profile_facts" in code


def _run(*args):
    return subprocess.run([sys.executable, str(SCRIPT), *args], check=False, capture_output=True, text=True, cwd=str(REPO))


@pytest.fixture
def private_dir():
    """A scratch directory INSIDE the repository's git-ignored private/ (the only allowed output root); removed afterwards."""
    import shutil
    import uuid
    d = REPO / "private" / f"_test_f1_{uuid.uuid4().hex[:8]}"
    d.mkdir(parents=True)
    try:
        yield d
    finally:
        shutil.rmtree(d, ignore_errors=True)


FIXTURE_ARGS = ("--fixture", str(FIX / "f1_demo.json"), "--now", "2026-11-01T00:00:00+00:00")


def test_cli_prints_template_and_requires_now(m):
    r = _run("--template")
    assert r.returncode == 0 and json.loads(r.stdout)["postings"][0]["ref"] == "M1"
    r = _run("--fixture", str(FIX / "f1_demo.json"))
    assert r.returncode == 1 and "--now is required" in r.stderr


def test_out_path_fails_closed_outside_repo_private(m, tmp_path, private_dir):
    """The full report may only be written inside <repo>/private/. A segment merely named 'private' (macOS /private/var…),
    relative paths, `..` traversal and symlink escapes are all refused BEFORE any evaluation, and nothing is written."""
    fake_private = tmp_path / "private"  # outside the repo, but with a 'private' segment (the macOS tmp case)
    fake_private.mkdir()
    link = private_dir / "escape"
    link.symlink_to(tmp_path)
    cases = [
        str(tmp_path / "x.md"),                                   # absolute, outside
        str(fake_private / "x.md"),                                # absolute, 'private' segment outside the repo
        "checklists/evidence/x.md",                                # relative, inside the repo but not private/
        f"private/{private_dir.name}/../../checklists/x.md",     # traversal out of private/
        f"private/{private_dir.name}/escape/x.md",               # symlink escape
        f"private/{private_dir.name}/x.json",                    # wrong extension
        f"private/{private_dir.name}/does-not-exist/x.md",       # missing directory
    ]
    for case in cases:
        r = _run(*FIXTURE_ARGS, "--out", case)
        assert r.returncode == 1 and "REFUSED: --out" in r.stderr, case
        assert "F1 shortlist" not in r.stdout, case  # refused before any work
    assert not (tmp_path / "x.md").exists() and not (fake_private / "x.md").exists() and not (REPO / "checklists" / "x.md").exists()
    assert not (REPO / "checklists" / "evidence" / "x.md").exists() and not list(private_dir.glob("*.md")) and not list(private_dir.glob("*.json"))
    assert m.safe_out_path(f"private/{private_dir.name}/ok.md") == private_dir.resolve() / "ok.md"
    assert m.safe_out_path(str(private_dir / "ok.txt")) == private_dir.resolve() / "ok.txt"  # absolute inside is fine


def test_cli_fixture_mode_writes_only_under_repo_private(m, private_dir):
    r = _run(*FIXTURE_ARGS, "--manual", str(FIX / "f1_manual_demo.json"), "--out", f"private/{private_dir.name}/f1.md", "--limit", "5")
    assert r.returncode == 0, r.stderr
    assert "shown=5" in r.stdout and "safeguards: read-only; 0 rows written; 0 model calls; 0 fetches" in r.stdout
    assert (private_dir / "f1.md").read_text().count("\n## ") == 5
    assert "https://" not in r.stdout  # the printed summary carries no URLs
