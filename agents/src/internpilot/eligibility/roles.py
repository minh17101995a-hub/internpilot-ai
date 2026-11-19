"""Deterministic role-type classification shared by gate G5 and the UAT sampler (no employer-specific rules).

Three outcomes:
  internship      — an internship/placement signal in the TITLE, or an explicit role-defining statement in the
                    description ("this 6-month internship", "as an intern you will"), with no conflicting signal;
  non_internship  — the discovery classification says non-internship, or the TITLE states a full-time / new-graduate /
                    graduate-programme / senior role, with no internship signal in the title;
  ambiguous       — anything else, including conflicting signals and descriptions that only mention internships as
                    past experience ("prior internship experience"). Ambiguous never passes G5.

The P2 discovery classifier (`text.classify_internship`) marks `internship` on an intern/trainee token in the title or
commitment field; that stored value is treated as evidence but cannot override an explicit graduate/full-time title.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

RoleKind = Literal["internship", "non_internship", "ambiguous"]
Basis = Literal[
    "title_internship", "description_role_statement", "stored_internship_with_signal", "stored_non_internship",
    "title_non_internship", "conflict", "experience_mention_only", "stored_internship_without_signal", "no_signal",
]

TITLE_INTERNSHIP = (
    r"\bintern(ship)?s?\b", r"\bplacement\b", r"\bindustrial\s+attachment\b", r"\bco[-\s]?op\b",
    r"\bsummer\s+(analyst|associate|student)\b", r"\bwork[-\s]study\b", r"\bstudent\s+(worker|assistant|researcher)\b",
)
# strong: the title defines a graduate / permanent hire; conflicts with an internship token in the same title
TITLE_GRADUATE_OR_PERMANENT = (
    r"\bnew[-\s]?grad(uate)?s?\b", r"\bgraduate\s+(programme|program|scheme|trainee|associate|analyst|engineer|role|hire|entry)\b",
    r"\b(management|graduate)\s+trainee\b", r"\bpermanent\b", r"\bearly\s+career\s+(programme|program)\b",
)
# seniority / employment words: non-internship only when the title carries no internship signal
# ("Product Manager Intern" and "Full-time Marketing Intern (6 months)" stay internships)
TITLE_SENIORITY_OR_FULLTIME = (
    r"\bfull[-\s]?time\b", r"\bsenior\b", r"\bsr\.?\s", r"\bstaff\s+(engineer|scientist)\b", r"\bprincipal\b", r"\bdirector\b",
    r"\bhead\s+of\b", r"\bvice\s+president\b", r"\bvp\b", r"\bmanager\b", r"\blead\b", r"\baccount\s+executive\b",
    r"\b(engineer|scientist|analyst|associate)\s+(ii|iii|iv|2|3|4)\b",
)
# explicit statements that THIS role is an internship (not mentions of past internships)
DESCRIPTION_ROLE_STATEMENT = (
    r"\b(this|the|our)\s+(\d+[-\s]?(month|week)\s+)?(paid\s+|summer\s+|full[-\s]time\s+)?(internship|intern\s+(role|position|programme|program))\b",
    r"\b\d+[-\s]?(month|week)\s+(paid\s+)?internship\b",
    r"\bas\s+an?\s+(\w+\s+){0,3}intern\b",
    r"\b(we\s+are|we're)\s+(looking|seeking|hiring)\s+(for\s+)?an?\s+(\w+\s+){0,3}interns?\b",
    r"\binternship\s+(programme|program)\s+(runs|starts|begins|is|will)\b",
    r"\bjoin\s+(us|our\s+\w+(\s+\w+)?)\s+as\s+an?\s+(\w+\s+){0,3}intern\b",
    r"\b(industrial\s+attachment|placement)\s+(of|for|lasting)\s+\d+\b",
)
EXPERIENCE_MENTION = (
    r"\b(previous|prior|past|relevant|completed|at\s+least\s+one|one\s+or\s+more)\s+(\w+\s+)?internships?\b",
    r"\binternships?\s+(experience|or\s+(work|industry)\s+experience)\b",
    r"\b(through|via)\s+(an?\s+)?internships?\b",
)


# R8: the description says THIS role is a permanent / graduate position (not a conversion prospect, not a full-time internship)
PERMANENT_STATEMENT = (
    r"\b(this|the)\s+(is\s+an?\s+|role\s+is\s+an?\s+|position\s+is\s+an?\s+)?(full[-\s]time\s+)?permanent\s+(full[-\s]time\s+)?(role|position|job|employment|hire)\b",
    r"\b(this|the)\s+(role|position)\s+is\s+(a\s+)?permanent\b",
    r"\bpermanent\s+(full[-\s]time\s+)?(employment|position|role)\s+(with|at|in)\b",
    r"\b(this|the)\s+(is\s+a\s+)?graduate\s+(programme|program|scheme)\s+(role|position)?\b",
)
CONVERSION_CUES = re.compile(r"(convert\w*|conversion|lead\s+to|leading\s+to|potential(ly)?|possib\w+|opportunit\w+|return\s+offer|may\s+be\s+offered|chance)\W+(\w+\W+){0,6}$", re.IGNORECASE)


def _permanent_statement(description: str | None) -> str | None:
    if not description:
        return None
    for p in PERMANENT_STATEMENT:
        for m in re.finditer(p, description, flags=re.IGNORECASE):
            before = description[max(0, m.start() - 60): m.start()]
            if CONVERSION_CUES.search(before):
                continue  # "may convert to a permanent role" is a prospect, not a contradiction
            return description[max(0, m.start() - 40): m.end() + 40].strip()[:160]
    return None


@dataclass(frozen=True)
class RoleSignal:
    kind: RoleKind
    basis: Basis
    reason: str
    excerpt: str | None = None
    priority: int = 9  # sampler order: 1 strongest internship evidence … 9 not sampled


def _match(text: str | None, patterns: tuple[str, ...]) -> str | None:
    """The matched phrase itself (for precise reasons), or None."""
    if not text:
        return None
    for p in patterns:
        m = re.search(p, text, flags=re.IGNORECASE)
        if m:
            return m.group(0).strip()
    return None


def _find(text: str | None, patterns: tuple[str, ...]) -> str | None:
    if not text:
        return None
    for p in patterns:
        m = re.search(p, text, flags=re.IGNORECASE)
        if m:
            s = max(0, m.start() - 50)
            return text[s : m.end() + 50].strip()[:160]
    return None


def classify_role(title: str, description: str | None, stored: str) -> RoleSignal:
    t_int = _find(title, TITLE_INTERNSHIP)
    t_grad = _find(title, TITLE_GRADUATE_OR_PERMANENT)
    t_non = t_grad or (None if t_int else _find(title, TITLE_SENIORITY_OR_FULLTIME))
    d_role = _find(description, DESCRIPTION_ROLE_STATEMENT)
    d_exp = _find(description, EXPERIENCE_MENTION)
    if t_int and t_grad:
        return RoleSignal("ambiguous", "conflict", "the title mixes internship and graduate/permanent-hire signals", title[:160], 9)
    if t_non:
        note = " (discovery classified it as internship; the explicit title takes precedence)" if stored == "internship" else ""
        term = _match(title, TITLE_GRADUATE_OR_PERMANENT) or _match(title, TITLE_SENIORITY_OR_FULLTIME)
        return RoleSignal("non_internship", "title_non_internship", f"the title states a non-internship role ('{term}': graduate / permanent / full-time / senior wording)" + note, title[:160], 9)
    if stored == "non_internship":
        if t_int:
            return RoleSignal("ambiguous", "conflict", "discovery classified it as non-internship but the title states an internship", title[:160], 9)
        return RoleSignal("non_internship", "stored_non_internship", "discovery classified it as a non-internship role (commitment field)", None, 9)
    if t_int:
        perm = _permanent_statement(description)
        if perm:
            return RoleSignal("ambiguous", "conflict", "the title states an internship but the description states a permanent / graduate position", perm, 9)
        if stored == "internship":
            return RoleSignal("internship", "stored_internship_with_signal", "discovery classification and title both state an internship", title[:160], 1)
        return RoleSignal("internship", "title_internship", "the title states an internship/placement", title[:160], 2)
    if d_role:
        return RoleSignal("internship", "description_role_statement", "the description states that this role is an internship", d_role, 3)
    if stored == "internship":
        return RoleSignal("ambiguous", "stored_internship_without_signal", "discovery classified it as internship but neither title nor description states it", None, 4)
    if d_exp:
        return RoleSignal("ambiguous", "experience_mention_only", "the description mentions internships only as past experience — not evidence that this role is one", d_exp, 9)
    return RoleSignal("ambiguous", "no_signal", "role type not classified and not stated", None, 9)
