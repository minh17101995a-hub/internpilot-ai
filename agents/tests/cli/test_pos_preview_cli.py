"""The read-only positioning preview (report 55, section 29): the function and its CLI. Synthetic data only.

It plans in memory, writes nothing and prints registry ids, tags and counts, never CV text.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from internpilot.cli.preview_positioning import main as preview_main
from internpilot.cv.positioning import CAREERS, Positioning
from internpilot.cv.preview import preview
from internpilot.cv.render import template_sha256
from internpilot.cv.tailor import JobTarget, plan_cv
from internpilot.cv.versions import PreviousCv
from internpilot.notify import DryRunSender
from internpilot.pipeline.run import Store, run_daily

NOW = datetime(2026, 11, 19, 1, 0, tzinfo=UTC)
TESTS = Path(__file__).resolve().parents[1]
CASES = ("product_intern_intake_unknown", "affiliate_bd_remote_first", "digital_marketing_end_after_availability")


def _target() -> JobTarget:
    return JobTarget("greenhouse:acme:1", "Acme Robotics", "Product Intern", "product",
                     {"product": 3.0, "requirements": 2.0, "testing": 2.0}, hashlib.sha256(b"jd").hexdigest(),
                     positioning=Positioning("product_delivery", {"requirements": 3.0, "uat": 2.0, "kpi_governance": 2.0}))


def _record(registry: Any, target: JobTarget) -> dict[str, Any]:
    plan = plan_cv(registry, target)
    return {"template_sha256": template_sha256(), "jd_snapshot_sha256": target.jd_snapshot_sha256,
            "plan": {"order": list(plan.order), "projects_heading": plan.projects_heading,
                     "project_order": list(plan.project_order), "layouts": {k: list(v) for k, v in plan.layouts.items()},
                     "skill_block_id": plan.skill_block_id, "summary_id": plan.summary_id,
                     "employer_details": dict(plan.employer_details), "compact_level": 0},
            "bullets": [{"owner": o, "statement_id": i, "text": registry.statement(i).text}
                        for o, ids in plan.layouts.items() for i in ids],
            "qa_report": {"metrics": {"words": plan.words}}}


def test_preview_compares_the_current_cv_with_the_proposed_one(v2_registry: Any) -> None:
    t = _target()
    out = preview(v2_registry, t, (PreviousCv(1, "passed", None, _record(v2_registry, t)),))
    assert out["career"] == "product_delivery" and out["jd_top_tags"]
    assert out["proposed"]["summary_id"] == out["current"]["summary_id"] and out["cv_action"]["action"] == "reuse"
    cov = out["proposed"]["coverage"]
    assert cov["jd_tags_total"] == 3 and set(cov["jd_top_tags_covered"]) | set(cov["jd_top_tags_missing"]) == set(out["jd_top_tags"])
    assert len(out["proposed"]["strongest"]) == 3 and out["proposed"]["words"] == out["current"]["words"]
    assert preview(v2_registry, t)["current"] is None and preview(v2_registry, t)["cv_action"]["action"] == "new"


@pytest.fixture
def repo(tmp_path: Path, v2_profile: Any, v2_registry: Any) -> Path:
    priv = tmp_path / "private" / "internpilot2"
    run_dir = priv / "run"
    run_dir.mkdir(parents=True)
    cases = {c["id"]: c for c in json.loads((TESTS / "regression" / "cases.json").read_text(encoding="utf-8"))["cases"]}
    rows = [cases[i]["posting"] for i in CASES]
    (priv / "postings.json").write_text(json.dumps({"postings": rows}), encoding="utf-8")
    for name, src in (("profile.json", TESTS / "fixtures_v2" / "profile_synthetic.json"),
                      ("registry.json", TESTS / "cv" / "fixtures" / "registry_synthetic.json")):
        (priv / name).write_bytes(src.read_bytes())
    from internpilot.cli.daily_run import load_postings

    store = Store()
    run_daily(load_postings(priv / "postings.json"), profile=v2_profile, registry=v2_registry, store=store, now=NOW,
              local_date="2026-11-19", cv_dir=run_dir / "cv", sender=DryRunSender(run_dir / "outbox"), owner_ref="o",
              app_base_url="https://internpilot.example", tailor=False)
    store.save(run_dir / "state.json")
    return tmp_path


def _args(repo: Path) -> list[str]:
    priv = repo / "private" / "internpilot2"
    return ["--postings", str(priv / "postings.json"), "--profile", str(priv / "profile.json"), "--registry",
            str(priv / "registry.json"), "--state", str(priv / "run" / "state.json"), "--now", "2026-11-19T09:00:00+08:00"]


def test_the_cli_prints_ids_and_counts_and_writes_nothing(repo: Path, v2_registry: Any, capsys: pytest.CaptureFixture[str]) -> None:
    before = sorted(str(p) for p in repo.rglob("*"))
    assert preview_main(_args(repo), root=repo) == 0
    out = capsys.readouterr().out
    data = json.loads(out)
    assert sorted(str(p) for p in repo.rglob("*")) == before                 # nothing written
    assert [r["position"] for r in data["postings"]] == [1, 2, 3]
    assert all(r["career"] in CAREERS and "proposed" in r for r in data["postings"])
    texts = [s.text for s in v2_registry.statements] + [m.text for m in v2_registry.summaries]
    assert not any(x in out for x in texts)                                 # never CV text


def test_the_cli_refuses_inputs_outside_private(repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    outside = tmp_path / "postings.json"
    outside.write_text("{}", encoding="utf-8")
    args = _args(repo)
    args[args.index("--postings") + 1] = str(outside)
    assert preview_main(args, root=repo) == 2 and "REFUSED" in capsys.readouterr().out
    args = _args(repo)
    args[args.index("--now") + 1] = "2026-11-19T09:00:00"
    assert preview_main(args, root=repo) == 2
