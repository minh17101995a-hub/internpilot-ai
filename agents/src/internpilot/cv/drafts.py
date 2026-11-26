"""Drafted summaries and statements, and the owner's exact-text approval of them (report 55, section 29).

Pure functions on the registry's JSON (a dict): each returns a new dict and never touches the input. The caller
validates the result with `EvidenceRegistry.model_validate` and writes it as a new registry version.

- `add_draft` appends a summary or statement as `pending_review`, citing a `draft` source (added if new) and carrying
  traceable facts. A drafted statement is not placed in any layout, so it can never be used while pending.
- `approve_text` records the owner's approval of an entry's exact text: the owner, the date and the SHA-256 the owner
  approved, which must equal the entry's text now. Only then does the entry become `approved`. A statement is placed
  explicitly: appended to every layout of its role as a new achievement, or as an alternative wording of a recorded
  statement with the same achievements, or not at all.

Nothing here approves anything by itself.
"""

from __future__ import annotations

import copy
import re
from typing import Any, Literal

from internpilot.cv.registry import text_sha256

Kind = Literal["statement", "summary"]
_COLLECTION = {"statement": "statements", "summary": "summaries"}
_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.+\-]{0,63}$")


class DraftError(ValueError):
    """The draft or the approval cannot be recorded (the message names the reason, never the text)."""


def _entry(data: dict[str, Any], kind: Kind, entry_id: str) -> dict[str, Any]:
    found: list[dict[str, Any]] = [e for e in data.get(_COLLECTION[kind], []) if e.get("id") == entry_id]
    if not found:
        raise DraftError(f"no {kind} {entry_id} in this registry")
    return found[0]


def _traceability(entry: dict[str, Any], fact_ids: tuple[str, ...], note: str | None) -> None:
    if fact_ids:
        entry["evidence_fact_ids"] = list(dict.fromkeys([*entry.get("evidence_fact_ids", []), *fact_ids]))
    if note is not None and note.strip():
        entry["evidence_note"] = note.strip()


def add_draft(data: dict[str, Any], *, kind: Kind, entry_id: str, text: str, source: dict[str, Any],
              owner: str | None = None, atoms: tuple[str, ...] = (), tags: tuple[str, ...] = (),
              evidence_fact_ids: tuple[str, ...] = (), evidence_note: str | None = None) -> dict[str, Any]:
    """A new registry dict with the drafted entry appended as pending review."""
    if not _ID.match(entry_id):
        raise DraftError("the id must be 1 to 64 letters, digits or . _ + -")
    if text != text.strip() or not text:
        raise DraftError("the text must not start or end with white space")
    if not evidence_fact_ids and not (evidence_note or "").strip():
        raise DraftError("a draft needs traceable facts: evidence fact ids or an evidence note naming the record")
    out = copy.deepcopy(data)
    ids = {e.get("id") for coll in ("statements", "summaries", "skill_blocks") for e in out.get(coll, [])}
    if entry_id in ids:
        raise DraftError(f"the id {entry_id} is already taken")
    sources = out.setdefault("sources", [])
    existing = next((a for a in sources if a.get("id") == source.get("id")), None)
    if existing is None:
        sources.append({"id": source["id"], "label": source["label"], "kind": "draft", "dated": source["dated"]})
    elif existing.get("kind") != "draft":
        raise DraftError(f"source {source.get('id')} exists and is not a draft source")
    entry: dict[str, Any] = {"id": entry_id, "tags": list(tags), "sources": [str(source["id"])], "status": "pending_review"}
    if kind == "statement":
        if not owner or not atoms:
            raise DraftError("a drafted statement names its role or project (owner) and its achievements (atoms)")
        entry.update(owner=owner, text=text, atoms=list(atoms))
    else:
        entry["text"] = text
    _traceability(entry, evidence_fact_ids, evidence_note)
    out.setdefault(_COLLECTION[kind], []).append(entry)
    return out


Placement = str      # "none", "append" or "variant-of:<statement id>"


def _place(out: dict[str, Any], entry: dict[str, Any], placement: Placement) -> None:
    sid, owner = str(entry["id"]), str(entry["owner"])
    layouts: list[list[str]] = out.get("layouts", {}).get(owner, [])
    if any(sid in alt for alt in layouts):
        raise DraftError(f"statement {sid} is already placed in a layout")
    by_id = {s["id"]: s for s in out.get("statements", [])}
    if placement == "append":
        recorded = {a for alt in layouts for i in alt for a in by_id[i]["atoms"]}
        if recorded & set(entry["atoms"]):
            raise DraftError("the statement restates recorded achievements; place it as a variant-of a statement instead")
        for alt in layouts:
            alt.append(sid)
        return
    base = placement.removeprefix("variant-of:")
    if base == placement or base not in by_id or by_id[base]["owner"] != owner:
        raise DraftError("placement must be none, append or variant-of:<a statement of the same role or project>")
    if sorted(by_id[base]["atoms"]) != sorted(entry["atoms"]):
        raise DraftError(f"a variant states exactly the achievements of {base}")
    added = [[sid if i == base else i for i in alt] for alt in layouts if base in alt]
    if not added:
        raise DraftError(f"{base} is in no layout of {owner}")
    layouts.extend(alt for alt in added if alt not in layouts)


def approve_text(data: dict[str, Any], *, kind: Kind, entry_id: str, owner_name: str, approved_on: str,
                 expect_text_sha256: str, placement: Placement = "none", evidence_fact_ids: tuple[str, ...] = (),
                 evidence_note: str | None = None) -> dict[str, Any]:
    """A new registry dict where the entry carries the owner's exact-text approval and is approved."""
    out = copy.deepcopy(data)
    entry = _entry(out, kind, entry_id)
    actual = text_sha256(str(entry.get("text", "")))
    if expect_text_sha256 != actual:
        raise DraftError("the SHA-256 the owner approved is not the SHA-256 of the entry's text now; nothing approved")
    if entry.get("status") == "approved" and entry.get("approval"):
        raise DraftError(f"{kind} {entry_id} already carries an approval")
    _traceability(entry, evidence_fact_ids, evidence_note)
    entry["approval"] = {"owner": owner_name, "approved_on": approved_on, "text_sha256": actual}
    entry["status"] = "approved"
    if kind == "statement" and placement != "none":
        _place(out, entry, placement)
    elif kind == "summary" and placement != "none":
        raise DraftError("a summary is not placed in a layout; use --place none")
    return out


def describe(entry: dict[str, Any], show_text: bool = False) -> dict[str, Any]:
    """The entry for printing. The text itself is shown only on request; its length and SHA-256 always are."""
    shown = dict(entry)
    text = str(entry.get("text", ""))
    if not show_text:
        shown["text"] = f"<{len(text)} characters; read the file to see it>"
    shown["text_sha256"] = text_sha256(text)
    return shown
