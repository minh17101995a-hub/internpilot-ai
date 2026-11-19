"""Language requirements stated by a posting, and the deterministic gate built on them (InternPilot 2.0, G10).

Why a dedicated gate: P3-B's G9 only flags a ``language_or_clearance`` family as *unknown* and never fails. The owner's
rule for 2.0 is stricter: a posting that makes a language mandatory which is not on the candidate's verified record is
excluded, whatever its score. A language that is only preferred never excludes, and an unclear statement is never
turned into a pass or a fail by inference: it stays ``unknown`` for the owner to confirm.

Pure text logic: no database, no network, no model calls. Outputs carry bounded posting excerpts only.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

Strength = Literal["mandatory", "preferred", "unclear"]
GateResult = Literal["pass", "fail", "unknown"]

# family -> aliases (regex fragments, matched case-insensitively on word boundaries)
LANGUAGE_FAMILIES: dict[str, tuple[str, ...]] = {
    "chinese": (r"mandarin", r"chinese", r"putonghua", r"中文", r"华语", r"華語", r"普通话"),
    "cantonese": (r"cantonese",),
    "english": (r"english",),
    "malay": (r"malay", r"bahasa\s+melayu", r"bahasa\s+malaysia"),
    "indonesian": (r"bahasa\s+indonesia", r"indonesian"),
    "vietnamese": (r"vietnamese",),
    "thai": (r"thai",),
    "japanese": (r"japanese",),
    "korean": (r"korean",),
    "tamil": (r"tamil",),
    "hindi": (r"hindi",),
    "tagalog": (r"tagalog", r"filipino"),
    "burmese": (r"burmese",),
    "khmer": (r"khmer",),
    "arabic": (r"arabic",),
    "french": (r"french",),
    "german": (r"german",),
    "spanish": (r"spanish",),
    "portuguese": (r"portuguese",),
    "russian": (r"russian",),
}
_FAMILY_RE: dict[str, re.Pattern[str]] = {
    fam: re.compile(r"(?<![\w-])(?:" + "|".join(aliases) + r")(?![\w])", re.IGNORECASE)
    for fam, aliases in LANGUAGE_FAMILIES.items()
}
_GENERIC_RE = re.compile(
    r"\b(?:additional|other|another|second|third|more|multiple|foreign|regional|asian)\s+languages?\b"
    r"|\bbilingual\b|\bmultilingual\b|\btrilingual\b",
    re.IGNORECASE,
)

# The posting says the candidate must be able to use the language.
_ABILITY = re.compile(
    r"\b(?:fluen(?:t|cy)|proficien(?:t|cy)|bilingual|multilingual|trilingual|native|speak(?:s|er|ers|ing)?|spoken"
    r"|written|writing|read(?:ing)?|verbal|command\s+of|communicat\w*|convers\w*|literate|literacy|business[-\s]level"
    r"|working\s+knowledge|language\s+skills?|languages?\s*:)\b",
    re.IGNORECASE,
)
_MANDATORY = re.compile(
    r"\b(?:require[sd]?|requirement|must|mandatory|essential|necessary|need(?:s|ed)?\s+to|needed|is\s+a\s+must"
    r"|compulsory|expected\s+to|able\s+to|ability\s+to)\b",
    re.IGNORECASE,
)
_PREFERRED = re.compile(
    r"\b(?:prefer(?:red|ably|ence)?|a\s+plus|an?\s+(?:added\s+|strong\s+|distinct\s+)?advantage|advantageous|bonus"
    r"|nice\s+to\s+have|good\s+to\s+have|ideal(?:ly)?|desirable|desired|beneficial|helpful|welcome[d]?|asset"
    r"|optional|not\s+(?:a\s+)?must)\b",
    re.IGNORECASE,
)
_NEGATED = re.compile(
    r"\b(?:not|no)\s+(?:\w+\s+){0,3}?(?:require[sd]?|necessary|needed|mandatory|essential)\b", re.IGNORECASE
)
# "Chinese" also names markets, people and holidays; without an ability cue these are context, not a requirement.
_CONTEXT_ONLY = re.compile(
    r"\b(?:chinese\s+(?:new\s+year|market|markets|community|communities|government|compan(?:y|ies)|bank|banks"
    r"|culture|investors?|regulators?|mainland|diaspora)|greater\s+china|mainland\s+china|bank\s+of\s+china)\b",
    re.IGNORECASE,
)
# A language named as the thing required ("Mandarin is required", "English and Chinese are both required"), as
# opposed to a market or a customer group ("experience in the Chinese market is required").
_LANGUAGE_AS_SUBJECT = re.compile(
    r"(?<![\w-])(?:mandarin|cantonese|putonghua|english|malay|bahasa\s+\w+|japanese|korean|thai|vietnamese|chinese)"
    r"(?:\s+language)?\s*(?:,|/|\(|\band\b|\bor\b|\bis\b|\bare\b|\bboth\b|\brequired\b|\bessential\b|\bmandatory\b"
    r"|\bmust\b|$)",
    re.IGNORECASE,
)
# Section headings that change how the following lines are read.
_HEAD_PREFERRED = re.compile(
    r"^\W*(?:nice\s+to\s+haves?|good\s+to\s+haves?|preferred(?:\s+\w+){0,2}|bonus(?:\s+points?)?|plus(?:es)?"
    r"|desirable(?:\s+\w+){0,2}|what\s+would\s+be\s+(?:nice|great)|extra\s+credit|(?:it'?s|it’s)\s+a\s+plus\s+if(?:\s+you)?)\W*$",
    re.IGNORECASE,
)
_HEAD_REQUIRED = re.compile(
    r"^\W*(?:requirements?|qualifications?|minimum\s+qualifications?|basic\s+qualifications?|what\s+you(?:'ll|\s+will)?"
    r"\s+need|who\s+you\s+are|about\s+you|what\s+we(?:'re|’re|\s+are)\s+looking\s+for|must[-\s]haves?|skills?(?:\s+required)?"
    r"|who\s+(?:are\s+)?we(?:'re|’re|\s+are)?\s+looking\s+for|skills?\s+and\s+abilities|knowledge"
    r"|responsibilities|what\s+you(?:'ll|\s+will)\s+do)\W*$",
    re.IGNORECASE,
)
_SPLIT = re.compile(r"(?<=[.!?;])\s+|\n+|\s+[•*]\s+")
EXCERPT_MAX = 180


@dataclass(frozen=True)
class LanguageFinding:
    """One statement in the posting about one language family (or ``any`` for an unnamed language)."""

    family: str
    strength: Strength
    excerpt: str
    where: Literal["title", "description"]


@dataclass(frozen=True)
class LanguageGate:
    """G10. ``fail`` only for a mandatory, named language the candidate has not verified."""

    result: GateResult
    reason: str
    findings: tuple[LanguageFinding, ...]
    unmet_mandatory: tuple[str, ...]
    unclear: tuple[str, ...]
    preferred_not_held: tuple[str, ...]
    action: str | None
    description_available: bool

    def as_dict(self) -> dict[str, object]:
        return {
            "gate": "G10",
            "name": "Language requirement",
            "category": "posting_requirements",
            "result": self.result,
            "reason": self.reason,
            "unmet_mandatory": list(self.unmet_mandatory),
            "unclear": list(self.unclear),
            "preferred_not_held": list(self.preferred_not_held),
            "action": self.action,
            "description_available": self.description_available,
            "findings": [
                {"family": f.family, "strength": f.strength, "where": f.where, "excerpt": f.excerpt}
                for f in self.findings
            ],
        }


def _clip(s: str) -> str:
    s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= EXCERPT_MAX else s[: EXCERPT_MAX - 1].rstrip() + "…"


def _strength(piece: str, in_preferred_section: bool) -> Strength | None:
    """Classify one statement that names a language. ``None`` means the statement is not a requirement at all."""
    if _NEGATED.search(piece):
        return None
    has_ability = bool(_ABILITY.search(piece))
    # split on the adversative so "English is required; Mandarin is a plus" is read clause by clause upstream
    if _PREFERRED.search(piece) or in_preferred_section:
        return "preferred" if (has_ability or _PREFERRED.search(piece)) else None
    if has_ability and _MANDATORY.search(piece):
        return "mandatory"
    if not has_ability and _MANDATORY.search(piece) and _LANGUAGE_AS_SUBJECT.search(piece):
        return "mandatory"  # "English and Mandarin are both required"
    if has_ability:
        # an unsoftened statement of ability in a named language ("Proficiency in English and Chinese …") is a
        # requirement as worded; a bare description of who the role serves is not
        if re.search(r"\b(?:fluen|proficien|bilingual|trilingual|multilingual|native|command\s+of|business[-\s]level"
                     r"|written\s+and\s+(?:verbal|spoken)|verbal\s+and\s+written|spoken\s+and\s+written)", piece,
                     re.IGNORECASE):
            return "mandatory"
        return "unclear"
    return None


def _clauses(piece: str) -> list[str]:
    """Split a statement where the posting changes tone: 'X is required, Y is a plus' / 'X required; Y preferred'."""
    parts = re.split(r"\s*(?:;|\bbut\b|\bwhile\b|\bwhereas\b|\bhowever\b|(?<=\w)\.\s+(?=[A-Z]))\s*", piece)
    out: list[str] = []
    for p in parts:
        # 'English (required), Mandarin (preferred)' and 'English required, Mandarin a plus'
        sub = re.split(r",\s*(?=(?:\w+\s+){0,3}?(?:is|are|would|will)\s+(?:be\s+)?(?:an?\s+)?(?:\w+\s+)?"
                       r"(?:plus|advantage|advantageous|bonus|preferred|beneficial|helpful|welcome|asset))", p)
        out.extend(s for s in sub if s.strip())
    return out or [piece]


def find_language_requirements(title: str | None, description: str | None) -> tuple[LanguageFinding, ...]:
    """Every statement that asks for a language, strongest reading kept per family. Deterministic and order-stable."""
    best: dict[str, LanguageFinding] = {}
    rank = {"mandatory": 0, "unclear": 1, "preferred": 2}

    def keep(f: LanguageFinding) -> None:
        cur = best.get(f.family)
        if cur is None or rank[f.strength] < rank[cur.strength]:
            best[f.family] = f

    t = (title or "").strip()
    if t:
        for fam, rx in _FAMILY_RE.items():
            if rx.search(t) and re.search(r"speak|bilingual|fluent|native|language", t, re.IGNORECASE):
                keep(LanguageFinding(fam, "mandatory", _clip(t), "title"))

    in_preferred = False
    for raw_line in (description or "").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if len(line) <= 60 and _HEAD_PREFERRED.match(line):
            in_preferred = True
            continue
        if len(line) <= 60 and _HEAD_REQUIRED.match(line):
            in_preferred = False
            continue
        for piece in _SPLIT.split(line):
            if not piece or not piece.strip():
                continue
            for clause in _clauses(piece):
                named = [fam for fam, rx in _FAMILY_RE.items() if rx.search(clause)]
                generic = bool(_GENERIC_RE.search(clause))
                if not named and not generic:
                    continue
                if named == ["chinese"] and _CONTEXT_ONLY.search(clause) and not _ABILITY.search(
                    _CONTEXT_ONLY.sub(" ", clause)
                ):
                    continue
                strength = _strength(clause, in_preferred)
                if strength is None:
                    continue
                for fam in named:
                    keep(LanguageFinding(fam, strength, _clip(clause), "description"))
                if generic and not named:
                    # an unnamed language can never be checked against the record: never mandatory by inference
                    keep(LanguageFinding("any", "preferred" if strength == "preferred" else "unclear",
                                         _clip(clause), "description"))
    return tuple(best[k] for k in sorted(best))


DISPLAY = {"chinese": "Mandarin/Chinese"}


def normalise_languages(verified: list[str] | tuple[str, ...]) -> frozenset[str]:
    """Map the candidate's verified language names onto families. Unknown names are ignored, never guessed."""
    out: set[str] = set()
    for name in verified:
        for fam, rx in _FAMILY_RE.items():
            if rx.search(name):
                out.add(fam)
    return frozenset(out)


def language_gate(title: str | None, description: str | None,
                  verified_languages: list[str] | tuple[str, ...]) -> LanguageGate:
    """G10. Pass / fail / unknown with reasons. A missing description is ``unknown`` (requirements unreadable)."""
    held = normalise_languages(verified_languages)
    findings = find_language_requirements(title, description)
    has_text = bool((description or "").strip())
    unmet = tuple(f.family for f in findings if f.strength == "mandatory" and f.family != "any" and f.family not in held)
    unclear = tuple(f.family for f in findings if f.strength == "unclear" and f.family not in held)
    pref = tuple(f.family for f in findings if f.strength == "preferred" and f.family not in held and f.family != "any")
    if unmet:
        names = ", ".join(DISPLAY.get(u, u.capitalize()) for u in unmet)
        return LanguageGate("fail", f"LANGUAGE REQUIREMENT NOT MET: the posting makes {names} mandatory and it is not on "
                            "the verified record", findings, unmet, unclear, pref,
                            "Nothing to do unless the language is added to the verified record with evidence", has_text)
    if not has_text:
        return LanguageGate("unknown", "job description not available: language requirements unreadable", findings,
                            unmet, unclear, pref, "Read the official posting before relying on this result", False)
    if unclear:
        names = ", ".join(unclear)
        return LanguageGate("unknown", f"the posting mentions {names} without saying whether it is required", findings,
                            unmet, unclear, pref, "Read the statement in the posting and confirm whether it is mandatory",
                            True)
    if pref:
        return LanguageGate("pass", "no mandatory language outside the verified record; " + ", ".join(pref)
                            + " is preferred only and is not held", findings, unmet, unclear, pref, None, True)
    return LanguageGate("pass", "no mandatory language outside the verified record", findings, unmet, unclear, pref,
                        None, True)
