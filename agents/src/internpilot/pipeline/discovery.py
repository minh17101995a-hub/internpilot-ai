"""From a read-only source run to the daily run's postings, with closure detection (InternPilot 2.0, P4.1).

The adapters (sources.greenhouse, sources.lever) stay the only discovery implementation; this module only converts
their records. A job that a COMPLETE listing no longer shows is passed on as not listed, so the daily run closes it; a
failed, blocked or incomplete run closes nothing and is simply tried again on the next run (the HTTP client already
retries transient errors a bounded number of times within a run). Nothing here fetches anything.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from internpilot.pipeline.run import DiscoveredPosting, Store
from internpilot.sources.base import SourceRunResult
from internpilot.text import location_signal

_CLOSED_STATES = {"CLOSED"}


@dataclass
class DiscoveryOutcome:
    postings: list[DiscoveredPosting] = field(default_factory=list)
    listed: int = 0
    not_listed: int = 0
    listing_complete: bool = False
    notes: list[str] = field(default_factory=list)


def _posting(rec: dict[str, Any], provider: str) -> DiscoveredPosting:
    loc = rec.get("location")
    return DiscoveredPosting(employer=str(rec["company"]), title=str(rec["title"]), url=str(rec["original_url"]),
                             location=loc, location_signal=location_signal(loc or ""), requisition_id=str(rec["external_job_id"]),
                             description=rec.get("description_text") or None, listed=True,
                             internship_type=str(rec.get("internship_type") or "unknown"), source=f"{provider}_api")


def postings_from_run(result: SourceRunResult, store: Store | None = None, key_prefix: str | None = None) -> DiscoveryOutcome:
    """Postings for run_daily from one source run. `key_prefix` (e.g. "greenhouse:acme:") selects the stored
    opportunities that belong to this source, for closure detection; without it nothing is ever closed."""
    out = DiscoveryOutcome()
    provider = result.provider
    if result.status not in ("ok", "partial"):
        out.notes.append(f"{result.source_id}: source run {result.status} ({result.error_code or 'no code'}); "
                         "nothing is closed and the source is tried again on the next run")
        return out
    seen: set[str] = set()
    for rec in result.items:
        key = str(rec["canonical_key"])
        if key in seen:
            continue                                  # the same job twice in one response: one posting
        seen.add(key)
        out.postings.append(_posting(rec, provider))
    out.listed = len(out.postings)
    complete = result.listing_complete if result.listing_complete is not None else result.status == "ok"
    out.listing_complete = bool(complete)
    if not complete:
        out.notes.append(f"{result.source_id}: listing incomplete; jobs it did not show are not treated as closed")
        return out
    if store is None or not key_prefix:
        return out
    for key, opp in sorted(store.opportunities.items()):
        if key.startswith(key_prefix) and key not in seen and opp.state not in _CLOSED_STATES:
            out.postings.append(DiscoveredPosting(employer=opp.employer, title=opp.title, url=opp.url, listed=False,
                                                  source=f"{provider}_api"))
            out.not_listed += 1
    return out


def merge_postings(*groups: Iterable[DiscoveredPosting]) -> list[DiscoveredPosting]:
    """Postings from several sources in order; the daily run collapses duplicates by job identity."""
    return [p for g in groups for p in g]
