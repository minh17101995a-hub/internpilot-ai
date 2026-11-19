"""History manifest: status rules, file verification, duplicate matching and the import plan. Synthetic records."""

from __future__ import annotations

import hashlib
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from internpilot.history import (
    HistoryIndex,
    HistoryManifest,
    import_plan,
    load_manifest,
    verify_files,
)
from internpilot.history.manifest import STATE_OF, HistoryError
from internpilot.pipeline.state import State


def h(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def record(rid: str, status: str, **kw: Any) -> dict[str, Any]:
    base: dict[str, Any] = {"record_id": rid, "group": "group_x", "employer": "Harbour Pay", "role_title": "Product Intern",
                            "status": status, "provenance": ["synthetic test manifest"]}
    base.update(kw)
    return base


def manifest(*records: dict[str, Any], **kw: Any) -> HistoryManifest:
    return HistoryManifest.model_validate({"schema_version": "1.0", "manifest_version": "t1", "generated_on": date(2026, 11, 18),
                                           "records": list(records), **kw})


CONFIRMED = {"reported_on": "2026-11-16", "channel": "chat"}
CV = [{"path": "group_x/01/cv.docx", "sha256": h("docx"), "bytes": 4, "kind": "cv_docx"},
      {"path": "group_x/01/cv.pdf", "sha256": h("pdf"), "bytes": 3, "kind": "cv_pdf"}]


def test_a_cv_file_never_implies_a_submission() -> None:
    m = manifest(record("B-01", "CV_PREPARED_NOT_SUBMITTED", files=CV))
    assert m.counts() == {"CV_PREPARED_NOT_SUBMITTED": 1} and m.records[0].has_cv
    with pytest.raises(ValidationError, match="needs the owner's confirmation; files never imply one"):
        manifest(record("B-01", "SUBMITTED_USER_CONFIRMED", files=CV))
    with pytest.raises(ValidationError, match="only with the submitted status"):
        manifest(record("B-01", "CV_PREPARED_NOT_SUBMITTED", files=CV, owner_confirmation=CONFIRMED))
    ok = manifest(record("S-01", "SUBMITTED_USER_CONFIRMED", owner_confirmation=CONFIRMED))
    conf = ok.records[0].owner_confirmation
    assert conf is not None and conf.submitted_on is None and conf.verification == "not_independently_verified"
    assert STATE_OF["CV_PREPARED_NOT_SUBMITTED"] == State.READY_FOR_OWNER_REVIEW and STATE_OF["EXCLUDED"] == State.INELIGIBLE


def test_manifest_validation_and_baseline() -> None:
    with pytest.raises(ValidationError, match="duplicate record ids"):
        manifest(record("A-01", "RESEARCHED"), record("A-01", "RESEARCHED"))
    with pytest.raises(ValidationError, match="needs its reason"):
        manifest(record("C-01", "EXCLUDED"))
    with pytest.raises(ValidationError):
        manifest(record("A-01", "RESEARCHED", posting_url="http://insecure.example/job"))
    with pytest.raises(ValidationError, match="relative to the private root"):
        manifest(record("A-01", "RESEARCHED", files=[{"path": "../outside.pdf", "sha256": h("x"), "bytes": 1, "kind": "cv_pdf"}]))
    m = manifest(record("S-01", "SUBMITTED_USER_CONFIRMED", owner_confirmation=CONFIRMED), record("B-01", "CV_PREPARED_NOT_SUBMITTED"),
                 baseline={"SUBMITTED_USER_CONFIRMED": 16}, group_baseline={"group_x": 2})
    assert m.baseline_problems() == ["status SUBMITTED_USER_CONFIRMED: expected 16, found 1"]


def test_missing_and_changed_files_are_reported_never_created(tmp_path: Path) -> None:
    m = manifest(record("B-01", "CV_PREPARED_NOT_SUBMITTED", files=CV))
    assert [(p.path, p.problem) for p in verify_files(m, tmp_path)] == [("group_x/01/cv.docx", "missing"), ("group_x/01/cv.pdf", "missing")]
    assert list(tmp_path.iterdir()) == []                                  # nothing synthesised
    d = tmp_path / "group_x" / "01"
    d.mkdir(parents=True)
    (d / "cv.docx").write_bytes(b"docx")
    (d / "cv.pdf").write_bytes(b"pdX")                                     # same size, different content
    assert [(p.path, p.problem) for p in verify_files(m, tmp_path)] == [("group_x/01/cv.pdf", "hash_mismatch")]
    (d / "cv.pdf").write_bytes(b"pdf")
    assert verify_files(m, tmp_path) == []
    with pytest.raises(HistoryError, match="not found"):
        load_manifest(tmp_path / "absent.json")


def test_duplicate_matching_levels() -> None:
    idx = HistoryIndex.from_manifest(manifest(
        record("S-01", "SUBMITTED_USER_CONFIRMED", owner_confirmation=CONFIRMED, requisition_id="5001777",
               posting_url="https://job-boards.greenhouse.io/harbourpay/jobs/5001777"),
        record("B-01", "CV_PREPARED_NOT_SUBMITTED", role_title="Growth Intern", requisition_id="R-22", files=CV),
        record("C-01", "EXCLUDED", role_title="Data Analyst Intern", exclusion_reason="LANGUAGE REQUIREMENT NOT MET")))
    exact = idx.match(employer="Harbour Pay", title="Product Intern (2027)", url="https://job-boards.greenhouse.io/harbourpay/jobs/5001777?gh_src=x&utm_source=y")
    assert exact is not None and (exact.record_id, exact.level) == ("S-01", "exact") and exact.blocks_recommendation and exact.blocks_new_cv
    by_req = idx.match(employer="HARBOUR PAY", title="Something else", requisition_id="r-22")
    assert by_req is not None and by_req.record_id == "B-01" and not by_req.blocks_recommendation and by_req.blocks_new_cv
    probable = idx.match(employer="Harbour Pay", title="Data Analyst Intern")
    assert probable is not None and probable.level == "probable" and not probable.blocks_recommendation and not probable.blocks_new_cv
    assert idx.match(employer="Other Co", title="Product Intern") is None


def test_import_plan_is_stable_and_never_marks_submitted() -> None:
    m = manifest(
        record("S-01", "SUBMITTED_USER_CONFIRMED", owner_confirmation=CONFIRMED, posting_url="https://job-boards.greenhouse.io/harbourpay/jobs/5001777", files=CV),
        record("S-02", "SUBMITTED_USER_CONFIRMED", owner_confirmation=CONFIRMED, role_title="Second role, same posting",
               posting_url="https://job-boards.greenhouse.io/harbourpay/jobs/5001777?gh_src=1"),
        record("C-01", "EXCLUDED", role_title="Data Analyst Intern", exclusion_reason="LANGUAGE REQUIREMENT NOT MET"),
        missing_files=[{"name": "Seed_Data.json", "expected": "handoff folder", "note": "not found"}])
    plan, again = import_plan(m), import_plan(m)
    assert plan == again and plan["package_sha256"] == m.sha256() and plan["counts"]["rows"] == 3
    assert {r["submission_state"] for r in plan["rows"]} == {"unknown"}
    assert plan["owner_reported_submitted"] == ["S-01", "S-02"] and plan["missing_files"][0]["name"] == "Seed_Data.json"
    by = {r["source_ref"]: r for r in plan["rows"]}
    assert by["S-01"]["canonical_key"] == "greenhouse:harbourpay:5001777" and by["S-02"]["canonical_key"] is None
    assert "same posting as S-01" in by["S-02"]["notes"] and by["S-01"]["research_stage"] == "cv_drafted"
    assert by["C-01"]["pipeline_state"] == "INELIGIBLE" and by["S-01"]["pipeline_state"] == "SUBMITTED_USER_CONFIRMED"
    assert by["S-01"]["employer_normalized"] == "harbour pay" and by["S-01"]["cv_version_ref"] == "cv.pdf"
    assert len({r["source_row_sha256"] for r in plan["rows"]}) == 3
