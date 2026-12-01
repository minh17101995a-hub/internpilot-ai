"""Owner-confirmed skills evidence (report 55, finding 2): a dated owner statement that can back skills blocks only,
a composed block approved only by the owner's approval of its exact lines, and the deterministic composer.
Fictional candidate (the synthetic registry); the owner statement below is synthetic wording.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest

from internpilot.cli.compose_skill_blocks import main as compose_main
from internpilot.cv.compose import DEFAULT_WORDING, OFFICE_TAG, compose_office_blocks
from internpilot.cv.registry import (
    EvidenceRegistry,
    RegistryError,
    load_registry,
    skill_lines_sha256,
)
from internpilot.cv.tailor import build_content, plan_cv
from internpilot.pipeline.run import _tool_terms
from internpilot.screening.requirements import SkillNeed

SYNTHETIC_REGISTRY_FINGERPRINT = "e076b2e5e1d86b25a374f1fd67604ff5649fa6d869e1aa7d24630ca1eb4680c9"   # before this change
OWNER_SOURCE = {"id": "OC1", "label": "owner statement", "kind": "owner_confirmed", "dated": "2026-11-26",
                "statement": "I confirm that I am proficient in Microsoft Office; my Excel level stays intermediate."}
OFFICE_LINE = ("Dashboards and KPI reporting; structured experimentation and A/B testing; "
               "Microsoft Office; Microsoft Excel (Intermediate).")


def _load(tmp_path: Path, data: dict[str, Any]) -> EvidenceRegistry:
    p = tmp_path / "r.json"
    p.write_text(json.dumps(data), encoding="utf-8")
    return load_registry(p)


def _with_source(raw: dict[str, Any]) -> dict[str, Any]:
    data = copy.deepcopy(raw)
    data["sources"].append(dict(OWNER_SOURCE))
    return data


def _with_composed(raw: dict[str, Any], tmp_path: Path, *, approve: bool) -> dict[str, Any]:
    data = _with_source(raw)
    made, _ = compose_office_blocks(_load(tmp_path, data), "OC1")
    block = next(c for c in made if c.base_id == "K-PROD").as_registry_entry()
    if approve:
        block["status"] = "approved"
        block["approval"] = {"owner": "owner", "approved_on": "2026-11-26", "lines_sha256": skill_lines_sha256(block["lines"])}
    data["skill_blocks"].append(block)
    return data


def test_old_registries_keep_their_fingerprint(registry: EvidenceRegistry) -> None:
    assert registry.sha256() == SYNTHETIC_REGISTRY_FINGERPRINT


def test_an_owner_confirmed_source_is_a_quoted_statement_not_a_file(raw_registry, tmp_path) -> None:
    assert _load(tmp_path, _with_source(raw_registry)).sources[-1].kind == "owner_confirmed"
    for bad in ({"statement": None}, {"statement": "yes"}, {"pdf_sha256": "a" * 64}):
        data = copy.deepcopy(raw_registry)
        data["sources"].append({**OWNER_SOURCE, **bad})
        with pytest.raises(RegistryError):
            _load(tmp_path, data)
    data = copy.deepcopy(raw_registry)
    data["sources"][0]["statement"] = "a statement on a CV source is not allowed"
    with pytest.raises(RegistryError, match="only an owner-confirmed source carries a statement"):
        _load(tmp_path, data)


@pytest.mark.parametrize("section", ["statements", "summaries"])
def test_an_owner_confirmed_source_never_backs_statements_or_summaries(raw_registry, tmp_path, section: str) -> None:
    data = _with_source(raw_registry)
    data[section][0]["sources"] = [*data[section][0]["sources"], "OC1"]
    with pytest.raises(RegistryError, match="can back a skills block only"):
        _load(tmp_path, data)


def test_a_composed_block_is_approved_only_with_the_owners_approval_of_its_exact_lines(raw_registry, tmp_path) -> None:
    pending = _with_composed(raw_registry, tmp_path, approve=False)
    assert next(b for b in _load(tmp_path, pending).skill_blocks if b.id == "K-PROD+office").status == "pending_review"
    no_approval = copy.deepcopy(pending)
    no_approval["skill_blocks"][-1]["status"] = "approved"
    with pytest.raises(RegistryError, match="approved only with the owner's approval of its lines"):
        _load(tmp_path, no_approval)
    approved = _with_composed(raw_registry, tmp_path, approve=True)
    assert next(b for b in _load(tmp_path, approved).skill_blocks if b.id == "K-PROD+office").status == "approved"
    edited = copy.deepcopy(approved)
    edited["skill_blocks"][-1]["lines"][0][1] += " Extra words."
    with pytest.raises(RegistryError, match="approval names other lines"):
        _load(tmp_path, edited)


@pytest.mark.parametrize("words", ["Microsoft Office; Excel (Advanced)", "Microsoft Office; Excel with VBA",
                                   "Microsoft Office; Excel macros", "Microsoft Office; advanced Excel"])
def test_owner_confirmed_blocks_never_infer_vba_macros_or_advanced_excel(raw_registry, tmp_path, words: str) -> None:
    data = _with_composed(raw_registry, tmp_path, approve=False)
    data["skill_blocks"][-1]["lines"][1][1] = words
    with pytest.raises(RegistryError, match="VBA, macros or advanced Excel"):
        _load(tmp_path, data)


def test_an_approval_record_needs_an_owner_confirmed_source(raw_registry, tmp_path) -> None:
    data = copy.deepcopy(raw_registry)
    lines = data["skill_blocks"][0]["lines"]
    data["skill_blocks"][0]["approval"] = {"owner": "owner", "approved_on": "2026-11-26", "lines_sha256": skill_lines_sha256(lines)}
    with pytest.raises(RegistryError, match="approval record is used only with an owner-confirmed source"):
        _load(tmp_path, data)


def test_the_composer_is_deterministic_and_replaces_only_the_excel_mention(raw_registry, tmp_path) -> None:
    reg = _load(tmp_path, _with_source(raw_registry))
    first, second = compose_office_blocks(reg, "OC1"), compose_office_blocks(reg, "OC1")
    assert first == second
    made, skipped = first
    assert [c.id for c in made] == ["K-PROD+office", "K-GROW+office"] and skipped == ()     # the pending block is not a base
    base = reg.skill_blocks[0]
    prod = made[0]
    assert prod.lines[1] == ("Analytics", OFFICE_LINE)
    assert [x for i, x in enumerate(prod.lines) if i != 1] == [x for i, x in enumerate(base.lines) if i != 1]
    assert prod.tags == (*base.tags, OFFICE_TAG) and prod.sources == (*base.sources, "OC1")
    assert prod.lines_sha256 == skill_lines_sha256(prod.lines) and prod.as_registry_entry()["status"] == "pending_review"
    text = " ".join(t for _, t in prod.lines)
    assert text.count("Excel") == 1 and "Microsoft Excel (Intermediate)" in text                 # Excel stays intermediate
    assert DEFAULT_WORDING == "Microsoft Office; Microsoft Excel (Intermediate)"


def test_the_composer_skips_blocks_it_must_not_compose(raw_registry, tmp_path) -> None:
    data = _with_source(raw_registry)
    data["skill_blocks"][1]["lines"][1][1] = "Dashboards; Excel (Intermediate); Microsoft Office."
    data["skill_blocks"].append({"id": "K-NOEXCEL", "tags": ["product"], "sources": ["S1"], "status": "approved",
                                 "lines": [["Tools", "Figma; Jira."], ["Languages", "English (professional)."]]})
    data["skill_blocks"].append({"id": "K-VBA", "tags": ["analytics"], "sources": ["S1"], "status": "approved",
                                 "lines": [["Tools", "Excel (Intermediate); VBA."], ["Languages", "English (professional)."]]})
    made, skipped = compose_office_blocks(_load(tmp_path, data), "OC1")
    assert [c.id for c in made] == ["K-PROD+office"]
    assert {(s.base_id, s.reason) for s in skipped} == {
        ("K-GROW", "already states Microsoft Office"), ("K-NOEXCEL", "no Excel mention to replace"),
        ("K-VBA", "mentions VBA, macros or advanced Excel; not composed")}
    taken = _with_composed(raw_registry, tmp_path, approve=False)
    made, skipped = compose_office_blocks(_load(tmp_path, taken), "OC1")
    assert ("K-PROD", "K-PROD+office is already in the registry") in {(s.base_id, s.reason) for s in skipped}


def test_the_composer_refuses_a_cv_source_or_inferring_wording(raw_registry, tmp_path) -> None:
    reg = _load(tmp_path, _with_source(raw_registry))
    with pytest.raises(ValueError, match="not an owner-confirmed source"):
        compose_office_blocks(reg, "S1")
    for words in ("Microsoft Office; Excel (Advanced)", "Excel (Intermediate)", "Microsoft Office; VBA", " "):
        with pytest.raises(ValueError):
            compose_office_blocks(reg, "OC1", words)


def test_the_tailor_uses_an_approved_composed_block_only_where_the_posting_asks_for_the_tool(raw_registry, tmp_path, target) -> None:
    approved = _load(tmp_path, _with_composed(raw_registry, tmp_path, approve=True))
    asks = target("product", product=3, requirements=2, testing=2, analytics=1, **{OFFICE_TAG: 1.0})
    plan = plan_cv(approved, asks)
    assert plan.skill_block_id == "K-PROD+office"
    block = next(b for b in approved.skill_blocks if b.id == plan.skill_block_id)
    got = tuple(tuple(x) for x in build_content(approved, plan)["skills"])
    assert got == tuple(block.lines) and block.status == "approved"          # what QA check A9 requires
    assert plan_cv(approved, target("product")).skill_block_id == "K-PROD"   # no asked tool: the original block
    pending = _load(tmp_path, _with_composed(raw_registry, tmp_path, approve=False))
    assert plan_cv(pending, asks).skill_block_id == "K-PROD"                  # pending blocks are never used automatically


def test_tool_terms_name_only_verified_tools_the_posting_asks_for() -> None:
    needs = (SkillNeed("Microsoft Office", "mandatory", True, False, "x"), SkillNeed("Excel", "expected", True, False, "x"),
             SkillNeed("SQL", "mandatory", False, True, "x"), SkillNeed("Tableau", "preferred", True, False, "x"))
    assert _tool_terms(needs) == {"tool:Excel": 1.0, "tool:Microsoft Office": 1.0}


def test_the_cli_prints_candidates_and_writes_nothing(raw_registry, tmp_path, capsys, monkeypatch) -> None:
    private = tmp_path / "private" / "internpilot2"
    private.mkdir(parents=True)
    reg = private / "evidence_registry.json"
    reg.write_text(json.dumps(_with_source(raw_registry)), encoding="utf-8")
    before = sorted((p.name, p.stat().st_mtime_ns) for p in tmp_path.rglob("*"))
    monkeypatch.chdir(tmp_path)
    assert compose_main(["--registry", "private/internpilot2/evidence_registry.json", "--source-id", "OC1"], root=tmp_path) == 0
    out = json.loads(capsys.readouterr().out)
    assert [c["block"]["id"] for c in out["candidates"]] == ["K-PROD+office", "K-GROW+office"]
    assert all(c["approval_template"]["lines_sha256"] == c["lines_sha256"] for c in out["candidates"])
    assert sorted((p.name, p.stat().st_mtime_ns) for p in tmp_path.rglob("*")) == before
    outside = tmp_path / "elsewhere.json"
    outside.write_text("{}", encoding="utf-8")
    assert compose_main(["--registry", str(outside), "--source-id", "OC1"], root=tmp_path) == 2
    assert capsys.readouterr().out.startswith("REFUSED")


def test_the_composer_cli_takes_the_repository_from_root(raw_registry, tmp_path, capsys) -> None:
    private = tmp_path / "private" / "internpilot2"
    private.mkdir(parents=True)
    reg = private / "evidence_registry.json"
    reg.write_text(json.dumps(_with_source(raw_registry)), encoding="utf-8")
    assert compose_main(["--registry", str(reg), "--source-id", "OC1"]) == 2        # not this checkout's private/
    capsys.readouterr()
    assert compose_main(["--registry", str(reg), "--source-id", "OC1", "--root", str(tmp_path)]) == 0
    assert json.loads(capsys.readouterr().out)["candidates"]
