"""Delivery with idempotency: a message key is sent at most once, attempts are bounded, every outcome is recorded.

`InMemoryOutbox` backs tests and dry runs; the database outbox uses the `notifications` table (unique
`(owner_id, dedupe_key)`) with the columns added by proposal 007. `DryRunSender` writes a message file and opens no
connection. A live sender is deliberately not provided: real delivery needs the owner's provider choice, a secret in
the environment's secret manager and an egress allowlist entry, none of which is set here.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from email.message import EmailMessage
from pathlib import Path
from typing import Any, Literal, Protocol

from internpilot.notify.messages import Message

Status = Literal["attempted", "sent", "failed", "skipped"]
MAX_ATTEMPTS = 3


@dataclass
class OutboxRow:
    key: str
    kind: str
    status: Status
    attempts: int
    payload_sha256: str
    job_keys: tuple[str, ...]
    provider_message_id: str | None = None
    last_error: str | None = None
    sent_at: str | None = None
    history: list[tuple[str, Status]] = field(default_factory=list)


@dataclass(frozen=True)
class DeliveryResult:
    key: str
    status: Status
    sent_now: bool
    reason: str = ""


class Sender(Protocol):
    mode: str

    def send(self, message: Message, recipient_ref: str) -> str: ...


class DryRunSender:
    """Writes `<key>.eml` under a private folder. No network, no recipient address: only the opaque reference."""

    mode = "dry_run"

    def __init__(self, out_dir: Path):
        self.out_dir = out_dir

    def send(self, message: Message, recipient_ref: str) -> str:
        self.out_dir.mkdir(parents=True, exist_ok=True)
        m = EmailMessage()
        m["Subject"] = message.subject
        m["To"] = f"owner:{recipient_ref}"
        m["X-InternPilot-Kind"] = message.kind
        m["X-InternPilot-Idempotency-Key"] = message.idempotency_key
        m["X-InternPilot-Delivery"] = "dry-run (not sent)"
        m.set_content(message.text)
        m.add_alternative(f"<html><body>{message.html}</body></html>", subtype="html")
        (self.out_dir / f"{message.idempotency_key[:32]}.eml").write_bytes(bytes(m))
        return f"dry-run:{message.payload_sha256[:16]}"


class InMemoryOutbox:
    def __init__(self) -> None:
        self.rows: dict[str, OutboxRow] = {}
        self.notified_jobs: set[str] = set()

    def get(self, key: str) -> OutboxRow | None:
        return self.rows.get(key)

    def to_dict(self) -> dict[str, object]:
        """Keys, statuses and hashes only: message text is never stored here."""
        return {"notified_jobs": sorted(self.notified_jobs),
                "rows": [{"key": r.key, "kind": r.kind, "status": r.status, "attempts": r.attempts,
                          "payload_sha256": r.payload_sha256, "job_keys": list(r.job_keys),
                          "provider_message_id": r.provider_message_id, "last_error": r.last_error, "sent_at": r.sent_at,
                          "history": [list(h) for h in r.history]} for r in self.rows.values()]}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> InMemoryOutbox:
        box = cls()
        box.notified_jobs = set(data.get("notified_jobs", []))
        for r in data.get("rows", []):
            box.rows[r["key"]] = OutboxRow(r["key"], r["kind"], r["status"], r["attempts"], r["payload_sha256"],
                                           tuple(r["job_keys"]), r.get("provider_message_id"), r.get("last_error"),
                                           r.get("sent_at"), [(h[0], h[1]) for h in r.get("history", [])])
        return box


def deliver(outbox: InMemoryOutbox, sender: Sender, message: Message | None, recipient_ref: str, now: datetime,
            skip_reason: str = "nothing new and relevant") -> DeliveryResult:
    """Send `message` once. A key already sent is not sent again; a failed key may be retried up to MAX_ATTEMPTS."""
    if now.tzinfo is None:
        raise ValueError("pass a timezone-aware time")
    if message is None:
        return DeliveryResult("", "skipped", False, skip_reason)
    row = outbox.rows.get(message.idempotency_key)
    if row is not None and row.status == "sent":
        return DeliveryResult(row.key, "sent", False, "duplicate: this notification was already sent")
    if row is not None and row.attempts >= MAX_ATTEMPTS:
        return DeliveryResult(row.key, "failed", False, f"gave up after {MAX_ATTEMPTS} attempts; needs the owner")
    if row is None:
        row = OutboxRow(message.idempotency_key, message.kind, "attempted", 0, message.payload_sha256, message.job_keys)
        outbox.rows[row.key] = row
    row.attempts += 1
    row.status = "attempted"
    row.history.append((now.isoformat(), "attempted"))
    try:
        provider_id = sender.send(message, recipient_ref)
    except Exception as e:  # noqa: BLE001 - any delivery failure is recorded, never raised into the pipeline
        row.status, row.last_error = "failed", type(e).__name__
        row.history.append((now.isoformat(), "failed"))
        return DeliveryResult(row.key, "failed", False, f"delivery failed ({type(e).__name__}); attempt {row.attempts} of {MAX_ATTEMPTS}")
    row.status, row.provider_message_id, row.sent_at, row.last_error = "sent", provider_id, now.isoformat(), None
    row.history.append((now.isoformat(), "sent"))
    if message.kind == "daily_digest":
        outbox.notified_jobs.update(message.job_keys)
    return DeliveryResult(row.key, "sent", True, sender.mode)
