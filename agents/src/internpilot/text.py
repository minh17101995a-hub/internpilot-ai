"""Untrusted text handling: HTML → plain text, hashing, evidence-based internship classification.

Job descriptions are DATA. Nothing here interprets instructions found in them.
"""

from __future__ import annotations

import hashlib
import html
import re
from html.parser import HTMLParser

_BLOCK = {
    "p",
    "div",
    "br",
    "li",
    "ul",
    "ol",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "tr",
    "section",
    "article",
    "header",
    "footer",
    "table",
}


class _Stripper(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in ("script", "style"):
            self._skip += 1
        if tag in _BLOCK:
            self.parts.append("\n")
        if tag == "li":
            self.parts.append("- ")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style") and self._skip:
            self._skip -= 1
        if tag in _BLOCK:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self.parts.append(data)


def decode_entities(s: str) -> str:
    """Greenhouse returns entity-encoded HTML (sometimes doubly). Decode at most twice."""
    for _ in range(2):
        if "&lt;" in s or "&amp;" in s or "&gt;" in s or "&#" in s:
            s = html.unescape(s)
        else:
            break
    return s


def html_to_text(raw: str | None) -> str | None:
    if raw is None:
        return None
    s = decode_entities(raw)
    p = _Stripper()
    p.feed(s)
    p.close()
    return normalize_ws("".join(p.parts))


def normalize_ws(s: str) -> str:
    s = s.replace("\r\n", "\n").replace("\r", "\n")
    s = re.sub(r"[ \t\f\v ]+", " ", s)
    s = re.sub(r" *\n *", "\n", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()


def sha256_text(s: str | None) -> str | None:
    if s is None:
        return None
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


_INTERN = re.compile(
    r"\b(intern|interns|internship|internships|trainee|traineeship)\b", re.IGNORECASE
)
_PERMANENT = re.compile(r"\b(full[- ]time|permanent|fulltime)\b", re.IGNORECASE)


def classify_internship(title: str, commitment: str | None = None) -> str:
    """'internship' only on explicit evidence in the title or commitment field; 'non_internship' only when the
    commitment field explicitly says full-time/permanent without any intern signal; otherwise 'unknown'."""
    if _INTERN.search(title or "") or _INTERN.search(commitment or ""):
        return "internship"
    if commitment and _PERMANENT.search(commitment) and not _INTERN.search(commitment):
        return "non_internship"
    return "unknown"
