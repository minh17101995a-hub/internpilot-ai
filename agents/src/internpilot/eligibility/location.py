"""Workplace-location consistency (R4): structured location field vs role-specific description statements.

Only *workplace* evidence counts: the structured location field and explicit statements such as "this role is based
in X", "located in X", "work location: X", "office in X". Market coverage, territories, client regions, language
markets and team responsibilities ("Account Executive (China)", "covering the China market", "clients across APAC",
"Mandarin-speaking markets") are recorded as context and never treated as the workplace.

Outcomes: singapore (consistent), elsewhere (structured field names no Singapore — existing discovery signal),
multi_location (the field lists Singapore and other workplaces), conflict (a workplace statement names another place),
unspecified (no usable location). Conflicts and multi-location are `unknown` with a traceable excerpt — never a
confirmed fail.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

PLACES = (
    "china", "beijing", "shanghai", "shenzhen", "guangzhou", "hangzhou", "hong kong", "taiwan", "taipei", "japan", "tokyo", "osaka",
    "south korea", "korea", "seoul", "india", "bangalore", "bengaluru", "mumbai", "delhi", "new delhi", "gurgaon", "hyderabad", "pune", "chennai",
    "indonesia", "jakarta", "malaysia", "kuala lumpur", "penang", "thailand", "bangkok", "vietnam", "ho chi minh", "hanoi", "philippines", "manila",
    "australia", "sydney", "melbourne", "brisbane", "new zealand", "auckland", "united states", "usa", "new york", "san francisco", "seattle",
    "mountain view", "palo alto", "boston", "chicago", "austin", "los angeles", "canada", "toronto", "vancouver", "united kingdom", "london",
    "ireland", "dublin", "france", "paris", "germany", "berlin", "munich", "netherlands", "amsterdam", "switzerland", "zurich", "dubai",
    "united arab emirates", "israel", "tel aviv", "brazil", "sao paulo", "mexico",
)
PLACE_RE = r"(singapore|" + "|".join(re.escape(p) for p in sorted(PLACES, key=len, reverse=True)) + r")"
WORKPLACE_STATEMENTS = (
    r"\b(?:this\s+)?(?:role|position|job|internship|team)\s+(?:is|will\s+be)\s+(?:based|located|hosted)\s+(?:in|at|out\s+of)\s+(?:our\s+)?(?:\w+\s+){0,2}?" + PLACE_RE,
    r"\b(?:based|located)\s+(?:in|at|out\s+of)\s+(?:our\s+)?(?:\w+\s+)?(?:office\s+in\s+)?" + PLACE_RE,
    r"\b(?:work|office|job)\s+location\s*(?::|is|-)\s*" + PLACE_RE,
    r"\bwork(?:ing)?\s+(?:from|out\s+of)\s+(?:our\s+)?(?:\w+\s+)?(?:office\s+in\s+)?" + PLACE_RE,
    r"\b(?:relocate|relocation)\s+to\s+" + PLACE_RE,
    # F2: further workplace phrasings; the place must sit directly before the noun, so "our China sales team" (a
    # market/function team) is not read as a workplace, while "our Jakarta team" is
    r"\bjoin\s+(?:our|the)\s+(?:growing\s+|new\s+)?" + PLACE_RE + r"\s+(?:team|office|hub|studio|branch|site)\b",
    r"\b" + PLACE_RE + r"[-\s]based\s+(?:role|position|team|internship|job)\b",
    r"\b(?:in|at)\s+our\s+" + PLACE_RE + r"\s+(?:office|hub|studio|branch|site)\b",
)
COVERAGE_CUES = re.compile(r"\b(market|markets|territory|territories|region|regions|clients?|customers?|accounts?|partners?|covering|coverage|across|serving|support(?:ing)?|speaking|language|teams?\s+in|stakeholders\s+in)\b", re.IGNORECASE)
REMOTE_RE = re.compile(r"\b(remote|hybrid|anywhere)\b", re.IGNORECASE)

LocationKind = Literal["singapore", "elsewhere", "multi_location", "conflict", "unspecified", "regional", "remote_unspecified"]


@dataclass(frozen=True)
class LocationAssessment:
    kind: LocationKind
    reason: str
    excerpt: str | None = None
    places_in_field: tuple[str, ...] = ()
    coverage_context: tuple[str, ...] = ()  # market / territory mentions, recorded but not used


def _places(text: str) -> list[str]:
    out: list[str] = []
    for m in re.finditer(r"\b" + PLACE_RE + r"\b", text, flags=re.IGNORECASE):
        p = m.group(1).lower()
        if p not in out:
            out.append(p)
    return out


def _is_singapore(p: str) -> bool:
    return p == "singapore"


def assess_location(location: str | None, signal: str, title: str, description: str | None) -> LocationAssessment:
    field_places = _places(location or "")
    coverage: list[str] = []
    for p in _places(title):
        if not _is_singapore(p):
            coverage.append(f"title names {p} (treated as market/territory, not workplace evidence)")
    if signal != "singapore":
        kinds: dict[str, LocationKind] = {"elsewhere": "elsewhere", "regional": "regional", "remote_unspecified": "remote_unspecified"}
        k = kinds.get(signal, "unspecified")
        return LocationAssessment(k, {"elsewhere": "the location field names no Singapore workplace", "regional": "regional location without Singapore",
                                       "remote_unspecified": "remote without a stated region"}.get(signal, "no location given"),
                                  (location or "")[:120] or None, tuple(field_places), tuple(coverage))
    others = [p for p in field_places if not _is_singapore(p)]
    if others:
        return LocationAssessment("multi_location", f"the location field lists Singapore and other workplaces ({', '.join(others)}) — confirm the Singapore option",
                                  (location or "")[:120], tuple(field_places), tuple(coverage))
    if description:
        for pat in WORKPLACE_STATEMENTS:
            for m in re.finditer(pat, description, flags=re.IGNORECASE):
                place = m.group(m.lastindex or 1).lower()
                window = description[max(0, m.start() - 40): m.end() + 30]
                if _is_singapore(place):
                    continue
                if COVERAGE_CUES.search(description[max(0, m.start() - 25): m.start()]):
                    coverage.append(f"description: '{window.strip()[:80]}' (market/territory context)")
                    continue
                return LocationAssessment("conflict", f"the description states a workplace in {place} while the location field says Singapore",
                                          window.strip()[:160], tuple(field_places), tuple(coverage))
    note = " (remote/hybrid arrangement mentioned)" if REMOTE_RE.search(location or "") else ""
    return LocationAssessment("singapore", "the location field names Singapore as the workplace and no description statement contradicts it" + note,
                              (location or "")[:120] or None, tuple(field_places), tuple(coverage))
