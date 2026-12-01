"""The candidate evidence registry: the only source of CV content.

The registry is private data (it lives under the git-ignored `private/` tree or in private storage, never in git). It
is a versioned library of building blocks. Each block names the CVs it appears in (`sources`) and is `approved` only
when one of them was approved or submitted by the owner; blocks seen only in prepared CVs stay `pending_review` and
are not used unless the owner asks for them. Loading validates the whole file; a registry that does not validate
is not used.

An `owner_confirmed` source is a dated owner statement, quoted, with no file (report 55, finding 2). It can back
skills blocks only, never a statement or a summary, so it can never authorise an achievement, a metric or a
qualification. A skills block that cites it is approved only with an explicit owner approval of its exact lines (the
owner, the date and the SHA-256 of the lines), and it may not mention VBA, macros or advanced Excel.

Summaries and statements have their own exact-text path (report 55, section 29). A text drafted for the owner cites a
`draft` source (no file) and starts `pending_review`. It needs traceable facts: `evidence_fact_ids`, or an
`evidence_note` naming the record it rests on. It becomes approved only with an approval record naming the owner, the
date and the SHA-256 of its exact text; any edit to the text breaks the match. The same record can approve a pending
summary or statement that was seen only in prepared CVs. Nothing approves an entry automatically.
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
SourceKind = Literal["owner_submitted", "owner_approved", "prepared", "owner_confirmed", "draft"]
CV_SOURCES = ("owner_submitted", "owner_approved")          # CVs the owner submitted or approved: they approve entries
# wording an owner-confirmed skills block may never contain: nothing beyond the owner's confirmed words is inferred
NO_INFERENCE = re.compile(r"\bvba\b|\bmacros?\b|\badvanced\s+excel\b|\bexcel\s*\(\s*(?:advanced|expert)", re.IGNORECASE)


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


_DATE = r"^20\d{2}-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$"


class TextApproval(_Model):
    """The owner's explicit approval of a summary's or statement's exact text."""

    owner: str = Field(min_length=1)
    approved_on: str = Field(pattern=_DATE)
    text_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


def text_sha256(text: str) -> str:
    """The fingerprint a text approval names: the exact text, UTF-8, with no normalisation."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class Statement(_Entry):
    """One bullet. `atoms` are the underlying facts it states; variants of a bullet share atoms."""

    owner: str
    text: str = Field(min_length=10)
    atoms: tuple[str, ...] = Field(min_length=1)
    evidence_fact_ids: tuple[str, ...] = ()
    evidence_note: str | None = None
    approval: TextApproval | None = None


class SkillApproval(_Model):
    """The owner's explicit approval of a skills block's exact lines."""

    owner: str = Field(min_length=1)
    approved_on: str = Field(pattern=_DATE)
    lines_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class SkillBlock(_Entry):
    """The skills section of one CV: lines that were written and reviewed together. The last line is Languages."""

    lines: tuple[tuple[str, str], ...] = Field(min_length=2)
    approval: SkillApproval | None = None


def skill_lines_sha256(lines: tuple[tuple[str, str], ...] | list[list[str]]) -> str:
    """The fingerprint an owner approval names: the block's lines, in order, as canonical JSON."""
    body = json.dumps([[str(a), str(b)] for a, b in lines], ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(body.encode()).hexdigest()


class Summary(_Entry):
    text: str = Field(min_length=40)
    evidence_fact_ids: tuple[str, ...] = ()
    evidence_note: str | None = None
    approval: TextApproval | None = None


class SourceCv(_Model):
    """A CV that entries were taken from. Only `owner_submitted` and `owner_approved` sources make an entry approved;
    a `prepared` CV has been delivered for review and proves nothing about approval or submission. An
    `owner_confirmed` source is not a CV: it is the owner's dated statement, quoted in `statement`, with no file. A
    `draft` source is not a CV either: it marks a summary or statement drafted for the owner's exact-text approval."""

    id: str
    label: str
    kind: SourceKind
    dated: str
    pdf_sha256: str | None = None
    docx_sha256: str | None = None
    statement: str | None = None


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
        for a in self.sources:
            if a.kind == "owner_confirmed":
                if not (a.statement and len(a.statement.strip()) >= 10):
                    errors.append(f"source {a.id}: an owner-confirmed source quotes the owner's statement")
                if a.pdf_sha256 or a.docx_sha256:
                    errors.append(f"source {a.id}: an owner-confirmed source is a statement, not a file")
            elif a.statement is not None:
                errors.append(f"source {a.id}: only an owner-confirmed source carries a statement")
            if a.kind == "draft" and (a.pdf_sha256 or a.docx_sha256):
                errors.append(f"source {a.id}: a draft source marks drafted text, not a file")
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
            confirmed = any(kinds[a] == "owner_confirmed" for a in e.sources)
            drafted = any(kinds[a] == "draft" for a in e.sources)
            if confirmed and kind != "skill block":
                errors.append(f"{kind} {e.id}: an owner-confirmed source can back a skills block only")
                continue
            if drafted and kind == "skill block":
                errors.append(f"{kind} {e.id}: a draft source can back a summary or a statement only")
                continue
            if confirmed and isinstance(e, SkillBlock):
                errors += self._confirmed_block_errors(e)
                continue
            approved_text = False
            if isinstance(e, (Statement, Summary)):
                text_errors = self._text_errors(kind, e, drafted)
                errors += text_errors
                approved_text = e.approval is not None and not text_errors
            backed = any(kinds[a] in CV_SOURCES for a in e.sources) or approved_text
            if e.status == "approved" and not backed:
                errors.append(f"{kind} {e.id}: " + ("a drafted entry is approved only with the owner's approval of its "
                                                    "exact text" if drafted else
                                                    "marked approved but appears only in prepared CVs"))
        for b in self.skill_blocks:
            if b.approval is not None and not any(kinds.get(a) == "owner_confirmed" for a in b.sources):
                errors.append(f"skill block {b.id}: an approval record is used only with an owner-confirmed source")
        # owner-confirmed blocks come after every other block: on a tie the planner keeps the earlier, original block,
        # so a posting that does not ask for the confirmed tool keeps the CV it has (report 55)
        confirmed_at = [i for i, b in enumerate(self.skill_blocks) if any(kinds.get(a) == "owner_confirmed" for a in b.sources)]
        plain_at = [i for i, b in enumerate(self.skill_blocks) if i not in confirmed_at]
        if confirmed_at and plain_at and min(confirmed_at) < max(plain_at):
            errors.append("skills blocks citing an owner-confirmed source must come after all other skills blocks")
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

    @staticmethod
    def _text_errors(kind: str, e: Statement | Summary, drafted: bool) -> list[str]:
        """An exact-text approval must name the entry's exact text and rest on traceable facts; so must a draft."""
        out: list[str] = []
        traceable = bool(e.evidence_fact_ids) or bool((e.evidence_note or "").strip())
        if e.approval is not None:
            if e.approval.text_sha256 != text_sha256(e.text):
                out.append(f"{kind} {e.id}: the approval names another text than the entry's")
            if not traceable:
                out.append(f"{kind} {e.id}: an exact-text approval needs traceable facts "
                           "(evidence_fact_ids or an evidence note naming the record)")
        elif drafted and not traceable:
            out.append(f"{kind} {e.id}: a drafted entry needs traceable facts "
                       "(evidence_fact_ids or an evidence note naming the record)")
        return out

    @staticmethod
    def _confirmed_block_errors(b: SkillBlock) -> list[str]:
        out: list[str] = []
        if any(NO_INFERENCE.search(f"{label} {text}") for label, text in b.lines):
            out.append(f"skill block {b.id}: an owner-confirmed block may not mention VBA, macros or advanced Excel")
        if b.approval is not None and b.approval.lines_sha256 != skill_lines_sha256(b.lines):
            out.append(f"skill block {b.id}: the approval names other lines than the block's")
        if b.status == "approved" and b.approval is None:
            out.append(f"skill block {b.id}: an owner-confirmed block is approved only with the owner's approval of its lines")
        return out

    # ---- lookups -------------------------------------------------------------------------------------------------
    def statement(self, sid: str) -> Statement:
        for s in self.statements:
            if s.id == sid:
                return s
        raise KeyError(sid)

    def owner_keys(self) -> tuple[str, ...]:
        return tuple(r.key for e in self.employers for r in e.roles) + tuple(p.key for p in self.projects)

    def sha256(self) -> str:
        """Version fingerprint of the whole registry (canonical JSON). Optional fields that are unset (a source's
        statement, a block's or text's approval, a text's evidence note, a summary's evidence ids) are left out, so
        registries written before they existed keep their fingerprint."""
        data = self.model_dump(mode="json")
        for a in data["sources"]:
            if a.get("statement") is None:
                a.pop("statement", None)
        for b in data["skill_blocks"]:
            if b.get("approval") is None:
                b.pop("approval", None)
        for entry in (*data["statements"], *data["summaries"]):
            for key in ("approval", "evidence_note"):
                if entry.get(key) is None:
                    entry.pop(key, None)
        for m in data["summaries"]:
            if not m.get("evidence_fact_ids"):
                m.pop("evidence_fact_ids", None)
        body = json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        return hashlib.sha256(body.encode()).hexdigest()

    def numeric_tokens(self, include_pending: bool = False) -> frozenset[str]:
        """Every token containing a digit in approved content. A generated CV may not contain any other number.

        Statements, summaries and skills blocks count only when approved, so a pending draft's figures can never pass
        QA check A8. `include_pending` is for a build the owner explicitly allowed to use pending entries."""
        def ok(status: str) -> bool:
            return include_pending or status == "approved"

        texts = [self.header.contact, self.header.availability]
        texts += [f"{e.line} {e.dates}" for e in self.education]
        texts += [f"{e.org}{e.detail} {e.dates} " + " ".join(f"{r.title} {r.dates}" for r in e.roles) for e in self.employers]
        texts += [f"{p.org}{p.detail} {p.dates}" for p in self.projects]
        texts += [s.text for s in self.statements if ok(s.status)] + [s.text for s in self.summaries if ok(s.status)]
        texts += [f"{label} {text}" for b in self.skill_blocks if ok(b.status) for label, text in b.lines]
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
