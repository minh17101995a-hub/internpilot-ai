"""Reading a posting statement by statement, with the section each statement sits in.

Shared by the requirement checks and the relevance score. Headings such as "Requirements" or "Nice to have" change how
the lines under them are read; a statement that changes tone ("X is required, Y is a plus") is split into clauses.
Company boilerplate (who the employer is, benefits, equal-opportunity and privacy notices, the selection process) is
marked `about`: it describes the employer, not the role, and is never read as a requirement or a work theme.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Literal

from internpilot.screening.language import (
    _HEAD_PREFERRED,
    _MANDATORY,
    _NEGATED,
    _PREFERRED,
    _SPLIT,
    _clauses,
    _clip,
)

Section = Literal["required", "responsibility", "preferred", "about", "none"]

_HEAD_RESPONSIBILITY = re.compile(
    r"^\W*(?:(?:key\s+|main\s+|your\s+|core\s+)?(?:responsibilities|duties)|what\s+you(?:'ll|’ll|\s+will)\s+(?:do|be\s+doing)"
    r"|what\s+will\s+you\s+(?:do|be\s+doing)|the\s+role|your\s+role|about\s+the\s+(?:role|job|position|team|opportunity)"
    r"|role\s+(?:overview|description)|job\s+description|day[-\s]to[-\s]day|your\s+impact|what\s+the\s+role\s+involves)\W*$",
    re.IGNORECASE,
)
# "As our Marketing Intern, you will" introduces a list of duties
_HEAD_YOU_WILL = re.compile(r"^\W*(?:as\s+(?:a|an|our|the)\s+[^,]{2,60},?\s+)?you(?:'ll|’ll|\s+will)\s*:?\s*$", re.IGNORECASE)
_HEAD_REQUIRED = re.compile(
    r"^\W*(?:(?:job\s+|key\s+|minimum\s+|basic\s+)?requirements?|(?:minimum\s+|basic\s+)?qualifications?(?:\s+and\s+(?:skills|experience))?"
    r"|what\s+you(?:'ll|’ll|\s+will)?\s+need|who\s+you\s+are|about\s+you|what\s+we(?:'re|’re|\s+are)\s+looking\s+for"
    r"|who\s+(?:are\s+)?we(?:'re|’re|\s+are)?\s+looking\s+for|what\s+we\s+look\s+for|(?:the\s+)?ideal\s+candidate"
    r"|must[-\s]haves?|skills?(?:\s+(?:required|and\s+(?:experience|abilities|qualifications)))?|knowledge(?:\s+and\s+skills)?"
    r"|(?:key\s+)?skills?\s+(?:(?:needed|required)\s+)?for\s+success"
    r"|you\s+(?:have|are|should\s+have|bring)|what\s+you\s+bring|eligibility(?:\s+criteria)?|who\s+(?:can|should|may)\s+apply)\W*$",
    re.IGNORECASE,
)
_HEAD_ABOUT = re.compile(
    r"^\W*(?:about\s+(?!the\s+(?:role|job|position|team|opportunity)\b|you\b)[\w'’&.\- ]{1,60}|who\s+are\s+we|who\s+we\s+are"
    r"|why\s+(?:join\s+)?[\w'’&.\- ]{1,40}|(?:our\s+|the\s+)?benefits|perks(?:\s+(?:and|&)\s+benefits)?|what\s+we\s+offer"
    r"|(?:the\s+)?environment\s+we\s+offer|our\s+(?:culture|values|story|mission)|life\s+at\s+[\w'’&.\- ]{1,40}"
    r"|what\s+you(?:'ll|’ll|\s+will)\s+(?:gain|get|learn)|(?:what\s+is\s+the\s+)?(?:selection|application|hiring|interview)\s+process"
    r"|how\s+to\s+apply|equal\s+opportunit\w*(?:\s+\w+)?|diversity(?:\s+(?:and|&)\s+inclusion)?)\W*$",
    re.IGNORECASE,
)
# boilerplate that can appear anywhere before the first heading
_BLURB = re.compile(
    r"\b(?:equal\s+opportunit\w*|our\s+mission|founded\s+in|since\s+our\s+founding|headquartered|privacy\s+(?:policy|notice)"
    r"|by\s+submitting\s+(?:a|your)\s+(?:job\s+)?application|artificial\s+intelligence\s+\(ai\)\s+tools|final\s+hiring\s+decisions"
    r"|we\s+are\s+trusted\s+by|trusted\s+by\s+\d|(?:world|asia|region)['’]?s\s+(?:leading|largest)|leading\s+global)\b",
    re.IGNORECASE,
)
_WE = re.compile(r"\b(?:we|our|us)\b", re.IGNORECASE)
_ROLE_WORDS = re.compile(
    r"\b(?:you|your|interns?|internships?|candidates?|roles?|positions?|applicants?|individual|someone|students?|seeking"
    r"|looking\s+for|join\s+(?:our|the)|require\w*|must|degree|experience|skills?|proficien\w*|knowledge|familiar\w*|ability"
    r"|able\s+to|qualif\w*|fluen\w*)\b",
    re.IGNORECASE,
)
_ADDRESSED = re.compile(r"\b(?:you|your|interns?|internships?|candidates?|applicants?|individual|someone|students?|seeking"
                        r"|looking\s+for|join\s+(?:our|the)|must|require\w*|ideal)\b", re.IGNORECASE)
_STARTS_WE = re.compile(r"^\W*(?:we|our)\b", re.IGNORECASE)
HEADING_MAX = 60
# a list marker at the start of a line ("- ", "• ", "* ", "– ", "· "): formatting, not words (report 55, finding 3)
LIST_MARKER = re.compile(r"^(?:[-•–*·▪●◦‣]\s+)+")


def strip_marker(text: str) -> str:
    return LIST_MARKER.sub("", text.strip())


@dataclass(frozen=True)
class Statement:
    text: str
    section: Section

    @property
    def excerpt(self) -> str:
        return _clip(self.text)


def heading_section(line: str) -> Section | None:
    """The section a short line opens, or None when the line is content."""
    bare = line.strip().rstrip(":").strip()
    if not bare or len(bare) > HEADING_MAX:
        return None
    if _HEAD_PREFERRED.match(bare):
        return "preferred"
    if _HEAD_ABOUT.match(bare):
        return "about"
    if _HEAD_REQUIRED.match(bare):
        return "required"
    if _HEAD_RESPONSIBILITY.match(bare) or _HEAD_YOU_WILL.match(bare):
        return "responsibility"
    return None


def is_company_blurb(text: str, employer: str | None = None) -> bool:
    """A sentence about the employer rather than the role (used only for text before the first heading)."""
    if _BLURB.search(text):
        return True
    first = (employer or "").split()[0] if (employer or "").split() else ""
    starts_with_employer = bool(first and re.match(r"^\W*" + re.escape(first) + r"\b", text, re.IGNORECASE))
    if (starts_with_employer or _STARTS_WE.match(text)) and not _ADDRESSED.search(text):
        return True                     # "Acme has 10 years of experience in payments": about the company, not the role
    if _ROLE_WORDS.search(text):
        return False
    return starts_with_employer or bool(_WE.search(text))


def iter_statements(description: str | None, employer: str | None = None) -> Iterator[Statement]:
    """Clauses of the description in order, each with its section. Deterministic."""
    section: Section = "none"
    for raw in (description or "").splitlines():
        line = strip_marker(raw)
        if not line:
            continue
        opened = heading_section(line)
        if opened is not None:
            section = opened
            continue
        for piece in _SPLIT.split(line):
            if not piece or not piece.strip():
                continue
            for clause in _clauses(piece.strip()):
                text = clause.strip()
                if not text:
                    continue
                kind: Section = "about" if section == "none" and is_company_blurb(text, employer) else section
                yield Statement(text, kind)


def is_negated(text: str) -> bool:
    return bool(_NEGATED.search(text))


def is_preferred(st: Statement) -> bool:
    return st.section == "preferred" or bool(_PREFERRED.search(st.text))


def has_mandatory_cue(text: str) -> bool:
    return bool(_MANDATORY.search(text))


def clip(text: str) -> str:
    return _clip(text)
