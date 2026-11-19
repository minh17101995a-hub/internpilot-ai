"""Worker entry point.

    python -m internpilot.worker --once heartbeat   # record one heartbeat and exit
    python -m internpilot.worker --once drain       # process queued items until empty, then exit
    python -m internpilot.worker --loop             # poll forever (container default)

Handles `heartbeat` and the scan kinds. Every other kind is marked failed with NOT_IMPLEMENTED so nothing is silently
lost. No model calls happen in this module; outbound network happens only inside scan adapters (GET-only client).

Reliability (P2 recovery, after the 2026-10-26 interrupted live scan):
- each attempt of a scan work item gets its own agent_runs row (`run:<item>:a<attempt>`); earlier attempts that never
  finished are closed as `failed` (INTERRUPTED), never reused and never reported as success;
- progress is committed after every source (source_summary updated) and the lease is extended at the same time; a
  worker that has lost its lease stops and does not complete or fail the item (fencing);
- at most one scan per owner runs at a time (session advisory lock);
- SIGTERM / Ctrl-C mark the current run `failed` and the item `dead` (no implicit retry of an interrupted scan).
"""

from __future__ import annotations

import _thread
import argparse
import json
import logging
import os
import re
import signal
import sys
import threading
import time
import urllib.parse
from collections.abc import Callable
from datetime import UTC
from typing import Any, Self

import psycopg

from . import db, scheduler
from .config import Settings, load_settings
from .scan import ScanSummary, SourceSummary, run_scan

log = logging.getLogger("internpilot.worker")

Handler = Callable[[Any, Settings, db.WorkItem], None]


class WorkerInterrupted(BaseException):
    """Raised by the SIGTERM handler (and used for Ctrl-C): record truthfully, then stop; never retry implicitly.

    A BaseException (like KeyboardInterrupt) so generic `except Exception` handlers — e.g. the per-adapter error
    isolation in scan.run_scan — cannot swallow a shutdown request."""


class LeaseLost(Exception):
    """This worker no longer owns the item (lease expired and was taken over): stop without touching it."""


class ScanBusy(Exception):
    """Another scan for the same owner holds the scan lock; retry later."""


class LeaseHeartbeat:
    """Renews the work item lease from a background thread on its *own* connection (psycopg connections are not
    shared across threads) every WORKER_HEARTBEAT_SECONDS while a scan runs, so a single long source cannot outlive
    the lease. Bounded: once WORKER_SCAN_MAX_SECONDS have elapsed it stops renewing and interrupts the main thread
    (KeyboardInterrupt via _thread.interrupt_main); handle_scan records that as a DEADLINE failure. If a renewal
    finds the lease no longer held by this worker, `lost` is set and the scan stops at the next source boundary.
    Blocking network/database calls are not cut short: the interrupt lands when the current call returns (HTTP
    requests are bounded by the client's timeout and retry limits)."""

    def __init__(
        self,
        dsn: str,
        item_id: Any,
        worker_id: str,
        lease_seconds: int,
        interval: float,
        max_seconds: float,
    ) -> None:
        self.dsn, self.item_id, self.worker_id = dsn, item_id, worker_id
        self.lease_seconds, self.interval, self.max_seconds = lease_seconds, interval, max_seconds
        self.lost = threading.Event()
        self.deadline_hit = threading.Event()
        self._stop = threading.Event()
        self.renewals = 0
        self._thread = threading.Thread(target=self._run, name="lease-heartbeat", daemon=True)

    def __enter__(self) -> Self:
        self._thread.start()
        return self

    def __exit__(self, *_exc: object) -> None:
        self._stop.set()
        self._thread.join(timeout=self.interval + 10)

    def _run(self) -> None:
        started = time.monotonic()
        try:
            conn = db.connect(self.dsn)
        except psycopg.Error:
            log.exception(
                "lease heartbeat could not connect; lease renews only at source boundaries"
            )
            return
        with conn:
            while not self._stop.wait(self.interval):
                if time.monotonic() - started >= self.max_seconds:
                    if self._stop.is_set():
                        return
                    self.deadline_hit.set()
                    log.error(
                        "scan exceeded WORKER_SCAN_MAX_SECONDS=%s; interrupting", self.max_seconds
                    )
                    _thread.interrupt_main()
                    return
                try:
                    if db.extend_lease(conn, self.item_id, self.worker_id, self.lease_seconds):
                        self.renewals += 1
                    else:
                        self.lost.set()
                        log.error(
                            "lease on work_item %s no longer held; heartbeat stopped", self.item_id
                        )
                        return
                except psycopg.Error:
                    log.exception("lease renewal failed; retrying next interval")
                    try:
                        conn.rollback()
                    except psycopg.Error:
                        pass


class _RedactingStream:
    """Wraps stdout/stderr so secrets are replaced *before* bytes reach a log file — a crash or SIGKILL can leave
    a log behind, but never an unredacted one."""

    def __init__(self, stream: Any, secrets: list[str]) -> None:
        self._stream = stream
        self._secrets = secrets

    def write(self, text: str) -> int:
        for secret in self._secrets:
            text = text.replace(secret, "<redacted>")
        return int(self._stream.write(text) or 0)

    def flush(self) -> None:
        self._stream.flush()

    def __getattr__(self, name: str) -> Any:
        return getattr(self._stream, name)


def secret_values(env: dict[str, str] | os._Environ[str] | None = None) -> list[str]:
    """Credential strings to scrub: whole DSN/keys plus the DSN password (raw and percent-decoded)."""
    env = os.environ if env is None else env
    vals: set[str] = set()
    for k in ("SUPABASE_DATABASE_URL", "SUPABASE_SECRET_KEY", "ANTHROPIC_API_KEY"):
        v = (env.get(k) or "").strip()
        if len(v) >= 6:
            vals.add(v)
    dsn = (env.get("SUPABASE_DATABASE_URL") or "").strip()
    pw = None
    if "://" in dsn:
        pw = urllib.parse.urlsplit(dsn).password
    else:
        m = re.search(r"password=(\S+)", dsn)
        pw = m.group(1) if m else None
    if pw:
        for form in (
            pw,
            urllib.parse.unquote(pw),
            urllib.parse.quote(urllib.parse.unquote(pw), safe=""),
        ):
            if len(form) >= 4:
                vals.add(form)
    return sorted(vals, key=len, reverse=True)


def install_redaction() -> None:
    secrets = secret_values()
    if secrets and not isinstance(sys.stdout, _RedactingStream):
        sys.stdout = _RedactingStream(sys.stdout, secrets)
        sys.stderr = _RedactingStream(sys.stderr, secrets)


def _on_sigterm(signum: int, _frame: Any) -> None:
    raise WorkerInterrupted(f"received signal {signum}")


def handle_heartbeat(conn: Any, settings: Settings, item: db.WorkItem) -> None:
    db.record_heartbeat(conn, item.owner_id, settings.WORKER_ID, settings.redacted())


def scan_run_key(item: db.WorkItem) -> str:
    return f"run:{item.id}:a{item.attempts}"


def _fail_run(conn: Any, owner_id: Any, run_key: str, code: str, message: str) -> None:
    conn.execute(
        """update public.agent_runs set status = 'failed', finished_at = now(),
                  errors = errors || jsonb_build_array(jsonb_build_object('code', %s::text, 'message', %s::text))
           where owner_id = %s and idempotency_key = %s and status = 'running'""",
        (code, message[:300], owner_id, run_key),
    )
    conn.commit()


def handle_scan(conn: Any, settings: Settings, item: db.WorkItem) -> None:
    if not db.try_scan_lock(conn, item.owner_id):
        raise ScanBusy("another scan for this owner is in progress")
    run_key = scan_run_key(item)
    try:
        closed = db.fail_unfinished_runs(
            conn,
            item.owner_id,
            item.id,
            run_key,
            "superseded: an earlier attempt of this work item never finished",
        )
        if closed:
            log.warning(
                "closed %s unfinished earlier run(s) of work_item %s as failed", closed, item.id
            )

        heartbeat: LeaseHeartbeat | None = None

        def progress(run_id: Any, summaries: list[SourceSummary]) -> None:
            if heartbeat is not None and heartbeat.lost.is_set():
                raise LeaseLost(f"heartbeat lost the lease on work_item {item.id}")
            conn.execute(
                "update public.agent_runs set source_summary = %s::jsonb, "
                "result_summary = result_summary || %s::jsonb where id = %s",
                (
                    json.dumps({s.source_id: s.as_dict() for s in summaries}),
                    json.dumps({"progress": {"sources_done": len(summaries)}}),
                    run_id,
                ),
            )
            conn.commit()  # durable per-source evidence; earlier sources survive a later interruption
            last = summaries[-1]
            log.info(
                "progress run=%s source=%s:%s status=%s fetched=%s inserted=%s updated=%s error=%s",
                run_id,
                last.provider,
                last.site_token,
                last.status,
                last.fetched,
                last.inserted,
                last.updated,
                last.error_code,
            )
            if not db.extend_lease(
                conn, item.id, settings.WORKER_ID, settings.WORKER_LEASE_SECONDS
            ):
                raise LeaseLost(
                    f"lease on work_item {item.id} no longer held by {settings.WORKER_ID}"
                )

        try:
            if settings.SUPABASE_DATABASE_URL:
                heartbeat = LeaseHeartbeat(
                    settings.SUPABASE_DATABASE_URL,
                    item.id,
                    settings.WORKER_ID,
                    settings.WORKER_LEASE_SECONDS,
                    settings.WORKER_HEARTBEAT_SECONDS,
                    settings.WORKER_SCAN_MAX_SECONDS,
                )
                heartbeat.__enter__()
            try:
                summary: ScanSummary = run_scan(
                    conn,
                    settings,
                    item.owner_id,
                    item.kind,
                    run_key=run_key,
                    on_source_done=progress,
                )
            finally:
                if heartbeat is not None:
                    heartbeat.__exit__()
        except BaseException as exc:
            _safe_rollback(conn)
            deadline = heartbeat is not None and heartbeat.deadline_hit.is_set()
            if deadline:
                code = "DEADLINE"
            elif isinstance(exc, WorkerInterrupted | KeyboardInterrupt):
                code = "INTERRUPTED"
            else:
                code = "ERROR"
            rec = _usable(conn, settings)
            try:
                _fail_run(rec, item.owner_id, run_key, code, f"{type(exc).__name__}: {exc}")
            except psycopg.Error:
                _safe_rollback(rec)
            finally:
                if rec is not conn:
                    rec.close()
            if deadline:
                raise WorkerInterrupted(
                    f"scan exceeded WORKER_SCAN_MAX_SECONDS={settings.WORKER_SCAN_MAX_SECONDS}"
                ) from exc
            raise
        if summary.reused and summary.status == "running":
            raise RuntimeError(
                f"STALE_RUN: {run_key} exists but never finished; refusing to report success"
            )
        conn.commit()
        log.info(
            "scan %s run=%s status=%s sources=%s",
            item.kind,
            summary.run_id,
            summary.status,
            [(s.provider, s.status, s.inserted, s.updated, s.error_code) for s in summary.sources],
        )
    finally:
        try:
            db.release_scan_lock(conn, item.owner_id)
        except psycopg.Error:
            _safe_rollback(conn)


HANDLERS: dict[str, Handler] = {
    "heartbeat": handle_heartbeat,
    "scan_daily": handle_scan,
    "scan_priority": handle_scan,
    "scan_manual": handle_scan,
}


def _usable(conn: Any, settings: Settings) -> Any:
    """The worker connection, or a fresh one if an interruption left it broken (the caller closes a fresh one)."""
    if getattr(conn, "broken", False) or getattr(conn, "closed", False):
        assert settings.SUPABASE_DATABASE_URL
        return db.connect(settings.SUPABASE_DATABASE_URL)
    return conn


def _safe_rollback(conn: Any) -> None:
    try:
        conn.rollback()
    except psycopg.Error:
        log.exception("rollback failed")


def process_one(conn: Any, settings: Settings) -> bool:
    item = db.claim_work_item(conn, settings.WORKER_ID, settings.WORKER_LEASE_SECONDS)
    if item is None:
        return False
    _process_item(conn, settings, item)
    return True


def _process_item(conn: Any, settings: Settings, item: db.WorkItem) -> None:
    """Run one claimed item through the single supported path (handlers, fencing, interruption recording)."""
    log.info("claimed work_item id=%s kind=%s attempt=%s", item.id, item.kind, item.attempts)
    if item.kind == "execute_application":
        # Defence in depth: the DB already refuses to enqueue these; never execute even if one exists.
        db.fail_work_item(
            conn,
            item,
            "SUBMISSION_DISABLED: execution is not permitted (docs/SUBMISSION_POLICY.md)",
            retry_after_seconds=3600,
        )
        db.log_audit(
            conn,
            item.owner_id,
            "execution_refused",
            "work_item",
            item.id,
            {"reason": "SUBMISSION_DISABLED"},
        )
        return
    handler = HANDLERS.get(item.kind)
    if handler is None:
        db.fail_work_item(
            conn, item, f"NOT_IMPLEMENTED: kind {item.kind} is not handled in this phase"
        )
        return
    try:
        handler(conn, settings, item)
    except (WorkerInterrupted, KeyboardInterrupt) as exc:
        _safe_rollback(conn)
        rec = _usable(conn, settings)
        try:
            status = db.fail_work_item(
                rec,
                item,
                f"INTERRUPTED: {type(exc).__name__}: {exc}",
                retry=False,
                worker_id=settings.WORKER_ID,
            )
            db.log_audit(
                rec,
                item.owner_id,
                "work_item_interrupted",
                "work_item",
                item.id,
                {"kind": item.kind, "attempt": item.attempts, "status": status},
            )
        finally:
            if rec is not conn:
                rec.close()
        log.error("work_item %s interrupted; marked %s (no implicit retry)", item.id, status)
        raise
    except LeaseLost:
        _safe_rollback(conn)
        log.error("work_item %s: lease lost; leaving it to its current owner", item.id)
        return
    except ScanBusy as exc:
        _safe_rollback(conn)
        db.fail_work_item(
            conn, item, f"SCAN_BUSY: {exc}", retry_after_seconds=120, worker_id=settings.WORKER_ID
        )
        return
    except Exception as exc:
        _safe_rollback(conn)
        log.exception("work_item %s failed", item.id)
        db.fail_work_item(conn, item, f"{type(exc).__name__}: {exc}", worker_id=settings.WORKER_ID)
        return
    if not db.complete_work_item(conn, item.id, worker_id=settings.WORKER_ID):
        log.error(
            "work_item %s: finished but lease no longer held; completion not recorded", item.id
        )


def _scan_once_via_queue(conn: Any, settings: Settings, owner: Any) -> int:
    """`--once scan`: enqueue one scan_manual item (idempotent per minute) and process exactly that item through
    the normal path — scan lock, lease, heartbeat, fencing and per-attempt run tracking all apply."""
    from datetime import datetime

    key = f"scan_manual:{owner}:{datetime.now(UTC):%Y-%m-%dT%H:%M}"
    row = conn.execute(
        "select public.enqueue_system_work(%s,'scan_manual','{}'::jsonb,%s) as id", (owner, key)
    ).fetchone()
    conn.commit()
    item_id = row["id"] if isinstance(row, dict) else row[0]
    item = db.claim_work_item(
        conn, settings.WORKER_ID, settings.WORKER_LEASE_SECONDS, item_id=item_id
    )
    if item is None:
        status = conn.execute(
            "select status from public.work_items where id=%s", (item_id,)
        ).fetchone()
        conn.commit()
        log.info("scan work_item %s not claimable now (status=%s); nothing run", item_id, status)
        return 0
    _process_item(conn, settings, item)
    res = conn.execute(
        """select w.status as item_status, r.status as run_status, r.result_summary
             from public.work_items w
             left join public.agent_runs r on r.owner_id = w.owner_id and r.idempotency_key = %s
            where w.id = %s""",
        (scan_run_key(item), item_id),
    ).fetchone()
    conn.commit()
    out = dict(res) if isinstance(res, dict) else {"row": res}
    print(json.dumps({"work_item_id": str(item_id), **out}, indent=2, default=str))
    ok = (
        bool(res)
        and out.get("item_status") == "succeeded"
        and out.get("run_status") in ("success", "partial")
    )
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="internpilot-worker")
    g = parser.add_mutually_exclusive_group(required=True)
    g.add_argument("--once", choices=["heartbeat", "drain", "scan"])
    g.add_argument("--loop", action="store_true")
    args = parser.parse_args(argv)
    install_redaction()  # before any output: logs never contain credentials, even after a crash or SIGKILL
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
        stream=sys.stdout,
    )
    signal.signal(signal.SIGTERM, _on_sigterm)

    settings = load_settings()
    log.info("settings %s", settings.redacted())
    if not settings.SUPABASE_DATABASE_URL:
        log.error("SUPABASE_DATABASE_URL is not set; nothing to do")
        return 2
    with db.connect(settings.SUPABASE_DATABASE_URL) as conn:
        owner = db.get_owner_id(conn)
        if owner is None:
            log.error(
                "app_owner is empty: insert the owner's auth user id first (README → P1 setup)"
            )
            return 3
        try:
            if args.once == "heartbeat":
                run_id = db.record_heartbeat(conn, owner, settings.WORKER_ID, settings.redacted())
                log.info("heartbeat recorded agent_runs.id=%s", run_id)
                return 0
            if args.once == "drain":
                n = 0
                while process_one(conn, settings):
                    n += 1
                log.info("drained %s item(s)", n)
                return 0
            if args.once == "scan":
                return _scan_once_via_queue(conn, settings, owner)
            while True:
                db.record_heartbeat(conn, owner, settings.WORKER_ID, settings.redacted())
                for kind in scheduler.tick(conn, settings, owner):
                    log.info("scheduler enqueued %s", kind)
                while process_one(conn, settings):
                    pass
                time.sleep(settings.WORKER_POLL_SECONDS)
        except (WorkerInterrupted, KeyboardInterrupt):
            log.error("worker interrupted; current item (if any) recorded as interrupted")
            return 130


if __name__ == "__main__":
    raise SystemExit(main())
