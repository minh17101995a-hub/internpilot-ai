"""Command-line tools: private-path guard, counts-only output, idempotent runs. A temporary folder stands in for the repo."""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

import pytest

from internpilot.cli import daily_run, history_import
from internpilot.privacy import PrivatePathError, private_path

TESTS = Path(__file__).resolve().parents[1]


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    """A stand-in repository: private/ with the synthetic profile, registry and postings."""
    priv = tmp_path / "repo" / "private" / "internpilot2"
    priv.mkdir(parents=True)
    shutil.copy(TESTS / "fixtures_v2" / "profile_synthetic.json", priv / "screening_profile.json")
    shutil.copy(TESTS / "cv" / "fixtures" / "registry_synthetic.json", priv / "evidence_registry.json")
    shutil.copy(TESTS / "regression" / "cases.json", priv / "postings.json")
    return tmp_path / "repo"


def test_private_path_guard(tmp_path: Path) -> None:
    root = tmp_path / "repo" / "private"
    root.mkdir(parents=True)
    assert private_path(root / "a" / "b.json", root) == (root / "a" / "b.json").resolve()
    lookalike = tmp_path / "private" / "x.json"                               # a folder merely named "private" elsewhere
    for bad in (tmp_path / "repo" / "agents" / "x.json", lookalike, root / ".." / "escape.json", Path("/tmp/x.json")):
        with pytest.raises(PrivatePathError, match="must be inside the repository's private/ directory"):
            private_path(bad, root)
    link = root / "link"
    link.symlink_to(tmp_path)                                                 # a symlink out of private/ is followed and refused
    with pytest.raises(PrivatePathError):
        private_path(link / "x.json", root)
    with pytest.raises(PrivatePathError, match="was not found"):
        private_path(root / "absent.json", root, must_exist=True)


def test_daily_run_cli_refuses_private_data_outside_private(repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    args = ["--postings", str(repo / "private/internpilot2/postings.json"), "--profile", str(repo / "private/internpilot2/screening_profile.json"),
            "--registry", str(repo / "private/internpilot2/evidence_registry.json"), "--now", "2026-11-19T09:00:00+08:00", "--no-cv"]
    assert daily_run.main([*args, "--state-dir", str(outside)], root=repo) == 2
    assert "REFUSED" in capsys.readouterr().out and list(outside.iterdir()) == []
    assert daily_run.main(["--now", "2026-11-19T09:00:00"], root=repo) == 2                 # a naive clock is refused
    assert daily_run.main(["--now", "2026-11-19T09:00:00+08:00"], root=repo) == 2           # missing inputs


def test_daily_run_cli_is_counts_only_and_idempotent(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    state = repo / "private" / "internpilot2" / "run"
    args = ["--postings", str(repo / "private/internpilot2/postings.json"), "--profile", str(repo / "private/internpilot2/screening_profile.json"),
            "--registry", str(repo / "private/internpilot2/evidence_registry.json"), "--state-dir", str(state),
            "--now", "2026-11-19T09:00:00+08:00", "--no-cv"]
    assert daily_run.main(args, root=repo) == 0
    out = capsys.readouterr().out
    assert "dry_run" in out and "postings seen 9: new 9" in out and "applications submitted 0" in out and "real emails 0" in out
    for private_word in ("Harbour", "Lumen", "Alex", "Product Intern"):               # no employer, role or name on the terminal
        assert private_word not in out
    report = json.loads((state / "run_report_2026-11-19.json").read_text())
    assert report["mode"] == "dry_run" and report["safeguards"]["applications_submitted"] == 0
    queue = (state / "review_queue_2026-11-19.md").read_text()
    assert queue.startswith("# Review queue, 2026-11-19 (dry run)") and "## Needs your decision" in queue
    assert "Nothing here has been sent to an employer" in queue and "INELIGIBLE 1" in queue
    first = (state / "state.json").read_bytes()
    assert daily_run.main(args, root=repo) == 0
    again = capsys.readouterr().out
    assert "new 0" in again and "unchanged 9" in again and "0 written as files" in again
    assert json.loads((state / "state.json").read_text())["events"] == json.loads(first)["events"]


def test_history_import_cli_reports_problems_without_private_detail(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    priv = repo / "private"
    (priv / "g" / "01").mkdir(parents=True)
    (priv / "g" / "01" / "cv.pdf").write_bytes(b"pdf")
    rec = {"group": "g", "employer": "Harbour Pay", "provenance": ["synthetic"]}
    manifest = {"schema_version": "1.0", "manifest_version": "t1", "generated_on": "2026-11-18", "baseline": {"SUBMITTED_USER_CONFIRMED": 1},
                "missing_files": [{"name": "Seed_Data.json", "expected": "handoff", "note": ""}],
                "records": [
                    {**rec, "record_id": "S-01", "role_title": "Product Intern", "status": "SUBMITTED_USER_CONFIRMED",
                     "owner_confirmation": {"reported_on": "2026-11-16", "channel": "chat"},
                     "files": [{"path": "g/01/cv.pdf", "sha256": hashlib.sha256(b"pdf").hexdigest(), "bytes": 3, "kind": "cv_pdf"}]},
                    {**rec, "record_id": "B-01", "role_title": "Growth Intern", "status": "CV_PREPARED_NOT_SUBMITTED",
                     "files": [{"path": "g/02/cv.pdf", "sha256": "a" * 64, "bytes": 3, "kind": "cv_pdf"}]}]}
    mpath = priv / "internpilot2" / "history_manifest.json"
    mpath.write_text(json.dumps(manifest))
    plan = priv / "internpilot2" / "plan.json"
    assert history_import.main(["--manifest", str(mpath), "--plan-out", str(plan)], root=repo) == 1      # one file is missing
    out = capsys.readouterr().out
    assert "missing: record B-01" in out and "1 of 2 present" in out and "not available (nothing was synthesised): Seed_Data.json" in out
    assert "baseline:  matches the expected counts" in out and "Harbour" not in out and "Growth Intern" not in out
    assert not (priv / "g" / "02").exists()                                                             # nothing was created to fill the gap
    rows = json.loads(plan.read_text())["rows"]
    assert {r["submission_state"] for r in rows} == {"unknown"} and len(rows) == 2
    assert history_import.main(["--manifest", str(mpath), "--apply-local", "--dsn", "host=db.example.supabase.co dbname=postgres"], root=repo) == 2
    assert "REFUSED: --apply-local needs a local database" in capsys.readouterr().out
    assert history_import.is_local_dsn("host=127.0.0.1 port=5433 dbname=t") and not history_import.is_local_dsn("postgresql://u@db.example.com/x")
    assert history_import.main(["--manifest", "/tmp/elsewhere.json"], root=repo) == 2


def test_daily_run_cli_reads_owner_resolutions_and_refuses_a_broken_file(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    from internpilot.pipeline.resolutions import ResolutionSet
    from internpilot.pipeline.run import Store

    priv = repo / "private" / "internpilot2"
    state = priv / "run"
    base = ["--postings", str(priv / "postings.json"), "--profile", str(priv / "screening_profile.json"),
            "--registry", str(priv / "evidence_registry.json"), "--state-dir", str(state), "--no-cv"]
    assert daily_run.main([*base, "--now", "2026-11-26T09:00:00+08:00"], root=repo) == 0
    held = next(o for o in Store.load(state / "state.json").opportunities.values() if o.blocking_checks == ["R-DEGREE"])
    rs = ResolutionSet().appended(kind="resolve", posting_key=held.key, snapshot_sha256=held.jd_sha256, check_ids=("R-DEGREE",),
                                  basis="employer_confirmation", reason="The employer confirmed master's students can apply.",
                                  owner="owner", decided_on="2026-11-26")[0]
    rs.save(priv / "owner_resolutions.json")
    capsys.readouterr()
    assert daily_run.main([*base, "--now", "2026-11-27T09:00:00+08:00", "--resolutions", str(priv / "owner_resolutions.json")],
                          root=repo) == 0
    report = json.loads((state / "run_report_2026-11-27.json").read_text())
    assert report["resolutions_applied"] == ["res-0001"]
    assert Store.load(state / "state.json").opportunities[held.key].state == "SHORTLISTED"     # --no-cv: planned, not made
    broken = json.loads((priv / "owner_resolutions.json").read_text())
    broken["entries"][0]["reason"] = "edited after the fact, which breaks the chain"
    (priv / "owner_resolutions.json").write_text(json.dumps(broken))
    capsys.readouterr()
    assert daily_run.main([*base, "--now", "2026-11-28T09:00:00+08:00", "--resolutions", str(priv / "owner_resolutions.json")],
                          root=repo) == 2
    assert "failed validation" in capsys.readouterr().out
