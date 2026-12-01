"""Print candidate skills blocks that state an owner-confirmed tool, for the owner's approval. Writes nothing.

    python -m internpilot.cli.compose_skill_blocks --registry private/internpilot2/evidence_registry.json --source-id <id>

Run from a frozen export, add --root <repository folder>. The registry is read from the git-ignored private/ tree. The output (JSON on stdout) holds each candidate block, its
exact lines and the SHA-256 an approval record must name. The owner approves the exact lines; only then is a block
added to the private registry, with the approval, as approved (report 55, finding 2).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from internpilot.cv.compose import DEFAULT_WORDING, composition_report
from internpilot.cv.registry import RegistryError, load_registry
from internpilot.privacy import PrivatePathError, private_path

REPO = Path(__file__).resolve().parents[4]


def main(argv: list[str] | None = None, root: Path | None = None) -> int:
    repo = root or REPO
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--root", help="the repository folder whose private/ holds the files (default: this checkout); "
                                   "needed when the tool runs from a frozen export")
    ap.add_argument("--registry", required=True, help="the registry file, inside private/")
    ap.add_argument("--source-id", required=True, help="the owner-confirmed source the candidates cite")
    ap.add_argument("--wording", default=DEFAULT_WORDING, help="the owner's approved wording")
    a = ap.parse_args(argv)
    if a.root:
        repo = Path(a.root).resolve()
    try:
        registry = load_registry(private_path(a.registry, repo / "private", must_exist=True))
        report = composition_report(registry, a.source_id, a.wording)
    except (PrivatePathError, RegistryError, ValueError) as e:
        msg = str(e)
        print(msg if msg.startswith("REFUSED") else f"REFUSED: {msg}")
        return 2
    print(json.dumps(report, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
