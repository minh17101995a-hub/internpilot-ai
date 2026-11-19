"""The local dry-evaluation CLI: runs on the packaged fixture, every output validates against the contract, and the
script has no database or network imports (it cannot reach hosted data)."""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import jsonschema

REPO = Path(__file__).resolve().parents[3]
SCRIPT = REPO / "scripts" / "p3b_dry_evaluate.py"
SCHEMA = json.loads((REPO / "agents" / "src" / "internpilot" / "schemas" / "job_evaluation.schema.json").read_text())


def test_cli_outputs_validate_and_are_stable():
    r1 = subprocess.run([sys.executable, "-I", str(SCRIPT)], capture_output=True, text=True, cwd=str(REPO), check=True)
    r2 = subprocess.run([sys.executable, "-I", str(SCRIPT)], capture_output=True, text=True, cwd=str(REPO), check=True)
    assert r1.stdout == r2.stdout
    docs = [json.loads(chunk) for chunk in re.split(r"\n(?=\{)", r1.stdout.strip()) if chunk.strip()]
    assert len(docs) == 4
    for d in docs:
        jsonschema.validate(d, SCHEMA)
    by = {d["job_id"]: d for d in docs}
    assert by["job-a"]["eligibility"] == "eligible"
    assert by["job-b"]["owner_excluded"] and by["job-b"]["eligibility"] == "needs_review"  # no JD → G9 posting requirements unreadable
    assert next(g for g in by["job-b"]["eligibility_reasons"] if g["gate"] == "G9")["result"] == "unknown"
    assert by["job-c"]["eligibility"] == "ineligible" and by["job-c"]["posting_available"] == "unknown"
    assert by["job-d"]["eligibility"] == "needs_review" and "Singaporeans only" in (next(g for g in by["job-d"]["eligibility_reasons"] if g["gate"] == "G1")["posting_excerpt"] or "")
    assert "no writes, no model calls" in r1.stderr


def test_cli_and_library_have_no_database_or_network_imports():
    forbidden = re.compile(r"^\s*(import|from)\s+(psycopg|httpx|requests|urllib|socket|supabase|internpilot\.db|internpilot\.net)\b", re.MULTILINE)
    assert not forbidden.search(SCRIPT.read_text())
    for p in (REPO / "agents" / "src" / "internpilot" / "eligibility").glob("*.py"):
        assert not forbidden.search(p.read_text()), p.name
