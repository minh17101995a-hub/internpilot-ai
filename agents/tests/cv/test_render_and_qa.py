"""End to end on the fictional registry: DOCX + PDF on one page, QA, versioning and tamper detection.

Skipped when node or LibreOffice is not installed. No real person's data is used and nothing leaves the machine.
"""

from __future__ import annotations

import copy
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from internpilot.cv import tailor_cv
from internpilot.cv.package import GENERATOR_VERSION
from internpilot.cv.qa import run_qa
from internpilot.cv.registry import EvidenceRegistry
from internpilot.cv.render import (
    RenderError,
    build_docx,
    convert_pdf,
    file_sha256,
    template_sha256,
    tools_ready,
)
from internpilot.cv.tailor import PlanOverrides, build_content, plan_cv

NOW = datetime(2026, 11, 18, 1, 0, tzinfo=UTC)
pytestmark = pytest.mark.skipif(not tools_ready(),
                                reason="requires node and LibreOffice (set SOFFICE_BIN if soffice is not on PATH)")


@pytest.fixture(scope="module")
def package(registry: EvidenceRegistry, tmp_path_factory: pytest.TempPathFactory, target: Any):  # type: ignore[no-untyped-def]
    out = tmp_path_factory.mktemp("cv")
    return tailor_cv(registry, target(), out, "Alex_Tan_Acme_Product_Intern_2027", 1, NOW)


def test_package_passes_qa_on_one_page(package, registry: EvidenceRegistry) -> None:  # type: ignore[no-untyped-def]
    assert package.qa.status == "passed", package.qa.errors
    assert package.qa.metrics["pages"] == 1 and package.notify_allowed
    assert {c.id for c in package.qa.checks} >= {f"A{i}" for i in range(1, 12)} | {f"B{i}" for i in range(1, 9)}
    d = package.as_dict()
    assert d["generator_version"] == GENERATOR_VERSION and d["template_sha256"] == template_sha256()
    assert d["registry_sha256"] == registry.sha256() and len(d["jd_snapshot_sha256"]) == 64
    assert d["cv_sha256"] == file_sha256(package.pdf_path) and d["docx_sha256"] == file_sha256(package.docx_path)
    assert all(b["status"] == "approved" and b["sources"] for b in d["bullets"]) and d["plan"]["pending_items"] == []
    assert package.pdf_path.name.endswith("_v1.pdf") and package.docx_path.name.endswith("_v1.docx")


def test_an_existing_version_is_never_overwritten(package, registry: EvidenceRegistry, target: Any) -> None:  # type: ignore[no-untyped-def]
    before = (file_sha256(package.pdf_path), file_sha256(package.docx_path))
    with pytest.raises(RenderError) as e:
        tailor_cv(registry, target(), package.pdf_path.parent, "Alex_Tan_Acme_Product_Intern_2027", 1, NOW)
    assert e.value.code == "WOULD_OVERWRITE"
    v2 = tailor_cv(registry, target("bd_partnerships", partnerships=3), package.pdf_path.parent, "Alex_Tan_Acme_Product_Intern_2027", 2, NOW)
    assert v2.version == 2 and v2.pdf_path != package.pdf_path and v2.qa.status == "passed"
    assert (file_sha256(package.pdf_path), file_sha256(package.docx_path)) == before


def _rebuild(registry: EvidenceRegistry, content: dict, tmp_path: Path, employer: str | None = "Acme Robotics"):  # type: ignore[no-untyped-def, type-arg]
    docx = tmp_path / "t.docx"
    build_docx(content, docx)
    return run_qa(registry, content, docx, convert_pdf(docx), employer)


@pytest.mark.parametrize(("mutate", "failed"), [
    (lambda c: c["experience"][0].update(dates="Mar 2021 – Present"), {"A3", "A4", "A10"}),
    (lambda c: c["experience"][0]["roles"][0]["bullets"].__setitem__(0, "Led a customer segmentation study and wrote SQL pipelines for three launch markets"), {"A6", "A7", "A10"}),
    (lambda c: c["experience"][0]["roles"][0]["bullets"].append("Grew revenue by 45% in 2025"), {"A6", "A8"}),
    (lambda c: c.update(summary=c["summary"] + " Fluent in Mandarin."), {"A10", "A11"}),
    (lambda c: c["skills"].__setitem__(0, ["Product & Delivery", "Product requirements; Python; product launches."]), {"A9", "A10"}),
    (lambda c: c.update(availability="Available full-time, 1 January – 31 July 2027 | Testville"), {"A1", "A8", "A10"}),
    (lambda c: c["experience"][0]["roles"][0]["bullets"].pop(), {"A7"}),
    (lambda c: c["education"][0].update(dates="Aug 2026 – Aug 2027"), {"A2"}),
])
def test_qa_fails_a_document_that_departs_from_the_record(registry: EvidenceRegistry, tmp_path: Path, mutate, failed: set[str], target: Any) -> None:  # type: ignore[no-untyped-def]
    content = copy.deepcopy(build_content(registry, plan_cv(registry, target())))
    mutate(content)
    qa = _rebuild(registry, content, tmp_path)
    got = {c.id for c in qa.checks if not c.ok}
    assert qa.status == "failed" and failed <= got, got


def test_target_employer_name_must_not_appear(registry: EvidenceRegistry, tmp_path: Path, target: Any) -> None:
    content = build_content(registry, plan_cv(registry, target()))
    assert _rebuild(registry, content, tmp_path, "Orbital Labs").status == "failed"   # the CV names this employer in experience


def test_too_long_for_one_page_fails_layout(registry: EvidenceRegistry, tmp_path: Path, target: Any) -> None:
    content = copy.deepcopy(build_content(registry, plan_cv(registry, target())))
    content["experience"][0]["roles"][0]["bullets"] = content["experience"][0]["roles"][0]["bullets"] * 14
    qa = _rebuild(registry, content, tmp_path)
    assert qa.status == "failed" and "B2" in {c.id for c in qa.checks if not c.ok}


def test_pending_entries_fail_qa_unless_the_owner_allowed_them(registry: EvidenceRegistry, tmp_path: Path, target: Any) -> None:
    ov = PlanOverrides(layouts={"R2": ("M1", "M2p", "M2b")})
    content = build_content(registry, plan_cv(registry, target(), overrides=ov, include_pending=True))
    docx = tmp_path / "p.docx"
    build_docx(content, docx)
    pdf = convert_pdf(docx)
    assert "A6" in {c.id for c in run_qa(registry, content, docx, pdf).checks if not c.ok}
    assert run_qa(registry, content, docx, pdf, allow_pending=True).status == "passed"
