"""InternPilot 2.0: one daily run in dry-run mode (no application, no employer contact, no real email).

    python3 scripts/v2_daily_run.py --demo                                  # fictional candidate, synthetic postings
    python3 scripts/v2_daily_run.py --postings private/internpilot2/postings.json \\
        --profile private/internpilot2/screening_profile.json --registry private/internpilot2/evidence_registry.json \\
        --history private/internpilot2/history_manifest.json --state-dir private/internpilot2/run

    WORKER_MODE=live_readonly ENABLE_REAL_JOB_FETCH=true python3 scripts/v2_daily_run.py --greenhouse https://job-boards.eu.greenhouse.io/<board>=<Company> ...
                                                                            # also read Greenhouse boards (GET only, US or EU)

Reads postings from a JSON file (the output of a read-only source or owner-entered postings), screens them, plans at most
three CV packages, runs document QA and writes owner notifications as files under <state-dir>/outbox. Nothing is sent.
Every private input and every output must be inside the repository's git-ignored private/ directory. The terminal
shows counts only; details are in <state-dir>/run_report_<date>.json.
"""

from __future__ import annotations

import argparse
import json
import os
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from internpilot.config import LIVE_READS_HINT, Settings
from internpilot.cv.registry import RegistryError, load_registry
from internpilot.history.manifest import HistoryError, HistoryIndex, load_manifest
from internpilot.net import SafeHttpClient
from internpilot.notify.outbox import DryRunSender
from internpilot.pipeline.cap import CapUnavailable, DailyCap, DatabaseCap
from internpilot.pipeline.discovery import postings_from_run
from internpilot.pipeline.policy import Policy
from internpilot.pipeline.resolutions import ResolutionError, ResolutionSet
from internpilot.pipeline.run import DiscoveredPosting, Store, render_review_queue, run_daily
from internpilot.privacy import PrivatePathError, private_path
from internpilot.screening.profile import ProfileError, load_profile
from internpilot.sources.base import SourceConfig
from internpilot.sources.greenhouse import BoardRefError, GreenhouseAdapter, parse_board_ref

REPO = Path(__file__).resolve().parents[4]
FIELDS = ("employer", "title", "url", "location", "location_signal", "requisition_id", "description", "listed", "internship_type", "source")


def load_postings(path: Path) -> list[DiscoveredPosting]:
    data = json.loads(path.read_text(encoding="utf-8"))
    rows = data["cases"] if isinstance(data, dict) and "cases" in data else data.get("postings", data) if isinstance(data, dict) else data
    out = []
    for row in rows:
        p = row.get("posting", row)
        if p.get("description") == "same as case 1":
            continue  # a regression-fixture marker, not a posting
        if not isinstance(p.get("description"), str):
            p = {**p, "description": None}
        out.append(DiscoveredPosting(**{k: p[k] for k in FIELDS if k in p}))
    return out


def main(argv: list[str] | None = None, root: Path | None = None, client: SafeHttpClient | None = None) -> int:
    repo = root or REPO
    private_dir, tests = repo / "private", repo / "agents" / "tests"
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--demo", action="store_true", help="fictional candidate and synthetic postings; writes to a temporary folder")
    for name in ("postings", "profile", "registry", "history", "state-dir", "now"):
        ap.add_argument(f"--{name}")
    ap.add_argument("--resolutions", help="the owner's resolutions file, inside private/ (optional; report 55)")
    ap.add_argument("--no-cv", action="store_true", help="plan CV packages but do not create documents")
    ap.add_argument("--greenhouse", action="append", default=[], metavar="BOARD[=Company]",
                    help="read-only discovery from a Greenhouse board: a token or an official board URL on the US or EU "
                         "viewer domain (repeatable); needs WORKER_MODE=live_readonly and ENABLE_REAL_JOB_FETCH=true")
    ap.add_argument("--timezone", default="Asia/Singapore")
    ap.add_argument("--app-base-url", default="http://localhost:3000")
    ap.add_argument("--max-cv", type=int, default=10)
    ap.add_argument("--cap-dsn-env", metavar="NAME",
                    help="database mode for the daily CV cap (proposal 010): the name of the environment variable that "
                         "holds the database connection string. Without it the state file's count is the cap. With it, "
                         "the run refuses to start when the database cannot be reached (fail closed)")
    a = ap.parse_args(argv)
    now = datetime.fromisoformat(a.now) if a.now else datetime.now(UTC)
    if now.tzinfo is None:
        print("REFUSED: --now needs a UTC offset, e.g. 2026-11-19T09:00:00+08:00")
        return 2
    try:
        if a.demo:
            state_dir = Path(tempfile.mkdtemp(prefix="internpilot2_demo_"))
            postings = load_postings(tests / "regression" / "cases.json")
            profile = load_profile(tests / "fixtures_v2" / "profile_synthetic.json")
            registry = load_registry(tests / "cv" / "fixtures" / "registry_synthetic.json")
            history = None
            resolutions = None
        else:
            missing = [n for n in ("profile", "registry", "state_dir") if not getattr(a, n)]
            missing += [] if (a.postings or a.greenhouse) else ["postings"]
            if missing:
                print("REFUSED: missing " + ", ".join("--" + m.replace("_", "-") for m in missing) + " (or use --demo)")
                return 2
            state_dir = private_path(a.state_dir, private_dir)
            postings = load_postings(private_path(a.postings, private_dir, must_exist=True)) if a.postings else []
            profile = load_profile(private_path(a.profile, private_dir, must_exist=True))
            registry = load_registry(private_path(a.registry, private_dir, must_exist=True))
            history = HistoryIndex.from_manifest(load_manifest(private_path(a.history, private_dir, must_exist=True))) if a.history else None
        resolutions = ResolutionSet.load(private_path(a.resolutions, private_dir, must_exist=True)) if a.resolutions else None
    except (PrivatePathError, ProfileError, RegistryError, HistoryError, ResolutionError) as e:
        print(str(e))
        return 2
    local_date = now.astimezone(ZoneInfo(a.timezone)).strftime("%Y-%m-%d")
    cap: DailyCap | None = None
    cap_conn = None
    if a.cap_dsn_env:
        if a.demo:
            print("REFUSED: database mode for the CV cap cannot be combined with --demo")
            return 2
        dsn = os.environ.get(a.cap_dsn_env, "")
        if not dsn:
            print(f"REFUSED: database mode needs the connection string in {a.cap_dsn_env}; no CV is made (fail closed)")
            return 2
        # the database driver is loaded only in database mode
        try:
            from internpilot.db import connect

            cap_conn = connect(dsn)
            cap = DatabaseCap(cap_conn)
            used = cap.today()[1]
        except (CapUnavailable, Exception) as e:   # noqa: BLE001 - any failure to reach the cap refuses the run
            print(f"REFUSED: the daily CV cap in the database is unavailable ({type(e).__name__}); no CV is made "
                  "(fail closed)")
            if cap_conn is not None:
                cap_conn.close()
            return 2
        print(f"cap:      database mode; {used} of 10 CV versions already reserved today")
    store = Store.load(state_dir / "state.json")
    notes: list[str] = []
    found = closed = 0
    if a.greenhouse:
        if a.demo:
            print("REFUSED: --greenhouse reads real job boards and cannot be combined with --demo")
            return 2
        settings = Settings()
        if not settings.live_reads_allowed:
            print(f"REFUSED: --greenhouse reads real job boards (GET only); {LIVE_READS_HINT}")
            return 2
        http = client or SafeHttpClient(allowlist=settings.egress_allowlist)
        for ref in a.greenhouse:
            board, _, company = ref.partition("=")
            try:
                token, region = parse_board_ref(board)
            except BoardRefError as e:
                print(f"REFUSED: {e}")
                return 2
            src = SourceConfig(f"greenhouse:{token}", "greenhouse", token,
                               {"company_name": company.strip() or token, "region": region})
            outcome = postings_from_run(GreenhouseAdapter().discover(src, http, now), store, f"greenhouse:{token}:")
            postings += outcome.postings
            found, closed = found + outcome.listed, closed + outcome.not_listed
            notes += outcome.notes
    report = run_daily(postings, profile=profile, registry=registry, store=store, now=now, local_date=local_date,
                       cv_dir=state_dir / "cv", sender=DryRunSender(state_dir / "outbox"), owner_ref="owner",
                       app_base_url=a.app_base_url, history=history, policy=Policy(max_cv_packages_per_run=a.max_cv), tailor=not a.no_cv,
                       resolutions=resolutions, cap=cap)
    if cap_conn is not None:
        cap_conn.close()
    report.warnings.extend(notes)
    store.save(state_dir / "state.json")
    (state_dir / f"run_report_{local_date}.json").write_text(json.dumps(report.as_dict(), indent=1, ensure_ascii=False), encoding="utf-8")
    (state_dir / f"review_queue_{local_date}.md").write_text(render_review_queue(store, local_date), encoding="utf-8")
    sent = sum(1 for n in report.notifications if n["sent_now"])
    print(f"InternPilot 2.0 daily run ({report.mode}) for {local_date}" + (" [DEMO: fictional candidate, synthetic postings]" if a.demo else ""))
    if a.greenhouse:
        print(f"discovery: {len(a.greenhouse)} board(s), {found} listed, {closed} no longer listed, {len(notes)} note(s) (GET only)")
    print(f"postings seen {report.seen}: new {report.new}, changed {report.changed}, unchanged {report.unchanged}, closed {report.closed}; evaluated {report.evaluated}")
    print("states:   " + ", ".join(f"{k}={v}" for k, v in report.by_state.items()))
    print(f"CVs:      planned {report.auto_tailor_planned}, created {len(report.packages)}, QA passed "
          f"{sum(1 for p in report.packages if p['qa_status'] == 'passed')}")
    print(f"messages: {sent} written as files (dry run, nothing sent); warnings {len(report.warnings)}")
    print("applications submitted 0; employer forms opened 0; employer messages 0; real emails 0")
    where = str(state_dir) if a.demo else f"private/{state_dir.relative_to(private_dir.resolve())}"
    print(f"details:  {where}/run_report_{local_date}.json and review_queue_{local_date}.md" + ("" if a.demo else " (private, not for commit)"))
    return 0
