"""Tailor one CV package: plan -> DOCX -> PDF -> fit to one page -> QA -> versioned record.

Never overwrites a file: each call writes `<stub>_v<version>.docx/.pdf` and refuses if either exists, so an approved
or earlier version always survives and a change always produces a new version. The page-fit loop is bounded by the
number of layout steps the registry offers; there is no open-ended retry.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import tempfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import pdfplumber

from internpilot.cv.qa import MIN_MARGIN_PT, QaReport, Selection, run_qa
from internpilot.cv.registry import EvidenceRegistry
from internpilot.cv.render import (
    TEMPLATE_ID,
    RenderError,
    build_docx,
    convert_pdf,
    file_sha256,
    template_sha256,
)
from internpilot.cv.tailor import (
    CvPlan,
    JobTarget,
    PlanOverrides,
    build_content,
    core_atoms,
    plan_cv,
    positioning_of,
)

GENERATOR_VERSION = "cv-engine-1.1.0"      # 1.1: career positioning, core and optional achievements (report 55, s. 29)
SCHEMA_VERSION = "2.1"


@dataclass(frozen=True)
class CvPackage:
    job_key: str
    version: int
    docx_path: Path
    pdf_path: Path
    template_id: str
    template_sha256: str
    registry_version: str
    registry_sha256: str
    jd_snapshot_sha256: str
    cv_sha256: str
    docx_sha256: str
    plan: CvPlan
    bullets: tuple[dict[str, Any], ...]
    qa: QaReport
    fit_attempts: int
    created_at: str
    positioning: dict[str, Any] | None = None

    @property
    def notify_allowed(self) -> bool:
        """A CV-ready alert may be sent only for a package that passed QA."""
        return self.qa.status == "passed"

    def as_dict(self) -> dict[str, Any]:
        """Private record (contains CV text): store in private storage only, never in git or logs."""
        return {
            "schema_version": SCHEMA_VERSION, "generator_version": GENERATOR_VERSION, "job_key": self.job_key,
            "version": self.version, "template_id": self.template_id, "template_sha256": self.template_sha256,
            "registry_version": self.registry_version, "registry_sha256": self.registry_sha256,
            "jd_snapshot_sha256": self.jd_snapshot_sha256, "cv_sha256": self.cv_sha256, "docx_sha256": self.docx_sha256,
            "pdf_file": self.pdf_path.name, "docx_file": self.docx_path.name,
            "plan": {"order": list(self.plan.order), "projects_heading": self.plan.projects_heading,
                     "project_order": list(self.plan.project_order), "layouts": {k: list(v) for k, v in self.plan.layouts.items()},
                     "skill_block_id": self.plan.skill_block_id, "summary_id": self.plan.summary_id,
                     "employer_details": dict(self.plan.employer_details), "pending_items": list(self.plan.pending_items),
                     "compact_level": self.plan.compact_level, "trace": list(self.plan.trace),
                     "career": self.plan.career, "jd_top_tags": list(self.plan.jd_top_tags),
                     "core": {k: list(v) for k, v in self.plan.core.items()},
                     "omissions": [o.as_dict() for o in self.plan.omissions],
                     "owner_relevance": dict(self.plan.owner_relevance), "words": self.plan.words},
            "positioning": self.positioning,
            "bullets": list(self.bullets), "qa_status": self.qa.status, "qa_errors": list(self.qa.errors),
            "qa_report": self.qa.as_dict(), "qa_report_sha256": self.qa.sha256(), "fit_attempts": self.fit_attempts,
            "notify_allowed": self.notify_allowed, "created_at": self.created_at,
        }


def cv_content_sha256(registry: EvidenceRegistry, target: JobTarget, overrides: PlanOverrides | None = None,
                      include_pending: bool = False) -> str:
    """Fingerprint of what a CV for `target` would say, without rendering: the template and the designed content of the
    base plan (the statements, skills block, summary and headings it selects, with their exact text). Two CVs with the
    same fingerprint state the same evidence, so a new version is made only when this changes (report 55)."""
    plan = plan_cv(registry, target, 0, overrides, include_pending)
    body = {"template_id": TEMPLATE_ID, "template_sha256": template_sha256(), "content": build_content(registry, plan)}
    return hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False, default=str,
                                     separators=(",", ":")).encode()).hexdigest()


def _fits_one_page(pdf: Path) -> bool:
    with pdfplumber.open(pdf) as doc:
        if len(doc.pages) != 1:
            return False
        page = doc.pages[0]
        chars = [c for c in page.chars if c["text"].strip()]
        return bool(chars) and float(page.height) - max(c["bottom"] for c in chars) >= MIN_MARGIN_PT


def tailor_cv(registry: EvidenceRegistry, target: JobTarget, out_dir: Path, file_stub: str, version: int,
              now: datetime, overrides: PlanOverrides | None = None, include_pending: bool = False) -> CvPackage:
    """Build version `version` of the CV for `target`. Raises RenderError when a tool is missing or a file exists.

    `include_pending` lets an owner-requested build use entries that are still pending review; the automatic pipeline
    never sets it, and QA fails any package that contains a pending entry without it."""
    if version < 1:
        raise ValueError("version starts at 1")
    if now.tzinfo is None:
        raise ValueError("pass a timezone-aware time")
    docx_final = out_dir / f"{file_stub}_v{version}.docx"
    pdf_final = docx_final.with_suffix(".pdf")
    for f in (docx_final, pdf_final):
        if f.exists():
            raise RenderError("WOULD_OVERWRITE", f"{f.name} already exists; choose the next version number")
    plan = plan_cv(registry, target, 0, overrides, include_pending)
    attempts = 0
    with tempfile.TemporaryDirectory(prefix="ipcv_fit_") as tmp:
        work = Path(tmp)
        chosen: tuple[CvPlan, dict[str, Any], Path, Path] | None = None
        last: tuple[CvPlan, dict[str, Any], Path, Path] | None = None
        for level in range(plan.max_compact_level + 1):
            p = plan_cv(registry, target, level, overrides, include_pending)
            content = build_content(registry, p)
            docx = work / f"fit_{level}.docx"
            build_docx(content, docx)
            pdf = convert_pdf(docx)
            attempts += 1
            last = (p, content, docx, pdf)
            if _fits_one_page(pdf):
                chosen = last
                break
        assert last is not None
        plan, content, docx, pdf = chosen or last
        out_dir.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(docx, docx_final)
        shutil.copyfile(pdf, pdf_final)
    # A7 checks the document against the core set recomputed here, not against the plan's own view of it
    selection = Selection(core_atoms(registry, target, include_pending), plan.omissions)
    qa = run_qa(registry, content, docx_final, pdf_final, target.employer, allow_pending=include_pending,
                selection=selection)
    bullets = tuple({"owner": owner, "statement_id": sid, "text": registry.statement(sid).text,
                     "status": registry.statement(sid).status, "sources": list(registry.statement(sid).sources),
                     "evidence_fact_ids": list(registry.statement(sid).evidence_fact_ids)}
                    for owner, ids in plan.layouts.items() for sid in ids)
    return CvPackage(target.job_key, version, docx_final, pdf_final, TEMPLATE_ID, template_sha256(),
                     registry.registry_version, registry.sha256(), target.jd_snapshot_sha256, file_sha256(pdf_final),
                     file_sha256(docx_final), plan, bullets, qa, attempts, now.isoformat(),
                     positioning_of(target).as_dict())
