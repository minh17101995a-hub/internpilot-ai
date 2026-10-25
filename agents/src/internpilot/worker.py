"""Worker entry point.

    python -m internpilot.worker --once heartbeat   # record one heartbeat and exit
    python -m internpilot.worker --once drain       # process queued items until empty, then exit
    python -m internpilot.worker --loop             # poll forever (container default)

P1 handles only `heartbeat`. Every other kind is marked failed with NOT_IMPLEMENTED so nothing is silently lost.
No model calls and no outbound network happen in this module.
"""

from __future__ import annotations

import argparse
import logging
import sys
import time
from collections.abc import Callable
from typing import Any

from . import db
from .config import Settings, load_settings

log = logging.getLogger("internpilot.worker")

Handler = Callable[[Any, Settings, db.WorkItem], None]


def handle_heartbeat(conn: Any, settings: Settings, item: db.WorkItem) -> None:
    db.record_heartbeat(conn, item.owner_id, settings.WORKER_ID, settings.redacted())


HANDLERS: dict[str, Handler] = {"heartbeat": handle_heartbeat}


def process_one(conn: Any, settings: Settings) -> bool:
    item = db.claim_work_item(conn, settings.WORKER_ID, settings.WORKER_LEASE_SECONDS)
    if item is None:
        return False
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
        return True
    handler = HANDLERS.get(item.kind)
    if handler is None:
        db.fail_work_item(
            conn, item, f"NOT_IMPLEMENTED: kind {item.kind} is not handled in this phase"
        )
        return True
    try:
        handler(conn, settings, item)
        db.complete_work_item(conn, item.id)
    except Exception as exc:
        conn.rollback()
        log.exception("work_item %s failed", item.id)
        db.fail_work_item(conn, item, f"{type(exc).__name__}: {exc}")
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="internpilot-worker")
    g = parser.add_mutually_exclusive_group(required=True)
    g.add_argument("--once", choices=["heartbeat", "drain"])
    g.add_argument("--loop", action="store_true")
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
        stream=sys.stdout,
    )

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
        while True:
            db.record_heartbeat(conn, owner, settings.WORKER_ID, settings.redacted())
            while process_one(conn, settings):
                pass
            time.sleep(settings.WORKER_POLL_SECONDS)


if __name__ == "__main__":
    raise SystemExit(main())
