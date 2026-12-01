"""Document QA for a generated CV. Reads the DOCX and the PDF themselves, not the plan that produced them.

Group A checks content integrity against the evidence registry (nothing unsupported, no wrong date, no number that is
not on record). Group B checks extraction and layout (the PDF says what the DOCX says, one A4 page, real text, fonts
embedded). Any failed check fails the document, and a failed document is not eligible for notification.
"""

from __future__ import annotations

import collections
import hashlib
import itertools
import json
import re
import zipfile
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal
from xml.etree import ElementTree

import pdfplumber
from pdfminer.pdftypes import resolve1

from internpilot.cv.registry import EvidenceRegistry, Statement, numeric_tokens
from internpilot.cv.tailor import Omission, paragraphs

QaStatus = Literal["passed", "failed"]
A7_RULE = ("every role and project keeps at least one achievement; every core achievement and every included achievement "
           "appears exactly once, in registry wording; every achievement left out is optional and recorded with its reason")
A7_RULE_ALL = "each role states every recorded achievement exactly once (none dropped, none repeated)"


@dataclass(frozen=True)
class Selection:
    """What the revised A7 checks a document against (report 55, section 29): the core achievements of each role and
    project, recomputed from the registry and the posting (`internpilot.cv.tailor.core_atoms`), and the omissions the
    plan recorded. Without a selection, A7 keeps the earlier rule: every recorded achievement, exactly once."""

    core: Mapping[str, tuple[str, ...]]
    omitted: tuple[Omission, ...] = ()


def bullets_by_owner(registry: EvidenceRegistry, content: Mapping[str, Any]) -> list[tuple[str, list[str]]]:
    """The bullets of each project and role in the content, keyed by registry owner (projects first, then roles)."""
    out: list[tuple[str, list[str]]] = [(p.key, pc["bullets"]) for p in registry.projects
                                        for pc in content["projects"] if pc["org"] + pc["detail"] == p.org + p.detail]
    for e, ec in zip(registry.employers, content["experience"], strict=True):
        out += [(r.key, rc["bullets"]) for r, rc in zip(e.roles, ec["roles"], strict=True)]
    return out


def achievements_check(registry: EvidenceRegistry, owners_bullets: list[tuple[str, list[str]]],
                       selection: Selection | None) -> tuple[bool, str]:
    """QA check A7 on the document's bullets. Pure: no file is read. Returns (passed, detail)."""
    by_owner: dict[str, dict[str, Statement]] = collections.defaultdict(dict)
    for s in registry.statements:
        by_owner[s.owner][s.text] = s
    problems: list[str] = []
    if sorted(o for o, _ in owners_bullets) != sorted(registry.owner_keys()):
        problems.append("a role or project is missing or repeated")
    omitted: dict[str, set[str]] = collections.defaultdict(set)
    for om in (selection.omitted if selection else ()):
        st = next((s for s in registry.statements if s.id == om.statement_id), None)
        if st is None or st.owner != om.owner or tuple(st.atoms) != tuple(om.atoms):
            problems.append(f"{om.owner}: an omission names no statement of it")
        if not om.reason.strip():
            problems.append(f"{om.owner}: an omission without its reason")
        omitted[om.owner] |= set(om.atoms)
    n_core = n_in = n_out = 0
    for o, bullets in owners_bullets:
        atoms = [a for b in bullets if b in by_owner[o] for a in by_owner[o][b].atoms]
        full = {a for i in registry.layouts[o][0] for a in registry.statement(i).atoms}
        if not bullets:
            problems.append(f"{o}: no achievement")
        if len(atoms) != len(set(atoms)):
            problems.append(f"{o}: an achievement is stated twice")
        if selection is None:
            if set(atoms) != full:
                problems.append(f"{o}: an achievement is missing or not on record")
            n_in += len(atoms)
            continue
        core, out = set(selection.core.get(o, ())), omitted[o]
        if not core <= set(atoms):
            problems.append(f"{o}: a core achievement is missing")
        if out & core:
            problems.append(f"{o}: a core achievement is recorded as left out")
        if out & set(atoms):
            problems.append(f"{o}: an achievement is both stated and recorded as left out")
        if set(atoms) | out != full:
            problems.append(f"{o}: an achievement is missing without a recorded reason, or is not on record")
        n_core, n_in, n_out = n_core + len(core), n_in + len(atoms), n_out + len(out)
    if problems:
        return False, "; ".join(problems[:4])
    if selection is None:
        return True, f"{n_in} achievements, all stated"
    return True, f"core {n_core} present; {n_in} stated; {n_out} optional left out, each recorded with its reason"
A4 = (595.3, 841.9)
MIN_MARGIN_PT = 35.0
BODY_PT, HEADING_PT, NAME_PT = 10.0, 10.5, 15.0
GENERIC_EMPLOYER_WORDS = frozenset({"the", "singapore", "group", "bank", "international", "asia", "global", "company",
                                    "united", "national", "first", "new", "pte", "ltd", "limited", "inc", "and"})
_FORBIDDEN_XML = ("<w:tbl>", "<w:tbl ", "<w:drawing", "<w:pict", "w:txbxContent", "<mc:AlternateContent")


@dataclass(frozen=True)
class Check:
    id: str
    group: Literal["A", "B"]
    name: str
    ok: bool
    detail: str = ""


@dataclass(frozen=True)
class QaReport:
    status: QaStatus
    checks: tuple[Check, ...]
    metrics: dict[str, Any] = field(default_factory=dict)

    @property
    def errors(self) -> tuple[str, ...]:
        return tuple(f"{c.id} {c.name}" + (f": {c.detail}" if c.detail else "") for c in self.checks if not c.ok)

    def as_dict(self) -> dict[str, Any]:
        return {"status": self.status, "metrics": dict(sorted(self.metrics.items())),
                "checks": [{"id": c.id, "group": c.group, "name": c.name, "ok": c.ok, "detail": c.detail} for c in self.checks]}

    def sha256(self) -> str:
        return hashlib.sha256(json.dumps(self.as_dict(), sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def docx_paragraphs(path: Path) -> tuple[str, list[str]]:
    """document.xml and the visible text of each non-empty paragraph (tabs become spaces)."""
    with zipfile.ZipFile(path) as z:
        xml = z.read("word/document.xml").decode("utf8")
    out: list[str] = []
    for p in re.findall(r"<w:p[ >].*?</w:p>", xml, flags=re.DOTALL):
        s = "".join(" " if m.group(0) == "<w:tab/>" else m.group(1)
                    for m in re.finditer(r"<w:t(?: [^>]*)?>(.*?)</w:t>|<w:tab/>", p, flags=re.DOTALL))
        for a, b in (("&amp;", "&"), ("&lt;", "<"), ("&gt;", ">"), ("&apos;", "'"), ("&quot;", '"')):
            s = s.replace(a, b)
        s = re.sub(r"\s+", " ", s).strip()
        if s:
            out.append(s)
    return xml, out


def _words(text: str) -> list[str]:
    return re.sub(r"\s+", " ", text.replace("•", " ").replace("\x0c", " ")).split()


def _fonts_embedded(page: Any) -> tuple[bool, int]:
    fonts = resolve1(page.page_obj.resources.get("Font", {})) or {}
    ok, n = True, 0
    for ref in fonts.values():
        f = resolve1(ref)
        n += 1
        descendants = resolve1(f.get("DescendantFonts")) if f.get("DescendantFonts") is not None else None
        target = resolve1(descendants[0]) if descendants else f
        desc = resolve1(target.get("FontDescriptor")) if target.get("FontDescriptor") is not None else None
        if not desc or not any(k in desc for k in ("FontFile", "FontFile2", "FontFile3")):
            ok = False
    return ok and n > 0, n


def _well_formed(docx: Path) -> str:
    try:
        with zipfile.ZipFile(docx) as z:
            names = z.namelist()
            if "[Content_Types].xml" not in names or "word/document.xml" not in names:
                return "required parts missing"
            if any(n.endswith("/") for n in names):
                return "archive contains folder entries"
            for n in names:
                if n.endswith((".xml", ".rels")):
                    ElementTree.fromstring(z.read(n))
    except (zipfile.BadZipFile, ElementTree.ParseError, KeyError) as e:
        return f"not a well-formed DOCX: {type(e).__name__}"
    return ""


def run_qa(registry: EvidenceRegistry, content: Mapping[str, Any], docx: Path, pdf: Path,
           target_employer: str | None = None, allow_pending: bool = False,
           selection: Selection | None = None) -> QaReport:
    checks: list[Check] = []

    def add(cid: str, name: str, ok: bool, detail: str = "") -> None:
        checks.append(Check(cid, "A" if cid.startswith("A") else "B", name, bool(ok), detail))

    broken = _well_formed(docx)
    if broken or not pdf.is_file():
        add("B0", "files readable", False, broken or "PDF missing")
        return QaReport("failed", tuple(checks))
    xml, paras = docx_paragraphs(docx)
    expected = paragraphs(content)
    text = " ".join(paras)
    hdr = registry.header

    # ---------- A. content integrity against the registry
    add("A1", "name, contact line and availability are the registry header, in the first three lines",
        paras[:3] == [hdr.name, hdr.contact, hdr.availability])
    edu = [x for e in registry.education for x in (e.org + (e.detail or ""), f"{e.line} | {e.dates}")]
    add("A2", "education lines exactly as on record", all(paras.count(x) == 1 for x in edu), f"{len(edu)} lines")
    detail_ok = all(ec["detail"] in (e.detail, *e.detail_alternatives)
                    for e, ec in zip(registry.employers, content["experience"], strict=True))
    lines = [f"{e.org}{ec['detail']} {e.dates}" for e, ec in zip(registry.employers, content["experience"], strict=True)]
    lines += [f"{r.title} {r.dates}" for e in registry.employers for r in e.roles]
    lines += [f"{p.org}{p.detail} {p.dates}" for p in registry.projects]
    lines = [re.sub(r"\s+", " ", x).strip() for x in lines]
    add("A3", "every employer, title and project line with its recorded wording and dates, once each",
        detail_ok and all(paras.count(x) == 1 for x in lines), f"{len(lines)} lines")
    allowed_present = set()
    for e, ec in zip(registry.employers, content["experience"], strict=True):
        if e.key in registry.constraints.present_allowed_on:
            allowed_present.add(re.sub(r"\s+", " ", f"{e.org}{ec['detail']} {e.dates}").strip())
        allowed_present |= {f"{r.title} {r.dates}" for r in e.roles if r.key in registry.constraints.present_allowed_on}
    allowed_present |= {re.sub(r"\s+", " ", f"{p.org}{p.detail} {p.dates}").strip() for p in registry.projects
                        if p.key in registry.constraints.present_allowed_on}
    present = [p for p in paras if re.search(r"\b(Present|Current|Now)\b", p)]
    add("A4", "“Present” appears only on the lines the record allows", all(p in allowed_present for p in present),
        f"{len(present)} line(s)")
    add("A5", "document content is exactly the designed content, paragraph for paragraph", paras == expected,
        f"{len(paras)} paragraphs")
    by_owner: dict[str, dict[str, Any]] = collections.defaultdict(dict)
    for s in registry.statements:
        by_owner[s.owner][s.text] = s
    owners_bullets = bullets_by_owner(registry, content)
    unknown = [o for o, bl in owners_bullets for b in bl if b not in by_owner[o]]
    pending = sorted({by_owner[o][b].id for o, bl in owners_bullets for b in bl
                      if b in by_owner[o] and by_owner[o][b].status != "approved"})
    add("A6", "every bullet is a registry statement of that role or project, approved by the owner"
        + (" or explicitly allowed while pending review" if allow_pending else ""),
        not unknown and (allow_pending or not pending),
        f"{sum(len(b) for _, b in owners_bullets)} bullets" + (f"; pending review: {', '.join(pending)}" if pending else "")
        + (f"; not on record under: {', '.join(sorted(set(unknown)))}" if unknown else ""))
    a7_ok, a7_detail = achievements_check(registry, owners_bullets, selection)
    add("A7", A7_RULE if selection is not None else A7_RULE_ALL, a7_ok, a7_detail)
    extra = sorted(numeric_tokens(text) - registry.numeric_tokens(include_pending=allow_pending))
    add("A8", "no number that is not in the registry's approved content"
        + (" (or in entries explicitly allowed while pending review)" if allow_pending else ""), not extra, ", ".join(extra[:6]))
    got = tuple(tuple(x) for x in content["skills"])
    block = next((b for b in registry.skill_blocks if tuple(b.lines) == got), None)
    add("A9", "the skills section is one reviewed block, ending with the languages line",
        block is not None and (allow_pending or block.status == "approved")
        and got[-1][0] == registry.constraints.languages_label,
        "" if block is None else f"block {block.id} ({block.status})")
    patterns = list(registry.constraints.forbidden_patterns)
    if target_employer:
        first = re.split(r"[^A-Za-z0-9']+", target_employer.strip())[0]
        if len(first) >= 3 and first.lower() not in GENERIC_EMPLOYER_WORDS:
            patterns.append(r"\b" + re.escape(first) + r"\b")
    hits = sorted({p for p in patterns if re.search(p, text, flags=re.IGNORECASE)})
    add("A10", "no unsupported skill, tool, language, claim or target-employer name", not hits,
        f"{len(hits)} pattern(s) matched" if hits else f"{len(patterns)} patterns checked")
    summ = next((m for m in registry.summaries if m.text == content["summary"]), None)
    add("A11", "the summary is a registry summary, approved by the owner"
        + (" or explicitly allowed while pending review" if allow_pending else ""),
        summ is not None and (allow_pending or summ.status == "approved"),
        "" if summ is None else f"summary {summ.id} ({summ.status})")

    # ---------- B. extraction and layout
    with pdfplumber.open(pdf) as doc:
        n_pages = len(doc.pages)
        page = doc.pages[0]
        chars = [c for c in page.chars if c["text"].strip()]
        pdf_text = "\n".join((p.extract_text() or "") for p in doc.pages)
        tl = sorted(page.extract_text_lines(), key=lambda ln: ln["top"])
        words = page.extract_words()
        embedded, n_fonts = _fonts_embedded(page)
        width, height = float(page.width), float(page.height)
    left, right = min(c["x0"] for c in chars), width - max(c["x1"] for c in chars)
    top, bottom = min(c["top"] for c in chars), height - max(c["bottom"] for c in chars)
    a, b = _words(text), _words(pdf_text)
    add("B1", "PDF text and DOCX text are identical, in the same order", a == b, f"{len(a)} and {len(b)} words")
    add("B2", "one A4 page with content inside half-inch margins",
        n_pages == 1 and abs(width - A4[0]) < 1.5 and abs(height - A4[1]) < 1.5 and min(left, right, top, bottom) >= MIN_MARGIN_PT,
        f"pages {n_pages}; margins L {left:.1f} R {right:.1f} T {top:.1f} B {bottom:.1f} pt")
    add("B3", "one column; no tables, images or text boxes", not any(t in xml for t in _FORBIDDEN_XML))
    sizes = collections.Counter(round(float(c["size"]), 1) for c in chars)
    add("B4", "body text 10 pt, fonts embedded, text selectable",
        embedded and sizes.most_common(1)[0][0] == BODY_PT and set(sizes) <= {BODY_PT, HEADING_PT, NAME_PT} and len(b) > 50,
        f"{n_fonts} font(s); sizes {dict(sorted(sizes.items()))}")
    rows: dict[int, list[dict[str, Any]]] = collections.defaultdict(list)
    for w in words:
        rows[round(w["top"])].append(w)
    overlap = sum(1 for ws in rows.values() for x, y in itertools.pairwise(sorted(ws, key=lambda w: w["x0"]))
                  if y["x0"] - x["x1"] < -0.3)
    vover = sum(1 for x, y in itertools.pairwise(tl) if y["top"] < x["bottom"] - 1.5 and abs(y["top"] - x["top"]) > 2)
    add("B5", "no overlapping or clipped text", overlap == 0 and vover == 0, f"overlapping words {overlap}, lines {vover}")
    heads = ["SUMMARY", "EDUCATION", *[content["projectsHeading"] if k == "projects" else "EXPERIENCE" for k in content["order"]], "SKILLS"]
    seen = [p for p in paras if p in set(heads)]
    add("B6", "section headings present and in the designed order", seen == heads, " > ".join(seen))
    split = [ln["text"][-18:] for ln in tl if ln["text"].rstrip().endswith("-")]
    add("B7", "no hyphenated term split across two lines", not split, "; ".join(split[:3]))
    n_bullets = sum(len(b) for _, b in owners_bullets) + len(content["skills"])
    n_dates = len(registry.employers) + sum(len(e.roles) for e in registry.employers) + len(registry.projects)
    add("B8", "bullets are real list items; dates sit on right-aligned tabs",
        xml.count("<w:numPr>") == n_bullets and len(re.findall(r"<w:p[ >](?:(?!</w:p>).)*?<w:tab/>", xml, flags=re.DOTALL)) == n_dates,
        f"{xml.count('<w:numPr>')} list items")

    metrics = {"pages": n_pages, "lines": len(tl), "words": len(a), "spare_bottom_pt": round(bottom - 36.0, 1),
               "paragraphs": len(paras)}
    status: QaStatus = "passed" if all(c.ok for c in checks) else "failed"
    return QaReport(status, tuple(checks), metrics)
