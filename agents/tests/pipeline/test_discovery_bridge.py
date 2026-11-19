"""From a source run to the daily run (P4.1): duplicates collapse, complete listings close missing jobs, failed or
incomplete runs close nothing, and the daily run never touches the network unless live read-only mode is set."""

from __future__ import annotations

import copy
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from internpilot.cli import daily_run
from internpilot.net import HttpResponse, SafeHttpClient
from internpilot.notify import DryRunSender
from internpilot.pipeline.discovery import postings_from_run
from internpilot.pipeline.run import DiscoveredPosting, Store, run_daily
from internpilot.sources import GreenhouseAdapter, SourceConfig
from internpilot.sources.base import SourceRunResult

NOW = datetime(2026, 11, 19, 1, 0, tzinfo=UTC)
FULL = "https://boards-api.greenhouse.io/v1/boards/acmeeu/jobs?content=true"
EU = "https://job-boards.eu.greenhouse.io/acmeeu/jobs/"
JD = ("&lt;p&gt;Six-month internship in Singapore from January to June 2027.&lt;/p&gt;&lt;h3&gt;Requirements&lt;/h3&gt;"
      "&lt;ul&gt;&lt;li&gt;Strong communication&lt;/li&gt;&lt;li&gt;Spreadsheets&lt;/li&gt;&lt;/ul&gt;")
JOBS = [{"id": 5100000101, "title": "Growth Operations Intern", "location": {"name": "Singapore"}, "absolute_url": EU + "5100000101",
         "content": JD},
        {"id": 5100000102, "title": "Partnerships Intern", "location": {"name": "Singapore"}, "absolute_url": EU + "5100000102",
         "content": JD}]


def run_of(jobs: list[dict], status: int = 200) -> SourceRunResult:
    def transport(url, headers, timeout):
        return HttpResponse(status, {}, json.dumps({"jobs": jobs}).encode(), url)

    http = SafeHttpClient(allowlist=frozenset({"boards-api.greenhouse.io"}), transport=transport, resolver=lambda h: ["8.8.8.8"],
                          sleep=lambda s: None, min_interval=0)
    return GreenhouseAdapter().discover(SourceConfig("s-eu", "greenhouse", "acmeeu", {"company_name": "Acme EU"}), http, NOW)


def test_records_become_postings_and_duplicates_collapse() -> None:
    out = postings_from_run(run_of(JOBS + [copy.deepcopy(JOBS[0])]))
    assert out.listed == 2 and out.listing_complete and [p.requisition_id for p in out.postings] == ["5100000101", "5100000102"]
    p = out.postings[0]
    assert (p.employer, p.url, p.location_signal, p.listed, p.source) == ("Acme EU", EU + "5100000101", "singapore", True, "greenhouse_api")
    assert p.description and p.description.startswith("Six-month internship")


def test_a_complete_listing_closes_missing_jobs_and_a_failed_or_incomplete_one_closes_nothing(tmp_path, v2_profile, v2_registry) -> None:
    store = Store()
    def day(postings: list[DiscoveredPosting], n: int):
        return run_daily(postings, profile=v2_profile, registry=v2_registry, store=store, now=NOW + timedelta(days=n),
                         local_date=f"2026-11-{19 + n}", cv_dir=tmp_path / "cv", sender=DryRunSender(tmp_path / "outbox"),
                         owner_ref="owner-1", app_base_url="https://internpilot.example", tailor=False)

    manual = DiscoveredPosting(employer="Acme EU", title="Growth Operations Intern", url=EU + "5100000101?gh_src=mail",
                               location="Singapore", location_signal="singapore", description=None)
    day([*postings_from_run(run_of(JOBS)).postings, manual], 0)              # adapter + the same job entered by URL
    assert sorted(store.opportunities) == ["greenhouse:acmeeu:5100000101", "greenhouse:acmeeu:5100000102"]
    gone = postings_from_run(run_of(JOBS[:1]), store, "greenhouse:acmeeu:")
    assert gone.not_listed == 1 and [p.listed for p in gone.postings] == [True, False]
    day(gone.postings, 1)
    assert store.opportunities["greenhouse:acmeeu:5100000102"].state == "CLOSED"
    before = {k: o.state for k, o in store.opportunities.items()}
    failed = postings_from_run(run_of([], status=503), store, "greenhouse:acmeeu:")
    assert failed.postings == [] and "tried again on the next run" in failed.notes[0]
    partial = run_of(JOBS[:1])
    partial.status, partial.listing_complete = "partial", False
    incomplete = postings_from_run(partial, store, "greenhouse:acmeeu:")
    assert incomplete.not_listed == 0 and "not treated as closed" in incomplete.notes[0]
    day(failed.postings + incomplete.postings, 2)
    assert {k: o.state for k, o in store.opportunities.items()} == before                # nothing closed or reopened


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    tests = Path(__file__).resolve().parents[1]
    priv = tmp_path / "repo" / "private" / "internpilot2"
    priv.mkdir(parents=True)
    (priv / "screening_profile.json").write_text((tests / "fixtures_v2" / "profile_synthetic.json").read_text())
    (priv / "evidence_registry.json").write_text((tests / "cv" / "fixtures" / "registry_synthetic.json").read_text())
    return tmp_path / "repo"


def test_the_daily_run_reads_a_board_only_in_live_read_only_mode(repo, monkeypatch, capsys) -> None:
    args = ["--greenhouse", "https://job-boards.eu.greenhouse.io/acmeeu=Acme EU", "--profile", str(repo / "private/internpilot2/screening_profile.json"),
            "--registry", str(repo / "private/internpilot2/evidence_registry.json"), "--state-dir", str(repo / "private/internpilot2/run"),
            "--now", "2026-11-19T09:00:00+08:00", "--no-cv"]
    monkeypatch.delenv("WORKER_MODE", raising=False)
    monkeypatch.delenv("ENABLE_REAL_JOB_FETCH", raising=False)
    calls: list[str] = []

    def transport(url, headers, timeout):
        calls.append(url)
        return HttpResponse(200, {}, json.dumps({"jobs": JOBS}).encode(), url)

    http = SafeHttpClient(allowlist=frozenset({"boards-api.greenhouse.io"}), transport=transport, resolver=lambda h: ["8.8.8.8"],
                          sleep=lambda s: None, min_interval=0)
    assert daily_run.main(args, root=repo, client=http) == 2 and calls == []           # default dry_run: refused, no request
    assert "WORKER_MODE=live_readonly and ENABLE_REAL_JOB_FETCH=true" in capsys.readouterr().out
    monkeypatch.setenv("WORKER_MODE", "live_readonly")
    assert daily_run.main(args, root=repo, client=http) == 2 and calls == []           # one switch is not enough
    monkeypatch.setenv("ENABLE_REAL_JOB_FETCH", "true")
    assert daily_run.main(args, root=repo, client=http) == 0 and calls == [FULL]
    out = capsys.readouterr().out
    assert "discovery: 1 board(s), 2 listed, 0 no longer listed" in out and "postings seen 2: new 2" in out
    assert "Acme" not in out and "acmeeu" not in out and "applications submitted 0" in out                   # counts only
    assert daily_run.main(["--greenhouse", "https://evil.test/acmeeu", *args[2:]], root=repo, client=http) == 2
