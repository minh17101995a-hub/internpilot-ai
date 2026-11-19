"""Notifications: content rules, idempotency, bounded retries, QA gate, dry-run delivery with no network."""

from __future__ import annotations

import socket
from datetime import UTC, datetime
from pathlib import Path

import pytest

from internpilot.notify import (
    CvReadyInput,
    DigestInput,
    DryRunSender,
    InMemoryOutbox,
    NotifyBlocked,
    OpportunityItem,
    cv_ready_message,
    deliver,
    digest_message,
)
from internpilot.notify.messages import Message, app_link, official_link
from internpilot.notify.outbox import MAX_ATTEMPTS

NOW = datetime(2026, 11, 19, 1, 0, tzinfo=UTC)
APP = "https://internpilot.example"


def item(key: str, score: float = 82.0, **kw: object) -> OpportunityItem:
    base: dict[str, object] = {
        "job_key": key, "employer": "Acme Robotics", "role": "Product Intern", "score": score,
        "fit": "Direct evidence for requirements and product launches; data cleaning is partial.",
        "conditions": ("Work authorisation declaration: owner review",),
        "jd_url": "https://job-boards.greenhouse.io/acme/jobs/1", "review_path": f"/jobs/{key}"}
    base.update(kw)
    return OpportunityItem(**base)  # type: ignore[arg-type]


def digest(items: tuple[OpportunityItem, ...], notified: frozenset[str] = frozenset(), date: str = "2026-11-19") -> DigestInput:
    return DigestInput("owner-1", date, APP, items, notified, scanned=40, excluded=6)


def cv(**kw: object) -> CvReadyInput:
    base: dict[str, object] = {
        "owner_ref": "owner-1", "app_base_url": APP, "job_key": "j1", "employer": "Acme Robotics", "role": "Product Intern",
        "resume_version": 1, "cv_sha256": "a" * 64, "qa_status": "passed",
        "jd_url": "https://job-boards.greenhouse.io/acme/jobs/1", "review_path": "/review/pkg-1",
        "conditions": ("Ask whether the role is being filled for January",)}
    base.update(kw)
    return CvReadyInput(**base)  # type: ignore[arg-type]


def test_digest_lists_role_fit_conditions_and_both_links() -> None:
    m = digest_message(digest((item("j1", 91), item("j2", 70, employer="Beta Pay"))))
    assert m is not None and m.kind == "daily_digest" and "2 new relevant opportunities" in m.subject
    assert m.text.index("Acme Robotics") < m.text.index("Beta Pay")          # highest score first
    for needle in ("score 91/100", "Still open:", "Work authorisation declaration", "https://job-boards.greenhouse.io/acme/jobs/1",
                   f"{APP}/jobs/j1", "sign-in required", "never submits applications", "not a chance of an offer"):
        assert needle in m.text
    assert "<script" not in m.html and "Official posting</a>" in m.html


def test_no_new_relevant_opportunity_means_no_email() -> None:
    assert digest_message(digest(())) is None
    assert digest_message(digest((item("j1"),), frozenset({"j1"}))) is None
    out = InMemoryOutbox()
    r = deliver(out, DryRunSender(Path("/nonexistent")), None, "owner-1", NOW)
    assert (r.status, r.sent_now) == ("skipped", False) and not out.rows


def test_message_never_carries_storage_links_credentials_or_scripts() -> None:
    for bad in ("http://example.com/job", "https://x.supabase.co/storage/v1/object/sign/resumes/a.pdf?token=abc",
                "https://bucket.s3.amazonaws.com/cv.pdf", "https://example.com/job?signature=abc"):
        with pytest.raises(NotifyBlocked):
            official_link(bad)
    for path in ("/review/1?token=abc", "//evil.example/x", "review/1", "/a/../b", "/x#y"):
        with pytest.raises(NotifyBlocked):
            app_link(APP, path)
    with pytest.raises(NotifyBlocked):
        app_link("http://internpilot.example", "/review/1")
    assert app_link("http://localhost:3000", "/review/1") == "http://localhost:3000/review/1"
    m = digest_message(digest((item("j1", fit='<script>alert(1)</script> & "quotes"'),)))
    assert m is not None and "<script>" not in m.html and "&lt;script&gt;" in m.html


def test_cv_ready_alert_only_after_qa_passed() -> None:
    m = cv_ready_message(cv())
    assert m.kind == "cv_ready" and "CV ready for review" in m.subject and f"{APP}/review/pkg-1" in m.text
    assert "does not mark anything as submitted" in m.text and "aaaaaaaaaaaa" in m.text
    for status in ("failed", "pending", ""):
        with pytest.raises(NotifyBlocked) as e:
            cv_ready_message(cv(qa_status=status))
        assert e.value.code == "QA_NOT_PASSED"
    with pytest.raises(NotifyBlocked):
        cv_ready_message(cv(cv_sha256="not-a-hash"))


def test_idempotency_keys() -> None:
    a, b = digest_message(digest((item("j1"),))), digest_message(digest((item("j1"), item("j2"))))
    assert a is not None and b is not None and a.idempotency_key == b.idempotency_key            # one digest per owner per day
    c = digest_message(digest((item("j1"),), date="2026-11-20"))
    assert c is not None and c.idempotency_key != a.idempotency_key
    assert cv_ready_message(cv()).idempotency_key == cv_ready_message(cv()).idempotency_key
    assert cv_ready_message(cv(resume_version=2)).idempotency_key != cv_ready_message(cv()).idempotency_key
    assert cv_ready_message(cv(cv_sha256="b" * 64)).idempotency_key != cv_ready_message(cv()).idempotency_key


def test_a_notification_is_sent_once(tmp_path: Path) -> None:
    out, sender = InMemoryOutbox(), DryRunSender(tmp_path)
    m = digest_message(digest((item("j1"), item("j2"))))
    first, second = deliver(out, sender, m, "owner-1", NOW), deliver(out, sender, m, "owner-1", NOW)
    assert (first.status, first.sent_now, first.reason) == ("sent", True, "dry_run")
    assert (second.status, second.sent_now) == ("sent", False) and "duplicate" in second.reason
    assert len(list(tmp_path.glob("*.eml"))) == 1 and out.notified_jobs == {"j1", "j2"}
    row = out.get(first.key)
    assert row is not None and row.attempts == 1 and [s for _, s in row.history] == ["attempted", "sent"]
    # the next day's digest leaves out what was already reported
    nxt = digest_message(digest((item("j1"), item("j3")), frozenset(out.notified_jobs), "2026-11-20"))
    assert nxt is not None and nxt.job_keys == ("j3",)


def test_failures_are_recorded_and_retries_are_bounded(tmp_path: Path) -> None:
    class Broken:
        mode = "dry_run"
        calls = 0

        def send(self, message: Message, recipient_ref: str) -> str:
            self.calls += 1
            raise ConnectionError("smtp down")

    out, broken, m = InMemoryOutbox(), Broken(), cv_ready_message(cv())
    results = [deliver(out, broken, m, "owner-1", NOW) for _ in range(MAX_ATTEMPTS + 2)]
    assert [r.status for r in results] == ["failed"] * (MAX_ATTEMPTS + 2) and broken.calls == MAX_ATTEMPTS
    row = out.get(m.idempotency_key)
    assert row is not None and row.attempts == MAX_ATTEMPTS and row.last_error == "ConnectionError" and "gave up" in results[-1].reason
    # a later successful attempt on a fresh outbox row is sent exactly once
    out2 = InMemoryOutbox()
    assert deliver(out2, broken, m, "owner-1", NOW).status == "failed"
    assert deliver(out2, DryRunSender(tmp_path), m, "owner-1", NOW).sent_now is True
    assert deliver(out2, DryRunSender(tmp_path), m, "owner-1", NOW).sent_now is False


def test_dry_run_opens_no_connection_and_names_no_address(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*a: object, **k: object) -> None:
        raise AssertionError("network access attempted")

    monkeypatch.setattr(socket, "socket", boom)
    monkeypatch.setattr(socket, "create_connection", boom)
    r = deliver(InMemoryOutbox(), DryRunSender(tmp_path), cv_ready_message(cv()), "owner-1", NOW)
    assert r.sent_now
    raw = next(tmp_path.glob("*.eml")).read_text()
    assert "dry-run (not sent)" in raw and "To: owner:owner-1" in raw and "@" not in raw.split("\n\n")[0]
