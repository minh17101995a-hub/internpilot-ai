"""The owner's exact-text approval of summaries and statements (report 55, section 29). Fictional registry only.

A drafted text cites a `draft` source, starts pending, needs traceable facts and becomes approved only with an approval
naming the SHA-256 of its exact text. The same record can approve a pending summary seen only in prepared CVs.
Registries written before these fields existed keep their fingerprint.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest

from internpilot.cli.pending_text import main as pending_main
from internpilot.cv.drafts import DraftError, add_draft, approve_text
from internpilot.cv.registry import EvidenceRegistry, RegistryError, load_registry, text_sha256
from internpilot.cv.tailor import plan_cv

SYNTHETIC_REGISTRY_FINGERPRINT = "e076b2e5e1d86b25a374f1fd67604ff5649fa6d869e1aa7d24630ca1eb4680c9"
DRAFT_TEXT = "Owned the requirements backlog for a workflow prototype and reviewed every release against it"
SOURCE = {"id": "D1", "label": "Drafted for the owner's exact-text approval (synthetic)", "dated": "2026-11-27"}


def _load(tmp_path: Path, data: dict[str, Any], name: str = "r.json") -> EvidenceRegistry:
    p = tmp_path / name
    p.write_text(json.dumps(data), encoding="utf-8")
    return load_registry(p)


def _drafted(raw: dict[str, Any]) -> dict[str, Any]:
    return add_draft(raw, kind="statement", entry_id="X3", text=DRAFT_TEXT, source=SOURCE, owner="P1", atoms=("x3",),
                     tags=("requirements",), evidence_note="synthetic project log, entry 4")


def test_old_registries_keep_their_fingerprint(registry: EvidenceRegistry) -> None:
    assert registry.sha256() == SYNTHETIC_REGISTRY_FINGERPRINT


def test_a_draft_loads_as_pending_and_is_never_used(raw_registry: dict[str, Any], tmp_path: Path, target: Any) -> None:
    data = _drafted(raw_registry)
    assert raw_registry["statements"][-1]["id"] != "X3"                    # the input is untouched
    reg = _load(tmp_path, data)
    x3 = reg.statement("X3")
    assert x3.status == "pending_review" and x3.approval is None and x3.evidence_note
    assert not any("X3" in alt for alt in reg.layouts["P1"])               # not placed while pending
    used = {i for ids in plan_cv(reg, target()).layouts.values() for i in ids}
    assert "X3" not in used


@pytest.mark.parametrize(("mutate", "expect"), [
    (lambda d: d["statements"][-1].pop("evidence_note"), "needs traceable facts"),
    (lambda d: d["sources"][-1].update(pdf_sha256="c" * 64), "a draft source marks drafted text, not a file"),
    (lambda d: d["skill_blocks"][0]["sources"].append("D1"), "a draft source can back a summary or a statement only"),
    (lambda d: d["statements"][-1].update(status="approved"), "approved only with the owner's approval of its exact text"),
    (lambda d: d["statements"][-1].update(status="approved", approval={"owner": "owner", "approved_on": "2026-11-27",
                                                                       "text_sha256": "0" * 64}),
     "the approval names another text"),
])
def test_a_draft_or_approval_that_breaks_the_rules_is_refused(raw_registry: dict[str, Any], tmp_path: Path, mutate: Any,
                                                              expect: str) -> None:
    data = _drafted(raw_registry)
    mutate(data)
    with pytest.raises(RegistryError, match=expect):
        _load(tmp_path, data)


def test_an_exact_text_approval_needs_traceable_facts(raw_registry: dict[str, Any], tmp_path: Path) -> None:
    data = copy.deepcopy(raw_registry)
    draft = next(m for m in data["summaries"] if m["id"] == "S-DRAFT")
    draft.update(status="approved", approval={"owner": "owner", "approved_on": "2026-11-27",
                                              "text_sha256": text_sha256(draft["text"])})
    with pytest.raises(RegistryError, match="needs traceable facts"):
        _load(tmp_path, data)
    draft["evidence_note"] = "synthetic approved CV S1, summary paragraph"
    reg = _load(tmp_path, data)
    assert next(m for m in reg.summaries if m.id == "S-DRAFT").status == "approved"


def test_approval_needs_the_exact_sha_and_places_a_statement_only_when_asked(raw_registry: dict[str, Any], tmp_path: Path) -> None:
    data = _drafted(raw_registry)
    with pytest.raises(DraftError, match="not the SHA-256"):
        approve_text(data, kind="statement", entry_id="X3", owner_name="owner", approved_on="2026-11-27",
                     expect_text_sha256=text_sha256(DRAFT_TEXT + "."))
    sha = text_sha256(DRAFT_TEXT)
    unplaced = _load(tmp_path, approve_text(data, kind="statement", entry_id="X3", owner_name="owner",
                                            approved_on="2026-11-27", expect_text_sha256=sha))
    assert unplaced.statement("X3").status == "approved" and not any("X3" in a for a in unplaced.layouts["P1"])
    placed = _load(tmp_path, approve_text(data, kind="statement", entry_id="X3", owner_name="owner",
                                          approved_on="2026-11-27", expect_text_sha256=sha, placement="append"))
    assert all("X3" in alt for alt in placed.layouts["P1"])                # a new achievement, in every layout
    assert placed.statement("X3").approval is not None and placed.sha256() != unplaced.sha256()


def test_a_variant_is_placed_as_an_alternative_wording(raw_registry: dict[str, Any], tmp_path: Path) -> None:
    data = add_draft(raw_registry, kind="statement", entry_id="X1v", source=SOURCE, owner="P1", atoms=("x1",),
                     text="Wrote the requirements and acceptance criteria for a workflow prototype built with AI help",
                     evidence_fact_ids=("F-X1",))
    sha = text_sha256(data["statements"][-1]["text"])
    with pytest.raises(DraftError, match="restates recorded achievements"):
        approve_text(data, kind="statement", entry_id="X1v", owner_name="o", approved_on="2026-11-27",
                     expect_text_sha256=sha, placement="append")
    reg = _load(tmp_path, approve_text(data, kind="statement", entry_id="X1v", owner_name="o", approved_on="2026-11-27",
                                       expect_text_sha256=sha, placement="variant-of:X1"))
    assert ("X1v", "X2") in reg.layouts["P1"] and ("X1", "X2") in reg.layouts["P1"]
    with pytest.raises(DraftError, match="variant states exactly"):
        approve_text(data, kind="statement", entry_id="X1v", owner_name="o", approved_on="2026-11-27",
                     expect_text_sha256=sha, placement="variant-of:X2")


def test_a_draft_without_facts_or_with_a_taken_id_is_refused(raw_registry: dict[str, Any]) -> None:
    with pytest.raises(DraftError, match="traceable facts"):
        add_draft(raw_registry, kind="summary", entry_id="S-NEW", text="x" * 50, source=SOURCE)
    with pytest.raises(DraftError, match="already taken"):
        add_draft(raw_registry, kind="summary", entry_id="S-PROD", text="x" * 50, source=SOURCE, evidence_note="n")


# ---- the CLI ------------------------------------------------------------------------------------------------------
@pytest.fixture
def repo(tmp_path: Path, raw_registry: dict[str, Any]) -> Path:
    priv = tmp_path / "private" / "internpilot2"
    priv.mkdir(parents=True)
    (priv / "evidence_registry.json").write_text(json.dumps(raw_registry), encoding="utf-8")
    (priv / "draft_x3.txt").write_text(DRAFT_TEXT + "\n", encoding="utf-8")
    return tmp_path


def _draft_args(repo: Path) -> list[str]:
    priv = repo / "private" / "internpilot2"
    return ["draft", "--registry", str(priv / "evidence_registry.json"), "--kind", "statement", "--id", "X3",
            "--owner", "P1", "--atoms", "x3", "--text-file", str(priv / "draft_x3.txt"), "--evidence-note", "log 4",
            "--source-id", "D1", "--source-dated", "2026-11-27"]


def test_the_cli_prints_a_draft_without_its_text_and_writes_only_a_new_file(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    priv = repo / "private" / "internpilot2"
    before = (priv / "evidence_registry.json").read_bytes()
    assert pending_main(_draft_args(repo), root=repo) == 0
    out = capsys.readouterr().out
    assert DRAFT_TEXT not in out and text_sha256(DRAFT_TEXT) in out and "not written" in out
    new = priv / "evidence_registry.v2.json"
    args = [*_draft_args(repo), "--write", "--out", str(new), "--registry-version", "synthetic-2"]
    assert pending_main(args, root=repo) == 0
    assert (priv / "evidence_registry.json").read_bytes() == before         # the input is never changed
    reg = load_registry(new)
    assert reg.registry_version == "synthetic-2" and reg.statement("X3").status == "pending_review"
    capsys.readouterr()
    assert pending_main(args, root=repo) == 2                               # never overwrites
    assert "already exists" in capsys.readouterr().out


def test_the_cli_approves_only_the_exact_text(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    priv = repo / "private" / "internpilot2"
    v2 = priv / "evidence_registry.v2.json"
    assert pending_main([*_draft_args(repo), "--write", "--out", str(v2), "--registry-version", "synthetic-2"], root=repo) == 0
    base = ["approve", "--registry", str(v2), "--kind", "statement", "--id", "X3", "--owner-name", "owner",
            "--approved-on", "2026-11-27", "--place", "append"]
    capsys.readouterr()
    assert pending_main([*base, "--expect-text-sha", "f" * 64], root=repo) == 2
    assert "nothing approved" in capsys.readouterr().out
    v3 = priv / "evidence_registry.v3.json"
    assert pending_main([*base, "--expect-text-sha", text_sha256(DRAFT_TEXT), "--write", "--out", str(v3),
                         "--registry-version", "synthetic-3"], root=repo) == 0
    reg = load_registry(v3)
    assert reg.statement("X3").status == "approved" and all("X3" in alt for alt in reg.layouts["P1"])


def test_the_cli_refuses_files_outside_private(repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    outside = tmp_path / "elsewhere.json"
    outside.write_text("{}", encoding="utf-8")
    args = _draft_args(repo)
    args[args.index("--registry") + 1] = str(outside)
    assert pending_main(args, root=repo) == 2
    assert "REFUSED" in capsys.readouterr().out
