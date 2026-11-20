"""Replay a dry-run store into a database that has proposal 007, for validation of the owner review path.

Every state change goes through `pipeline_transition()`, so the database checks each one again with its own rules
(allowed transitions, evidence, owner-only targets). Re-running the replay writes nothing new.

Targets (P4.4 G-A, `internpilot.targets`): by default only a database on this machine, confirmed on the connection
itself. A disposable staging project is accepted only as a verified `StagingTarget` (explicit staging env file, owner
approval, not on the production denylist, staging marker present). It is never a way to write to the live database.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from internpilot.pipeline.run import Store
from internpilot.targets import (
    TargetRefused,
    WriteTarget,
    assert_local_connection,
    verify_write_target,
)

SOURCE_TOKEN = "internpilot2-dry-run"


class NotLocalDatabase(TargetRefused):
    pass


@dataclass
class SyncReport:
    jobs: int = 0
    registered: int = 0
    transitions_applied: int = 0
    transitions_already_present: int = 0
    events: int = 0
    snapshots: int = 0
    notifications: int = 0
    attempts: int = 0


def assert_local(conn: Any) -> None:
    """Refuse a database that is not on this machine (TCP loopback or a Unix socket), as the server reports it."""
    try:
        assert_local_connection(conn)
    except TargetRefused as e:
        raise NotLocalDatabase("the replay writes only to a database on this machine") from e


def _job_id(conn: Any, owner: Any, source_id: Any, opp: Any) -> Any:
    snap = opp.snapshots[-1] if opp.snapshots else {}
    status = "closed" if opp.state == "CLOSED" else "open"
    row = conn.execute(
        "insert into public.jobs(owner_id, source_id, external_job_id, canonical_key, employer, title, location, original_url,"
        " description_sha256, status, internship_type, first_seen_at, last_seen_at)"
        " values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'unknown',%s,%s)"
        " on conflict (owner_id, canonical_key) do update set last_seen_at = excluded.last_seen_at, status = excluded.status"
        " returning id",
        (owner, source_id, opp.key, opp.key, opp.employer, opp.title, snap.get("location") or None, opp.url,
         snap.get("description_sha256"), status, opp.first_seen, opp.last_seen)).fetchone()
    return row[0]


def sync_store(conn: Any, store: Store, *, target: WriteTarget | None = None) -> SyncReport:
    """Idempotent replay of jobs, snapshots, state changes, events and notifications. Commit is left to the caller.
    Without a target only a local database is accepted; with one, the target is verified on this connection first."""
    if target is None:
        assert_local(conn)
    else:
        verify_write_target(conn, target)
    rep = SyncReport()
    owner = conn.execute("select owner_id from public.app_owner limit 1").fetchone()
    if owner is None:
        raise RuntimeError("app_owner is empty")
    owner = owner[0]
    source_id = conn.execute(
        "insert into public.job_sources(owner_id, provider, site_token) values (%s,'manual',%s)"
        " on conflict (owner_id, provider, site_token) do update set site_token = excluded.site_token returning id",
        (owner, SOURCE_TOKEN)).fetchone()[0]
    ids: dict[str, Any] = {}
    for key, opp in sorted(store.opportunities.items()):
        job = _job_id(conn, owner, source_id, opp)
        ids[key] = job
        rep.jobs += 1
        rep.registered += bool(conn.execute("select public.pipeline_register(%s)", (job,)).fetchone()[0])
        prev: dict[str, Any] | None = None
        for snap in opp.snapshots:
            kind = ("new" if prev is None else "closed" if not snap["listed"] else "reopened" if not prev["listed"] else "changed")
            cur = conn.execute(
                "insert into public.job_snapshots(owner_id, job_id, observed_at, listed, change_kind, title, location, description_sha256,"
                " content_sha256, source_url) values (%s,%s,%s,%s,%s,%s,%s,%s,encode(sha256(convert_to(%s,'UTF8')),'hex'),%s)"
                " on conflict (owner_id, job_id, observed_at) do nothing",
                (owner, job, snap["observed_at"], snap["listed"], kind, snap.get("title") or "", snap.get("location") or "",
                 snap.get("description_sha256"), json.dumps(snap, sort_keys=True), snap["source_url"]))
            rep.snapshots += cur.rowcount
            prev = snap
    for ev in store.events:
        job = ids.get(ev["opportunity_key"])
        if job is None or ev["event_type"] == "discovered":
            continue  # the database records its own 'discovered' event when the job is registered
        if ev["event_type"] == "state_changed":
            res = conn.execute("select public.pipeline_transition(%s,%s,%s::jsonb,%s)",
                               (job, ev["to_state"], json.dumps(ev["payload"]), ev["idempotency_key"])).fetchone()[0]
            if res.get("applied"):
                rep.transitions_applied += 1
            else:
                rep.transitions_already_present += 1
        else:
            rep.events += bool(conn.execute("select public.pipeline_event(%s,%s,%s::jsonb,%s)",
                                            (job, ev["event_type"], json.dumps(ev["payload"]), ev["idempotency_key"])).fetchone()[0])
    for key, opp in store.opportunities.items():  # plain data fields, after the state history is in place
        conn.execute(
            "update public.opportunity_pipeline set score=%s, eligibility=%s, hard_conflict=%s, evaluation_sha256=%s, inputs_sha256=%s,"
            " conditions=%s::jsonb, reasons=%s::jsonb, history_ref=%s, jd_read_attempts=%s, document_attempts=%s,"
            " jd_changed_since_cv=%s where owner_id=%s and job_id=%s",
            (opp.score, opp.eligibility, opp.hard_conflict, opp.evaluation_sha256, opp.inputs_sha256, json.dumps(opp.conditions),
             json.dumps(opp.reasons), opp.history_ref, opp.jd_read_attempts, opp.document_attempts, opp.jd_changed_since_cv,
             owner, ids[key]))
    for row in store.outbox.rows.values():
        status = {"sent": "sent", "failed": "failed", "attempted": "pending", "skipped": "skipped"}[row.status]
        nid = conn.execute(
            "insert into public.notifications(owner_id, dedupe_key, channel, kind, status, provider_message_id, sent_at)"
            " values (%s,%s,'email',%s,%s,%s,%s) on conflict (owner_id, dedupe_key) do update set status = excluded.status"
            " returning id, (xmax = 0)", (owner, row.key, row.kind, status, row.provider_message_id, row.sent_at)).fetchone()
        rep.notifications += bool(nid[1])
        attempt = 0
        for _when, outcome in row.history:
            attempt += outcome == "attempted"
            cur = conn.execute(
                "insert into public.notification_attempts(owner_id, notification_id, attempt, outcome, delivery_mode, error_code,"
                " provider_message_id, payload_sha256, occurred_at) values (%s,%s,%s,%s,'dry_run',%s,%s,%s,%s)"
                " on conflict (notification_id, attempt, outcome) do nothing",
                (owner, nid[0], max(attempt, 1), outcome, row.last_error if outcome == "failed" else None,
                 row.provider_message_id if outcome == "sent" else None, row.payload_sha256, _when))
            rep.attempts += cur.rowcount
    return rep
