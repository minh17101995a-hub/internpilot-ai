"""Discovery pipeline: adapters → schema validation → idempotent persistence → run record. No model calls, no submissions.

Invariants (docs/03_DATA_MODEL.md INV-08, docs/02 "Job identity and freshness"):
- a failed/blocked source never deletes, closes or stales jobs;
- jobs are keyed by (owner_id, source_id, external_job_id); re-seeing a job updates last_seen_at and content, never duplicates;
- a job becomes `stale` only after STALE_AFTER_MISSES consecutive *successful* scans of its source in which it was absent;
- `closed` is never set here (requires observed closure, a later phase).
"""

from __future__ import annotations

import json
import time
import uuid
from collections.abc import Callable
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
# Only generated fixtures are synthetic. Manually added jobs are NOT synthetic by default: a future controlled workflow
# will let the owner verify genuine manual opportunities (P3 must exclude synthetic and unverified manual records).
SYNTHETIC_PROVIDERS = frozenset({"fixture"})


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
    discover_ms: int = 0  # fetching + parsing (network for live providers)
    persist_ms: int = 0  # database writes for this source
    duration_ms: int = 0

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
    on_source_done: Callable[[uuid.UUID, list[SourceSummary]], None] | None = None,
) -> ScanSummary:
    """Idempotent per (owner_id, run_key). Commits nothing itself; the caller owns the transaction boundary.

    `on_source_done(run_id, summaries_so_far)` is called after each source's results are written (inside the
    caller's transaction). The worker uses it to commit per source, record progress and extend its lease, so a long
    scan leaves durable, truthful evidence even if it is interrupted later."""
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
        t_start = time.monotonic()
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
        elif provider in LIVE_PROVIDERS and not settings.live_reads_allowed:
            summary.status, summary.error_code, summary.error_message = (
                "blocked",
                "SOURCE_BLOCKED",
                (f"live reads are off: WORKER_MODE={settings.WORKER_MODE}, "
                 f"ENABLE_REAL_JOB_FETCH={str(settings.ENABLE_REAL_JOB_FETCH).lower()} (fixture-first policy)"),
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
        t_discovered = time.monotonic()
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
        t_end = time.monotonic()
        summary.discover_ms = int((t_discovered - t_start) * 1000)
        summary.persist_ms = int((t_end - t_discovered) * 1000)
        summary.duration_ms = int((t_end - t_start) * 1000)
        summaries.append(summary)
        if on_source_done is not None:
            on_source_done(run_id, summaries)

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


UPSERT_JOB_SQL = """insert into public.jobs(owner_id, source_id, external_job_id, canonical_key, employer, title, location, original_url,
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
                       returning (xmax = 0) as inserted, (description_sha256 is not distinct from %(sha)s and title = %(t)s) as same"""
UPSERT_CHUNK = 500


def _upsert_params(
    owner_id: uuid.UUID,
    src: SourceConfig,
    rec: dict[str, Any],
    result: SourceRunResult,
    now: datetime,
) -> dict[str, Any]:
    desc = rec.get("description_text")
    sha = sha256_text(desc)
    return {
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
                # explicit flag for downstream phases (P3 must never evaluate synthetic records as real jobs)
                "synthetic": rec["source"]["provider"] in SYNTHETIC_PROVIDERS,
                # explicit-evidence Singapore signal for discovery triage; never eligibility
                "location_signal": location_signal(rec.get("location")),
                **result.meta.get(rec["external_job_id"], {}),
            }
        ),
    }


def _upsert_batched(
    conn: psycopg.Connection[Any], cur: psycopg.Cursor[Any], batch: list[dict[str, Any]]
) -> list[tuple[str, bool]] | None:
    """Upsert in chunks with executemany (pipelined: one network round trip per chunk instead of ~3 per row).
    Returns [(external_job_id, inserted)] in order, or None if a unique-key race requires the per-row fallback."""
    out: list[tuple[str, bool]] = []
    try:
        with conn.transaction():
            for i in range(0, len(batch), UPSERT_CHUNK):
                chunk = batch[i : i + UPSERT_CHUNK]
                cur.executemany(UPSERT_JOB_SQL, chunk, returning=True)
                j = 0
                while True:
                    row = cur.fetchone()
                    out.append((chunk[j]["e"], bool(row is not None and row[0])))
                    j += 1
                    if not cur.nextset():
                        break
    except psycopg.errors.UniqueViolation:
        return None
    return out


def _upsert_per_row(
    conn: psycopg.Connection[Any],
    cur: psycopg.Cursor[Any],
    batch: list[dict[str, Any]],
    summary: SourceSummary,
) -> list[tuple[str, bool]]:
    out: list[tuple[str, bool]] = []
    for params in batch:
        try:
            with conn.transaction():
                row = cur.execute(UPSERT_JOB_SQL, params).fetchone()
        except psycopg.errors.UniqueViolation:
            summary.cross_source_duplicates += 1
            continue
        out.append((params["e"], bool(row is not None and row[0])))
    return out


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
    rows = [_upsert_params(owner_id, src, rec, result, now) for rec in result.items]
    # the same canonical posting already stored under another source is not a new job, and not an error
    taken: set[str] = set()
    if rows:
        taken = {
            r[0]
            for r in cur.execute(
                "select canonical_key from public.jobs where owner_id=%s and canonical_key = any(%s) and source_id <> %s",
                (owner_id, [r["k"] for r in rows], src.id),
            ).fetchall()
        }
    batch = [r for r in rows if r["k"] not in taken]
    summary.cross_source_duplicates += len(rows) - len(batch)
    outcome = _upsert_batched(conn, cur, batch)
    if (
        outcome is None
    ):  # a concurrent writer raced us on a canonical key: fall back to per-row savepoints
        outcome = _upsert_per_row(conn, cur, batch, summary)
    for ext, inserted in outcome:
        seen.append(ext)
        if inserted:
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
