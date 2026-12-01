"""Preview, read only, what career positioning would plan for each posting next to its current CV (report 55, s. 29).

    python -m internpilot.cli.preview_positioning --postings private/internpilot2/c2_postings.json \\
        --profile private/internpilot2/<profile>.json --registry private/internpilot2/evidence_registry.json \\
        --state private/internpilot2/c2_run/<stamp>/state.json --now 2026-11-27T09:00:00+08:00 [--resolutions <file>]

Run from a frozen export, add --root <repository folder>. Every input must be inside the repository's git-ignored
private/ directory. Nothing is written, rendered or sent: each posting is screened and planned in memory, and the
current CV is read from the latest valid version's private record next to the state file (its cv/ folder).

The output (JSON on stdout) holds positions, job keys, registry ids, tags and counts, never CV text. It is private
(job keys name employers): keep it out of git.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from internpilot.cli.daily_run import load_postings
from internpilot.cv.preview import preview
from internpilot.cv.registry import RegistryError, load_registry
from internpilot.cv.tailor import JobTarget
from internpilot.pipeline.identity import job_identity
from internpilot.pipeline.resolutions import ResolutionError, ResolutionSet
from internpilot.pipeline.run import Store, _positioning_of, _previous, _tool_terms
from internpilot.privacy import PrivatePathError, private_path
from internpilot.screening.decision import Posting, screen
from internpilot.screening.profile import ProfileError, load_profile
from internpilot.screening.relevance import FAMILIES as SCREEN_FAMILIES
from internpilot.screening.relevance import terms_for_cv

REPO = Path(__file__).resolve().parents[4]


def main(argv: list[str] | None = None, root: Path | None = None) -> int:
    repo = root or REPO
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--root", help="the repository folder whose private/ holds the files; needed from a frozen export")
    for name in ("postings", "profile", "registry", "state"):
        ap.add_argument(f"--{name}", required=True)
    ap.add_argument("--resolutions", help="the owner's resolutions file, inside private/ (optional)")
    ap.add_argument("--now", required=True, help="the screening time, with a UTC offset (e.g. 2026-11-27T09:00:00+08:00)")
    a = ap.parse_args(argv)
    if a.root:
        repo = Path(a.root).resolve()
    private_dir = repo / "private"
    now = datetime.fromisoformat(a.now)
    if now.tzinfo is None:
        print("REFUSED: --now needs a UTC offset")
        return 2
    try:
        postings = load_postings(private_path(a.postings, private_dir, must_exist=True))
        profile = load_profile(private_path(a.profile, private_dir, must_exist=True))
        registry = load_registry(private_path(a.registry, private_dir, must_exist=True))
        state_path = private_path(a.state, private_dir, must_exist=True)
        resolutions = ResolutionSet.load(private_path(a.resolutions, private_dir, must_exist=True)) if a.resolutions else None
    except (PrivatePathError, ProfileError, RegistryError, ResolutionError, ValueError, OSError) as e:
        msg = str(e)
        print(msg if msg.startswith("REFUSED") else f"REFUSED: {msg}")
        return 2
    store = Store.load(state_path)
    evidence = profile.evidence(registry)
    rows: list[dict[str, Any]] = []
    for n, p in enumerate(postings, 1):
        desc = p.description if (p.description or "").strip() else None
        try:
            ident = job_identity(p.employer, p.requisition_id, p.location, p.url)
        except ValueError:
            rows.append({"position": n, "skipped": "no usable https address or employer"})
            continue
        if desc is None:
            rows.append({"position": n, "key": ident.canonical_key, "skipped": "the official description was not read"})
            continue
        sha = hashlib.sha256(desc.encode()).hexdigest()
        opp = store.opportunities.get(ident.canonical_key)
        posting = Posting(key=ident.canonical_key, employer=p.employer, title=p.title, description=desc, location=p.location,
                          location_signal=p.location_signal, internship_type=p.internship_type, status="open",
                          jd_verified=True, jd_snapshot_sha256=sha, source_url=ident.url,
                          first_seen=opp.first_seen if opp else now.astimezone(UTC).isoformat())
        s = screen(posting, profile, evidence, now, resolutions.matching(ident.canonical_key, sha, "resolve") if resolutions else ())
        family = s.relevance.family if s.relevance.family in SCREEN_FAMILIES else "general"
        target = JobTarget(job_key=ident.canonical_key, employer=p.employer, title=p.title, family=family,
                           terms={**terms_for_cv(s.relevance), **_tool_terms(s.needs)}, jd_snapshot_sha256=sha,
                           positioning=_positioning_of(posting, s))
        previous = _previous(opp, state_path.parent / "cv") if opp else ()
        rows.append({"position": n, "key": ident.canonical_key, "state": opp.state if opp else None,
                     "eligibility": s.eligibility, "score": s.relevance.score, **preview(registry, target, previous)})
    print(json.dumps({"registry_version": registry.registry_version, "registry_sha256": registry.sha256(),
                      "profile_sha256": profile.sha256(), "postings": rows,
                      "note": "Read only: nothing was written, rendered or sent. Private: keep it out of git."},
                     indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
