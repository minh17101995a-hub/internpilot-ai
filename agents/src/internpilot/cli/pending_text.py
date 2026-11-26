"""Add a drafted summary or statement as pending, or record the owner's exact-text approval (report 55, section 29).

    python -m internpilot.cli.pending_text draft --registry private/internpilot2/evidence_registry.json \\
        --kind statement --id <id> --owner <role or project key> --atoms <a,b> --text-file private/<draft>.txt \\
        --evidence-note "<the record it rests on>" --source-id <draft source id> --source-label "<label>" \\
        --source-dated 2026-11-27 [--write --out private/internpilot2/<new registry file> --registry-version <new version>]

    python -m internpilot.cli.pending_text approve --registry private/internpilot2/<registry file> --kind statement \\
        --id <id> --owner-name <owner> --approved-on 2026-11-27 --expect-text-sha <the SHA-256 the owner approved> \\
        --place append|variant-of:<statement id>|none [--write --out private/internpilot2/<new file> --registry-version <v>]

Run from a frozen export, add --root <repository folder>. Every file must be inside the repository's git-ignored
private/ directory. The text is read from a file (never from the command line) and is not printed unless --show-text
is given; its length and SHA-256 always are. Without --write nothing is written. With --write a new registry file is
written (it must not exist yet), only after the result validates; the input file is never changed.

Nothing is approved automatically: `approve` refuses unless --expect-text-sha equals the SHA-256 of the entry's text.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from internpilot.cv.drafts import DraftError, add_draft, approve_text, describe
from internpilot.cv.registry import EvidenceRegistry
from internpilot.privacy import PrivatePathError, private_path

REPO = Path(__file__).resolve().parents[4]


def _ids(arg: str | None) -> tuple[str, ...]:
    return tuple(x.strip() for x in (arg or "").split(",") if x.strip())


def _write_new(path: Path, data: dict[str, Any]) -> str:
    """Write a new file without ever replacing one: a temporary file, then a hard link that fails if the name exists."""
    body = json.dumps(data, indent=1, ensure_ascii=False) + "\n"
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".registry_", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(body)
        os.link(tmp, path)
    finally:
        os.unlink(tmp)
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def _validated(data: dict[str, Any]) -> EvidenceRegistry:
    try:
        return EvidenceRegistry.model_validate(data)
    except ValidationError as e:
        problems = "; ".join(f"{'/'.join(str(x) for x in err['loc']) or '$'}: {err['msg']}" for err in e.errors()[:8])
        raise DraftError(f"the result would not validate: {problems}") from None


def main(argv: list[str] | None = None, root: Path | None = None) -> int:
    repo = root or REPO
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="action", required=True)
    for name in ("draft", "approve"):
        p = sub.add_parser(name)
        p.add_argument("--root", help="the repository folder whose private/ holds the files; needed from a frozen export")
        p.add_argument("--registry", required=True, help="the registry file, inside private/ (read only)")
        p.add_argument("--kind", required=True, choices=("statement", "summary"))
        p.add_argument("--id", required=True, help="the entry id")
        p.add_argument("--evidence-fact-ids", help="comma-separated fact ids the text rests on")
        p.add_argument("--evidence-note", help="a note naming the record the text rests on")
        p.add_argument("--show-text", action="store_true", help="print the text too (it is private)")
        p.add_argument("--write", action="store_true", help="write the result as a new registry file")
        p.add_argument("--out", help="with --write: the new registry file, inside private/; it must not exist")
        p.add_argument("--registry-version", help="with --write: the new registry version (must differ)")
    d = sub.choices["draft"]
    d.add_argument("--text-file", required=True, help="the drafted text, inside private/ (one trailing newline is dropped)")
    d.add_argument("--owner", help="statement: the role or project key")
    d.add_argument("--atoms", help="statement: comma-separated achievement ids it states")
    d.add_argument("--tags", help="comma-separated planning tags")
    d.add_argument("--source-id", required=True, help="the draft source (added when new)")
    d.add_argument("--source-label", default="Drafted for the owner's exact-text approval")
    d.add_argument("--source-dated", help="YYYY-MM-DD, needed when the source is new")
    a = sub.choices["approve"]
    a.add_argument("--owner-name", required=True)
    a.add_argument("--approved-on", required=True, help="YYYY-MM-DD")
    a.add_argument("--expect-text-sha", required=True, help="the SHA-256 of the exact text the owner approved")
    a.add_argument("--place", default="none", help="statement: none, append or variant-of:<statement id>")
    args = ap.parse_args(argv)
    if args.root:
        repo = Path(args.root).resolve()
    try:
        reg_path = private_path(args.registry, repo / "private", must_exist=True)
        data: dict[str, Any] = json.loads(reg_path.read_text(encoding="utf-8"))
        before = _validated(data)
        if args.action == "draft":
            text_path = private_path(args.text_file, repo / "private", must_exist=True)
            text = text_path.read_text(encoding="utf-8").removesuffix("\n")
            known = {s.id for s in before.sources}
            if args.source_id not in known and not args.source_dated:
                raise DraftError("a new draft source needs --source-dated")
            out = add_draft(data, kind=args.kind, entry_id=args.id, text=text, owner=args.owner, atoms=_ids(args.atoms),
                            tags=_ids(args.tags), evidence_fact_ids=_ids(args.evidence_fact_ids),
                            evidence_note=args.evidence_note,
                            source={"id": args.source_id, "label": args.source_label, "dated": args.source_dated or ""})
        else:
            out = approve_text(data, kind=args.kind, entry_id=args.id, owner_name=args.owner_name,
                               approved_on=args.approved_on, expect_text_sha256=args.expect_text_sha, placement=args.place,
                               evidence_fact_ids=_ids(args.evidence_fact_ids), evidence_note=args.evidence_note)
        if args.write:
            if not args.out or not args.registry_version:
                raise DraftError("--write needs --out and --registry-version")
            if args.registry_version == data.get("registry_version"):
                raise DraftError("the new registry version must differ from the current one")
            out["registry_version"] = args.registry_version
        after = _validated(out)
        entry = next(e for e in out["statements" if args.kind == "statement" else "summaries"] if e["id"] == args.id)
        report: dict[str, Any] = {"action": args.action, "entry": describe(entry, args.show_text),
                                  "registry_version_in": before.registry_version, "registry_sha256_in": before.sha256(),
                                  "written": False}
        if args.action == "draft":
            report["approval_template"] = {"owner": "<owner>", "approved_on": "<YYYY-MM-DD>",
                                           "text_sha256": report["entry"]["text_sha256"]}
        if args.write:
            out_path = private_path(args.out, repo / "private")
            if out_path.exists() or out_path == reg_path:
                raise DraftError(f"{out_path.name} already exists; choose a new file name")
            report.update(written=True, out_file=out_path.name, out_file_sha256=_write_new(out_path, out),
                          registry_version_out=after.registry_version, registry_sha256_out=after.sha256())
    except (PrivatePathError, DraftError, ValueError, OSError) as e:
        msg = str(e)
        print(msg if msg.startswith("REFUSED") else f"REFUSED: {msg}")
        return 2
    print(json.dumps(report, indent=1, ensure_ascii=False))
    if not args.write:
        print("not written: pass --write --out <new file> --registry-version <new version> to write a new registry file")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
