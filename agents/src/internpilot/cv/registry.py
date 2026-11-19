"""The candidate evidence registry: the only source of CV content.

The registry is private data (it lives under the git-ignored `private/` tree or in private storage, never in git). It
is a versioned library of building blocks. Each block names the CVs it appears in (`sources`) and is `approved` only
when one of them was approved or submitted by the owner; blocks seen only in prepared CVs stay `pending_review` and
are not used unless the owner asks for them. Loading validates the whole file; a registry that does not validate
is not used.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

SCHEMA_VERSION = "1.0"
Status = Literal["approved", "pending_review"]
SourceKind = Literal["owner_submitted", "owner_approved", "prepared"]


class RegistryError(Exception):
    """The registry is missing, malformed or internally inconsistent."""


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Header(_Model):
    name: str = Field(min_length=1)
    contact: str = Field(min_length=1)
    availability: str = Field(min_length=1)


class Education(_Model):
    org: str
    detail: str = ""
    line: str
    dates: str


class Role(_Model):
    key: str
    title: str
    dates: str


class Employer(_Model):
    key: str
    org: str
    detail: str = ""
    detail_alternatives: tuple[str, ...] = ()
    dates: str
    roles: tuple[Role, ...] = Field(min_length=1)


class Project(_Model):
    key: str
    org: str
    detail: str = ""
    dates: str


class _Entry(_Model):
    """A reusable block. `sources` are the CVs it appears in; it is approved when one of them is owner-approved."""

    id: str
    tags: tuple[str, ...] = ()
    sources: tuple[str, ...] = Field(min_length=1)
    status: Status = "pending_review"


class Statement(_Entry):
    """One bullet. `atoms` are the underlying facts it states; variants of a bullet share atoms."""

    owner: str
    text: str = Field(min_length=10)
    atoms: tuple[str, ...] = Field(min_length=1)
    evidence_fact_ids: tuple[str, ...] = ()


class SkillBlock(_Entry):
    """The skills section of one CV: lines that were written and reviewed together. The last line is Languages."""

    lines: tuple[tuple[str, str], ...] = Field(min_length=2)


class Summary(_Entry):
    text: str = Field(min_length=40)


class SourceCv(_Model):
    """A CV that entries were taken from. Only `owner_submitted` and `owner_approved` sources make an entry approved;
    a `prepared` CV has been delivered for review and proves nothing about approval or submission."""

    id: str
    label: str
    kind: SourceKind
    dated: str
    pdf_sha256: str | None = None
    docx_sha256: str | None = None


class Constraints(_Model):
    forbidden_patterns: tuple[str, ...] = ()
    present_allowed_on: tuple[str, ...] = ()
    project_headings: dict[str, str] = Field(default_factory=dict)
    default_project_heading: str = "SELECTED PROJECTS"
    projects_first_families: tuple[str, ...] = ("product", "analytics_ai")
    languages_label: str = "Languages"


class EvidenceRegistry(_Model):
    schema_version: Literal["1.0"]
    registry_version: str = Field(min_length=1)
    notes: tuple[str, ...] = ()
    header: Header
    education: tuple[Education, ...] = Field(min_length=1)
    employers: tuple[Employer, ...] = Field(min_length=1)
    projects: tuple[Project, ...] = ()
    statements: tuple[Statement, ...] = Field(min_length=1)
    layouts: dict[str, tuple[tuple[str, ...], ...]]
    skill_blocks: tuple[SkillBlock, ...] = Field(min_length=1)
    summaries: tuple[Summary, ...] = Field(min_length=1)
    sources: tuple[SourceCv, ...] = Field(min_length=1)
    constraints: Constraints = Constraints()

    @model_validator(mode="after")
    def _consistent(self) -> EvidenceRegistry:
        errors: list[str] = []
        owners = [r.key for e in self.employers for r in e.roles] + [p.key for p in self.projects]
        for name, ids in (("owner key", owners), ("statement id", [s.id for s in self.statements]),
                          ("skill block id", [s.id for s in self.skill_blocks]), ("summary id", [s.id for s in self.summaries]),
                          ("source id", [a.id for a in self.sources])):
            dup = sorted({i for i in ids if ids.count(i) > 1})
            if dup:
                errors.append(f"duplicate {name}: {', '.join(dup)}")
        kinds = {a.id: a.kind for a in self.sources}
        by_id = {s.id: s for s in self.statements}
        for s in self.statements:
            if s.owner not in owners:
                errors.append(f"statement {s.id}: unknown owner {s.owner}")
        entries: list[tuple[str, _Entry]] = [("statement", s) for s in self.statements]
        entries += [("skill block", b) for b in self.skill_blocks] + [("summary", m) for m in self.summaries]
        for kind, e in entries:
            missing = [a for a in e.sources if a not in kinds]
            if missing:
                errors.append(f"{kind} {e.id}: unknown source {', '.join(missing)}")
                continue
            backed = any(kinds[a] in ("owner_submitted", "owner_approved") for a in e.sources)
            if e.status == "approved" and not backed:
                errors.append(f"{kind} {e.id}: marked approved but appears only in prepared CVs")
        for b in self.skill_blocks:
            if b.lines[-1][0] != self.constraints.languages_label:
                errors.append(f"skill block {b.id}: the last line must be the {self.constraints.languages_label} line")
        for owner in owners:
            alts = self.layouts.get(owner)
            if not alts:
                errors.append(f"owner {owner}: no layout")
                continue
            atom_sets = []
            for alt in alts:
                unknown = [i for i in alt if i not in by_id or by_id[i].owner != owner]
                if unknown:
                    errors.append(f"layout {owner}: statements not owned by it: {', '.join(unknown)}")
                    continue
                atoms = [a for i in alt for a in by_id[i].atoms]
                if len(atoms) != len(set(atoms)):
                    errors.append(f"layout {owner} {list(alt)}: an achievement is stated twice")
                atom_sets.append(frozenset(atoms))
            if len(set(atom_sets)) > 1:
                errors.append(f"owner {owner}: its layouts do not state the same achievements")
            if not any(all(i in by_id and by_id[i].status == "approved" for i in alt) for alt in alts):
                errors.append(f"owner {owner}: no layout made only of approved statements")
        for extra in sorted(set(self.layouts) - set(owners)):
            errors.append(f"layout for unknown owner {extra}")
        if not any(b.status == "approved" for b in self.skill_blocks):
            errors.append("no approved skills block")
        if not any(m.status == "approved" for m in self.summaries):
            errors.append("no approved summary")
        for p in self.constraints.forbidden_patterns:
            try:
                re.compile(p)
            except re.error as e:
                errors.append(f"forbidden pattern {p!r}: {e}")
        for k in self.constraints.present_allowed_on:
            if k not in owners and k not in {e.key for e in self.employers}:
                errors.append(f"present_allowed_on: unknown key {k}")
        if errors:
            raise ValueError("; ".join(errors))
        return self

    # ---- lookups -------------------------------------------------------------------------------------------------
    def statement(self, sid: str) -> Statement:
        for s in self.statements:
            if s.id == sid:
                return s
        raise KeyError(sid)

    def owner_keys(self) -> tuple[str, ...]:
        return tuple(r.key for e in self.employers for r in e.roles) + tuple(p.key for p in self.projects)

    def sha256(self) -> str:
        """Version fingerprint of the whole registry (canonical JSON)."""
        body = json.dumps(self.model_dump(mode="json"), sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        return hashlib.sha256(body.encode()).hexdigest()

    def numeric_tokens(self) -> frozenset[str]:
        """Every token containing a digit in approved content. A generated CV may not contain any other number."""
        texts = [self.header.contact, self.header.availability]
        texts += [f"{e.line} {e.dates}" for e in self.education]
        texts += [f"{e.org}{e.detail} {e.dates} " + " ".join(f"{r.title} {r.dates}" for r in e.roles) for e in self.employers]
        texts += [f"{p.org}{p.detail} {p.dates}" for p in self.projects]
        texts += [s.text for s in self.statements] + [s.text for s in self.summaries]
        texts += [f"{label} {text}" for b in self.skill_blocks for label, text in b.lines]
        return frozenset(numeric_tokens(" ".join(texts)))


def numeric_tokens(text: str) -> set[str]:
    return {t.strip(".,;:()[]") for t in re.findall(r"\S*\d\S*", text)}


def load_registry(path: str | Path) -> EvidenceRegistry:
    p = Path(path)
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError as e:
        raise RegistryError(f"evidence registry not found: {p.name}") from e
    except json.JSONDecodeError as e:
        raise RegistryError(f"evidence registry is not valid JSON: {e.msg}") from e
    try:
        return EvidenceRegistry.model_validate(data)
    except ValidationError as e:
        # never echo registry content (private); report locations and messages only
        problems = "; ".join(f"{'/'.join(str(x) for x in err['loc']) or '$'}: {err['msg']}" for err in e.errors()[:12])
        raise RegistryError(f"evidence registry failed validation: {problems}") from None
