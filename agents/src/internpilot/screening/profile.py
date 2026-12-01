"""The screening profile: owner-provided constraints and preferences the screening layer compares postings against.

Private data. It lives beside the evidence registry (git-ignored `private/` tree or private storage), never in git.
Every value is something the owner stated; nothing is derived from a CV, an employer name or a university. The
`provenance` map records where each group of values came from, so a reader can tell a document from a statement.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import date
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from internpilot.cv.registry import EvidenceRegistry
from internpilot.screening.language import normalise_languages
from internpilot.screening.relevance import FAMILIES, INDUSTRIES, CandidateEvidence, EvidenceItem
from internpilot.screening.requirements import (
    TECHNICAL,
    CandidateConstraints,
    DegreeLevel,
    Programme,
)


class ProfileError(Exception):
    """The screening profile is missing, malformed or internally inconsistent."""


class InternshipProgramme(BaseModel):
    """An employer's internship programme as the employer's own posting text describes it, with that source."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    employer: str = Field(min_length=1)
    title_contains: str = Field(min_length=4)
    source_url: str = Field(pattern=r"^https://")
    source_quote: str = Field(min_length=20)


class ScreeningProfile(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal["1.0"]
    profile_version: str = Field(min_length=1)
    availability_start: date
    availability_end: date
    degree_level: DegreeLevel
    degrees_held: tuple[DegreeLevel, ...] = ()
    expected_graduation: str | None = Field(default=None, pattern=r"^20\d{2}-(0[1-9]|1[0-2])$")
    verified_languages: tuple[str, ...] = Field(min_length=1)
    verified_skills: tuple[str, ...] = ()
    skill_levels: dict[str, str] = Field(default_factory=dict)
    not_held_skills: tuple[str, ...] = ()
    remote_ok: bool = False
    school_approval: Literal["owner_reported", "documented", "unknown"] = "unknown"
    # the owner's internship counts as credit-bearing: an owner statement or a document, recorded with its provenance
    credit_bearing: Literal["owner_confirmed", "documented", "unknown"] = "unknown"
    track_weights: dict[str, float]
    default_track_weight: float = Field(default=0.4, ge=0, le=1)
    industries: dict[str, tuple[str, ...]] = Field(default_factory=dict)
    adjacent_industries: tuple[str, ...] = ()
    excluded_employers: tuple[str, ...] = ()
    internship_programmes: tuple[InternshipProgramme, ...] = ()
    experience_years: int | None = Field(default=None, ge=0, le=60)   # owner-recorded full years (a floor), with provenance
    employer_aliases: dict[str, tuple[str, ...]] = Field(default_factory=dict)
    provenance: dict[str, str] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _check(self) -> ScreeningProfile:
        problems: list[str] = []
        if self.availability_end < self.availability_start:
            problems.append("availability_end is before availability_start")
        skills = set(self.verified_skills) | set(self.not_held_skills) | set(self.skill_levels)
        problems += [f"unknown skill key: {k}" for k in sorted(skills - set(TECHNICAL))]
        problems += [f"skill both verified and not held: {k}" for k in sorted(set(self.verified_skills) & set(self.not_held_skills))]
        problems += [f"unknown role family: {k}" for k in sorted(set(self.track_weights) - set(FAMILIES))]
        problems += [f"track weight out of range: {k}" for k, v in sorted(self.track_weights.items()) if not 0 <= v <= 1]
        problems += [f"unknown industry: {k}" for k in sorted((set(self.industries) | set(self.adjacent_industries)) - set(INDUSTRIES))]
        if problems:
            raise ValueError("; ".join(problems))
        return self

    def sha256(self) -> str:
        # optional fields left at their default are not part of the fingerprint, so older profiles keep theirs
        skip = ({"experience_years"} if self.experience_years is None else set()) | (
            {"credit_bearing"} if self.credit_bearing == "unknown" else set())
        body = json.dumps(self.model_dump(mode="json", exclude=skip or None), sort_keys=True, ensure_ascii=False,
                          separators=(",", ":"))
        return hashlib.sha256(body.encode()).hexdigest()

    def constraints(self) -> CandidateConstraints:
        grad = None
        if self.expected_graduation and re.fullmatch(r"20\d{2}-\d{2}", self.expected_graduation):
            grad = (int(self.expected_graduation[:4]), int(self.expected_graduation[5:]))
        return CandidateConstraints(
            availability_start=self.availability_start, availability_end=self.availability_end,
            degree_level=self.degree_level, degrees_held=frozenset(self.degrees_held), expected_graduation=grad,
            verified_languages=normalise_languages(self.verified_languages), verified_skills=frozenset(self.verified_skills),
            skill_levels=dict(self.skill_levels), not_held_skills=frozenset(self.not_held_skills), remote_ok=self.remote_ok,
            school_approval=self.school_approval, credit_bearing=self.credit_bearing,
            internship_programmes=tuple(Programme(p.employer, p.title_contains, p.source_url, p.source_quote)
                                        for p in self.internship_programmes),
            experience_years=self.experience_years)

    def evidence(self, registry: EvidenceRegistry) -> CandidateEvidence:
        """Approved registry statements only: text seen only in prepared, unapproved CVs never supports a score."""
        items = tuple(EvidenceItem(s.id, s.text, tuple(s.tags)) for s in registry.statements if s.status == "approved")
        return CandidateEvidence(items, dict(self.track_weights), dict(self.industries), tuple(self.adjacent_industries),
                                 self.default_track_weight)


def load_profile(path: str | Path) -> ScreeningProfile:
    p = Path(path)
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError as e:
        raise ProfileError(f"screening profile not found: {p.name}") from e
    except json.JSONDecodeError as e:
        raise ProfileError(f"screening profile is not valid JSON (line {e.lineno})") from e
    try:
        return ScreeningProfile.model_validate(data)
    except ValidationError as e:
        # field paths and messages only: the values are private
        where = "; ".join(".".join(str(x) for x in err["loc"]) + ": " + err["type"] for err in e.errors()[:8])
        raise ProfileError(f"screening profile failed validation ({e.error_count()} problem(s)): {where}") from e
