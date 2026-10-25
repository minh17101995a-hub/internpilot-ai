"""Discovery pipeline: adapters → schema validation → idempotent persistence → run record. No model calls, no submissions.

Invariants (docs/03_DATA_MODEL.md INV-08, docs/02 "Job identity and freshness"):
- a failed/blocked source never deletes, closes or stales jobs;
- jobs are keyed by (owner_id, source_id, external_job_id); re-seeing a job updates last_seen_at and content, never duplicates;
- a job becomes `stale` only after STALE_AFTER_MISSES consecutive *successful* scans of its source in which it was absent;
- `closed` is never set here (requires observed closure, a later phase).
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import psycopg
from psycopg.rows import tuple_row

from .config import Settings
from .net import SafeHttpClient
from .sources import LIVE_PROVIDERS, REGISTRY, SourceConfig, SourceRunResult
from .text import location_signal, sha256_text

STALE_AFTER_MISSES = 3


@dataclass
class SourceSummary:
    source_id: str
    provider: str
    site_token: str
    status: str
    fetched: int = 0
    inserted: int = 0
    updated: int = 0
    unchanged: int = 0
    invalid: int = 0
    cross_source_duplicates: int = 0
    staled: int = 0
    error_code: str | None = None
    error_message: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return self.__dict__.copy()


@dataclass
class ScanSummary:
    run_id: uuid.UUID
    status: str
    sources: list[SourceSummary] = field(default_factory=list)
    reused: bool = False

    def as_dict(self) -> dict[str, Any]:
        return {
            "run_id": str(self.run_id),
            "status": self.status,
            "reused": self.reused,
            "sources": [s.as_dict() for s in self.sources],
        }


def _utcnow() -> datetime:
    return datetime.now(UTC)


def run_scan(
    conn: psycopg.Connection[Any],
    settings: Settings,
    owner_id: uuid.UUID,
    kind: str,
    run_key: str,
    client: SafeHttpClient | None = None,
    now: datetime | None = None,
) -> ScanSummary:
    """Idempotent per (owner_id, run_key). Commits nothing itself; the caller owns the transaction boundary."""
    now = now or _utcnow()
    client = client or SafeHttpClient(allowlist=settings.egress_allowlist)
    cur = conn.cursor(
        row_factory=tuple_row
    )  # positional rows regardless of the connection's row factory
    with conn.transaction():
        row = cur.execute(
            """insert into public.agent_runs(owner_id, run_type, status, idempotency_key, started_at)
               values (%s, %s, 'running', %s, %s)
               on conflict (owner_id, idempotency_key) where idempotency_key is not null do nothing
               returning id""",
            (owner_id, kind, run_key, now),
        ).fetchone()
    if row is None:
        existing = cur.execute(
            "select id, status from public.agent_runs where owner_id=%s and idempotency_key=%s",
            (owner_id, run_key),
        ).fetchone()
        assert existing is not None
        return ScanSummary(run_id=existing[0], status=existing[1], reused=True)
    run_id: uuid.UUID = row[0]

    sources = cur.execute(
        "select id, provider, site_token, config from public.job_sources where owner_id=%s and enabled order by created_at",
        (owner_id,),
    ).fetchall()
    summaries: list[SourceSummary] = []
    for sid, provider, token, config in sources:
        # descriptions already stored for this source, with the source `updated_at` they were obtained at
        known = {
            str(ext): upd
            for ext, upd in cur.execute(
                "select external_job_id, raw_metadata->>'jd_source_updated_at' from public.jobs "
                "where owner_id=%s and source_id=%s and description_sha256 is not null",
                (owner_id, sid),
            ).fetchall()
        }
        src = SourceConfig(str(sid), provider, token, config or {}, known_descriptions=known)
        summary = SourceSummary(str(sid), provider, token, "failed")
        adapter = REGISTRY.get(provider)
        if adapter is None:
            summary.status, summary.error_code, summary.error_message = (
                "blocked",
                "SOURCE_BLOCKED",
                f"no adapter for provider {provider}",
            )
            result = SourceRunResult(
                str(sid),
                provider,
                now,
                "blocked",
                error_code=summary.error_code,
                error_message=summary.error_message,
            )
        elif provider in LIVE_PROVIDERS and not settings.ENABLE_REAL_JOB_FETCH:
            summary.status, summary.error_code, summary.error_message = (
                "blocked",
                "SOURCE_BLOCKED",
                "ENABLE_REAL_JOB_FETCH=false (fixture-first policy)",
            )
            result = SourceRunResult(
                str(sid),
                provider,
                now,
                "blocked",
                error_code=summary.error_code,
                error_message=summary.error_message,
            )
        else:
            try:
                result = adapter.discover(src, client, now)
            except Exception as e:  # noqa: BLE001 - adapter bug must not kill the run; it is recorded
                result = SourceRunResult(
                    str(sid),
                    provider,
                    now,
                    "failed",
                    error_code="ADAPTER_ERROR",
                    error_message=f"{type(e).__name__}: {e}"[:200],
                )
        try:
            with conn.transaction():
                _persist_source_result(conn, cur, owner_id, run_id, src, result, summary, now)
        except psycopg.Error as e:
            summary.status, summary.error_code, summary.error_message = (
                "failed",
                "PERSIST_ERROR",
                str(e).splitlines()[0][:200],
            )
            with conn.transaction():
                conn.execute(
                    "update public.job_sources set last_checked_at=%s, last_status='failed', last_error=%s, last_run_id=%s where id=%s",
                    (now, summary.error_message, run_id, sid),
                )
        summaries.append(summary)

    statuses = {s.status for s in summaries}
    if not summaries or statuses == {"ok"}:
        run_status = "success"
    elif statuses <= {"failed", "blocked"}:
        run_status = "failed"
    else:
        run_status = "partial"
    with conn.transaction():
        cur.execute(
            "update public.agent_runs set status=%s, finished_at=%s, source_summary=%s::jsonb, result_summary=%s::jsonb, errors=%s::jsonb where id=%s",
            (
                run_status,
                _utcnow(),
                json.dumps({s.source_id: s.as_dict() for s in summaries}),
                json.dumps(
                    {
                        "kind": kind,
                        "sources": len(summaries),
                        "inserted": sum(s.inserted for s in summaries),
                        "updated": sum(s.updated for s in summaries),
                        "staled": sum(s.staled for s in summaries),
                    }
                ),
                json.dumps(
                    [
                        {"source_id": s.source_id, "code": s.error_code, "message": s.error_message}
                        for s in summaries
                        if s.error_code
                    ]
                ),
                run_id,
            ),
        )
        cur.execute(
            "insert into public.audit_events(owner_id, actor, event_type, entity_type, entity_id, metadata) values (%s,'worker','scan_completed','agent_run',%s,%s::jsonb)",
            (
                owner_id,
                run_id,
                json.dumps(
                    {
                        "kind": kind,
                        "status": run_status,
                        "sources": [
                            {
                                "provider": s.provider,
                                "status": s.status,
                                "inserted": s.inserted,
                                "updated": s.updated,
                            }
                            for s in summaries
                        ],
                    }
                ),
            ),
        )
    return ScanSummary(run_id=run_id, status=run_status, sources=summaries)


def _persist_source_result(
    conn: psycopg.Connection[Any],
    cur: psycopg.Cursor[Any],
    owner_id: uuid.UUID,
    run_id: uuid.UUID,
    src: SourceConfig,
    result: SourceRunResult,
    summary: SourceSummary,
    now: datetime,
) -> None:
    summary.status = result.status
    summary.fetched = result.fetched
    summary.invalid = len(result.invalid)
    summary.error_code, summary.error_message = result.error_code, result.error_message
    seen: list[str] = []
    for rec in result.items:
        desc = rec.get("description_text")
        sha = sha256_text(desc)
        try:
            with conn.transaction():
                row = cur.execute(
                    """insert into public.jobs(owner_id, source_id, external_job_id, canonical_key, employer, title, location, original_url,
                                               description_text, description_sha256, status, internship_type, first_seen_at, last_seen_at, raw_metadata, consecutive_misses)
                       values (%(o)s, %(s)s, %(e)s, %(k)s, %(co)s, %(t)s, %(l)s, %(u)s, %(d)s, %(sha)s, 'open', %(it)s, %(now)s, %(now)s, %(meta)s::jsonb, 0)
                       on conflict (owner_id, source_id, external_job_id) do update set
                         title = excluded.title, location = excluded.location, original_url = excluded.original_url,
                         -- a record without a description never erases one stored earlier (listing-only rescans)
                         description_text = case
                           when excluded.description_sha256 is null then public.jobs.description_text
                           when public.jobs.description_sha256 is distinct from excluded.description_sha256 then excluded.description_text
                           else public.jobs.description_text end,
                         description_sha256 = coalesce(excluded.description_sha256, public.jobs.description_sha256),
                         internship_type = excluded.internship_type,
                         status = case when public.jobs.status = 'closed' then 'closed' else 'open' end,
                         last_seen_at = excluded.last_seen_at, consecutive_misses = 0,
                         raw_metadata = case
                           when excluded.description_sha256 is null and public.jobs.description_sha256 is not null
                           then excluded.raw_metadata || jsonb_build_object(
                                  'jd_preserved', true,
                                  'jd_source_updated_at', public.jobs.raw_metadata->'jd_source_updated_at',
                                  'limitations', jsonb_build_array(
                                    'description kept from an earlier scan; not refreshed in this run ('
                                    || coalesce(excluded.raw_metadata->>'jd_status', 'not provided') || ')'))
                           else excluded.raw_metadata end
                       returning (xmax = 0) as inserted, (description_sha256 is not distinct from %(sha)s and title = %(t)s) as same""",
                    {
                        "o": owner_id,
                        "s": src.id,
                        "e": rec["external_job_id"],
                        "k": rec["canonical_key"],
                        "co": rec["company"],
                        "t": rec["title"],
                        "l": rec.get("location"),
                        "u": rec["original_url"],
                        "d": desc,
                        "sha": sha,
                        "it": rec["internship_type"],
                        "now": now,
                        "meta": json.dumps(
                            {
                                "limitations": rec.get("limitations", []),
                                "provider": rec["source"]["provider"],
                                # explicit-evidence Singapore signal for discovery triage; never eligibility
                                "location_signal": location_signal(rec.get("location")),
                                **result.meta.get(rec["external_job_id"], {}),
                            }
                        ),
                    },
                ).fetchone()
        except psycopg.errors.UniqueViolation:
            # same canonical_key already known under another source: not a new job, not an error
            summary.cross_source_duplicates += 1
            continue
        seen.append(rec["external_job_id"])
        if row is not None and row[0]:
            summary.inserted += 1
        else:
            summary.updated += 1
    listing_complete = (
        result.listing_complete if result.listing_complete is not None else result.status == "ok"
    )
    if listing_complete and result.status in ("ok", "partial"):
        # only a scan whose listing is complete may count a job as missing (a Greenhouse fallback run can be
        # `partial` because some descriptions were not fetched while its listing is complete)
        if seen:
            cur.execute(
                "update public.jobs set consecutive_misses = consecutive_misses + 1 where owner_id=%s and source_id=%s and status='open' and not (external_job_id = any(%s))",
                (owner_id, src.id, seen),
            )
        else:
            cur.execute(
                "update public.jobs set consecutive_misses = consecutive_misses + 1 where owner_id=%s and source_id=%s and status='open'",
                (owner_id, src.id),
            )
        staled = cur.execute(
            "update public.jobs set status='stale' where owner_id=%s and source_id=%s and status='open' and consecutive_misses >= %s returning id",
            (owner_id, src.id, STALE_AFTER_MISSES),
        ).fetchall()
        summary.staled = len(staled)
    cur.execute(
        "update public.job_sources set last_checked_at=%s, last_status=%s, last_error=%s, last_run_id=%s where id=%s",
        (
            now,
            result.status,
            (
                f"{result.error_code}: {result.error_message}"
                if result.error_code
                # a partial run without a contract error code still records why it is partial
                else (result.error_message if result.status != "ok" else None)
            ),
            run_id,
            src.id,
        ),
    )
    cur.execute(
        "insert into public.audit_events(owner_id, actor, event_type, entity_type, entity_id, metadata) values (%s,'worker','source_scanned','job_source',%s,%s::jsonb)",
        (
            owner_id,
            src.id,
            json.dumps(
                {
                    "run_id": str(run_id),
                    "provider": src.provider,
                    "status": result.status,
                    "fetched": result.fetched,
                    "inserted": summary.inserted,
                    "updated": summary.updated,
                    "invalid": summary.invalid,
                    "staled": summary.staled,
                    "error_code": result.error_code,
                    "note": (result.error_message or "")[:500] or None,
                    "listing_complete": listing_complete,
                }
            ),
        ),
    )
