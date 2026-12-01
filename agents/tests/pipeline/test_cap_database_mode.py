"""The daily run in database mode for the CV cap (proposal 010; docs/v2/55, section 31). Fake caps, no database.

The run reserves a slot before each CV and stops at the database's cap; it makes no CV when the database cannot be
reached (fail closed); offline (no cap) it keeps the state file's count exactly as before. The CLI refuses database
mode without a reachable database.
"""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from internpilot.cli import daily_run
from internpilot.notify import DryRunSender
from internpilot.pipeline.cap import CapUnavailable, Reservation
from internpilot.pipeline.run import DiscoveredPosting, Store, run_daily

NOW = datetime(2026, 11, 19, 1, 0, tzinfo=UTC)
FIVE = ("product_intern_intake_unknown", "affiliate_bd_remote_first", "digital_marketing_end_after_availability",
        "previously_submitted_role", "existing_approved_cv_preserved")


class FakeCap:
    """A database cap with `limit` slots left today; `fail_at` makes today() or reserve() unavailable."""

    def __init__(self, used: int = 0, cap: int = 10, fail_at: str = "") -> None:
        self.used, self.cap, self.fail_at, self.calls = used, cap, fail_at, []

    def today(self) -> tuple[str, int]:
        if self.fail_at == "today":
            raise CapUnavailable("the daily CV cap in the database is unavailable (OperationalError)")
        return "2026-11-19", self.used

    def reserve(self, job_key: str, cv_version: int) -> Reservation:
        self.calls.append((job_key, cv_version))
        if self.fail_at == "reserve":
            raise CapUnavailable("the daily CV cap in the database is unavailable (OperationalError)")
        if self.used >= self.cap:
            return Reservation(False, False, "2026-11-19", self.cap, self.cap, "DAILY_CAP_REACHED")
        self.used += 1
        return Reservation(True, False, "2026-11-19", self.used, self.cap)


def postings(cases: dict[str, Any]) -> list[DiscoveredPosting]:
    out = []
    for i in FIVE:
        p = cases[i]["posting"]
        out.append(DiscoveredPosting(employer=p["employer"], title=p["title"], url=p["url"], location=p["location"],
                                     location_signal=p["location_signal"], description=p["description"]))
    return out


def fake_tailor(made: list[str]):  # type: ignore[no-untyped-def]
    from types import SimpleNamespace

    def tailor(registry, target, out_dir, stub, version, now, **kw):  # type: ignore[no-untyped-def]
        made.append(target.job_key)
        qa = SimpleNamespace(status="passed", errors=(), sha256=lambda: "c" * 64)
        return SimpleNamespace(pdf_path=out_dir / f"{stub}_v{version}.pdf", docx_path=out_dir / f"{stub}_v{version}.docx",
                               cv_sha256=hashlib.sha256(f"{target.job_key}{version}".encode()).hexdigest(),
                               docx_sha256="d" * 64, qa=qa, template_id="ats-a4-v1", registry_sha256="e" * 64,
                               jd_snapshot_sha256=target.jd_snapshot_sha256, created_at=now.isoformat(), notify_allowed=True)

    return tailor


def run(tmp_path: Path, v2_profile: Any, v2_registry: Any, cases: dict[str, Any], store: Store, cap: Any = None) -> Any:
    return run_daily(postings(cases), profile=v2_profile, registry=v2_registry, store=store, now=NOW, local_date="2026-11-19",
                     cv_dir=tmp_path / "cv", sender=DryRunSender(tmp_path / "outbox"), owner_ref="owner-1",
                     app_base_url="https://internpilot.example", cap=cap)


@pytest.fixture
def made(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    import internpilot.pipeline.run as run_module

    out: list[str] = []
    monkeypatch.setattr(run_module, "tools_ready", lambda: True)
    monkeypatch.setattr(run_module, "tailor_cv", fake_tailor(out))
    return out


def test_offline_the_state_file_count_is_the_cap_as_before(tmp_path, v2_profile, v2_registry, v2_cases, made) -> None:
    store = Store()
    run(tmp_path, v2_profile, v2_registry, v2_cases, store)
    assert made and store.cv_made_on == {"2026-11-19": len(made)}


def test_database_mode_reserves_before_each_cv_and_stops_at_its_cap(tmp_path, v2_profile, v2_registry, v2_cases, made) -> None:
    offline = Store()
    run(tmp_path / "a", v2_profile, v2_registry, v2_cases, offline)
    wanted = sum(1 for o in offline.opportunities.values() if o.resume_versions)
    assert wanted >= 2
    made.clear()
    cap = FakeCap(used=9)                                                # another machine already made nine today
    store = Store()
    run(tmp_path / "b", v2_profile, v2_registry, v2_cases, store, cap)
    assert len(made) == 1 and cap.calls == [(made[0], 1)]                # planned against 9 used: one slot, reserved first
    assert sum(1 for o in store.opportunities.values() if any("cap" in r for r in o.reasons)) == wanted - 1
    owed = [o for o in store.opportunities.values() if o.auto_tailor_pending and not o.resume_versions]
    assert len(owed) == wanted - 1                                       # the rest wait for a later day


def test_a_refused_reservation_stops_further_cvs(tmp_path, v2_profile, v2_registry, v2_cases, made) -> None:
    cap = FakeCap(used=0, cap=1)                                         # the database says one slot only
    report = run(tmp_path, v2_profile, v2_registry, v2_cases, Store(), cap)
    assert len(made) == 1 and len(cap.calls) == 2                        # the second reservation was refused
    assert any("database is reached" in w for w in report.warnings)


@pytest.mark.parametrize("where", ["today", "reserve"])
def test_an_unavailable_database_makes_no_cv(tmp_path, v2_profile, v2_registry, v2_cases, made, where: str) -> None:
    store = Store()
    report = run(tmp_path, v2_profile, v2_registry, v2_cases, store, FakeCap(fail_at=where))
    assert made == [] and any("fail closed" in w for w in report.warnings)
    assert store.cv_made_on == {} and any(o.auto_tailor_pending for o in store.opportunities.values())


def test_the_cli_refuses_database_mode_without_a_reachable_database(tmp_path, monkeypatch, capsys) -> None:
    priv = tmp_path / "private" / "internpilot2"
    priv.mkdir(parents=True)
    tests = Path(__file__).resolve().parents[1]
    for name, src in (("profile.json", tests / "fixtures_v2" / "profile_synthetic.json"),
                      ("registry.json", tests / "cv" / "fixtures" / "registry_synthetic.json"),
                      ("postings.json", tests / "regression" / "cases.json")):
        (priv / name).write_bytes(src.read_bytes())
    args = ["--postings", str(priv / "postings.json"), "--profile", str(priv / "profile.json"), "--registry",
            str(priv / "registry.json"), "--state-dir", str(priv / "run"), "--now", "2026-11-19T09:00:00+08:00",
            "--no-cv", "--cap-dsn-env", "INTERNPILOT_CAP_DSN_TEST"]
    monkeypatch.delenv("INTERNPILOT_CAP_DSN_TEST", raising=False)
    assert daily_run.main(args, root=tmp_path) == 2 and "fail closed" in capsys.readouterr().out
    monkeypatch.setenv("INTERNPILOT_CAP_DSN_TEST", "host=127.0.0.1 port=1 user=nobody dbname=none connect_timeout=2")
    assert daily_run.main(args, root=tmp_path) == 2 and "unavailable" in capsys.readouterr().out
    assert not (priv / "run" / "state.json").exists()                   # refused before anything was written
