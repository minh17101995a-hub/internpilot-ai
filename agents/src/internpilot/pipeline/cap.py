"""The daily CV cap in the database (proposal 010; report 55, section 31).

Offline (the default, and every sandboxed helper run) the cap is the run's state file: `Store.cv_made_on` counts the
CV versions made per local date and the policy plans at most 10 a day. In database mode the run also reserves a slot
in the database before it makes each CV: `reserve_cv_slot(job_key, version)` refuses the 11th of the day (local date in
Asia/Singapore, computed by the database) and takes no second slot for a version reserved before.

Fail closed: when database mode is on and the database cannot be read or written, no CV is made. A reservation is
committed at once, so a CV whose build then fails still counts (a spent slot is never given back).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol


class CapUnavailable(Exception):
    """Database mode is on, but the cap could not be read or reserved: the run makes no CV (fail closed)."""


@dataclass(frozen=True)
class Reservation:
    reserved: bool
    already: bool
    local_date: str
    used: int | None
    cap: int
    reason: str = ""


class DailyCap(Protocol):
    def today(self) -> tuple[str, int]:
        """The database's local date and the slots used that day."""

    def reserve(self, job_key: str, cv_version: int) -> Reservation:
        """Reserve one slot for this CV version, or say why not."""


class DatabaseCap:
    """Proposal 010's two functions over a service connection (the worker's own role). Any error is CapUnavailable."""

    def __init__(self, conn: Any) -> None:
        self.conn = conn

    def _call(self, sql: str, params: tuple[Any, ...] = ()) -> dict[str, Any]:
        try:
            row = self.conn.execute(sql, params).fetchone()
            self.conn.commit()                  # a reservation counts at once, whatever happens to the build
        except Exception as e:                  # noqa: BLE001 - any database failure closes the cap
            try:
                self.conn.rollback()
            except Exception:                   # noqa: BLE001, S110 - the connection may be gone; still fail closed
                pass
            raise CapUnavailable(f"the daily CV cap in the database is unavailable ({type(e).__name__})") from None
        value = row[0] if isinstance(row, (tuple, list)) else next(iter(row.values())) if row else None
        if not isinstance(value, dict):
            raise CapUnavailable("the daily CV cap in the database returned no answer")
        return value

    def today(self) -> tuple[str, int]:
        v = self._call("select public.cv_cap_today()")
        return str(v["local_date"]), int(v["used"])

    def reserve(self, job_key: str, cv_version: int) -> Reservation:
        v = self._call("select public.reserve_cv_slot(%s, %s)", (job_key, cv_version))
        return Reservation(bool(v.get("reserved")), bool(v.get("already")), str(v.get("local_date")),
                           int(v["used"]) if v.get("used") is not None else None, int(v.get("cap") or 10),
                           str(v.get("reason") or ""))
