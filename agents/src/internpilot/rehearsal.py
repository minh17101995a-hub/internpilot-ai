"""Local rehearsal helpers (P4.4 G-C0): a throwaway database with the Supabase stub in either default-privilege
profile, and migrations applied one file per transaction, as the Supabase CLI does. Local only: every helper first
confirms, on the connection itself, that the server is on this machine.

Profiles (measured on real projects, see docs/v2/12 and 13):
* ``legacy``: how the live project's tables got their grants (Supabase's pre-2026 default: ALL on new tables and
  sequences for anon, authenticated and service_role).
* ``2026``: a project created with "Automatically expose new tables" off (the staging project): new tables give the
  API roles only TRUNCATE, REFERENCES, TRIGGER and, on PostgreSQL 17, MAINTAIN; sequences give them nothing. As on the
  staging project, pgcrypto is already installed in an ``extensions`` schema, so 001's ``create extension if not exists
  pgcrypto`` changes nothing and ``public`` holds only application objects (measured in G-B: default ACLs, extensions).
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from internpilot.targets import assert_local_connection

REPO = Path(__file__).resolve().parents[3]
STUB = REPO / "agents" / "tests" / "db" / "stubs" / "supabase_stub.sql"
MIGRATIONS_DIR = REPO / "supabase" / "migrations"
PROFILES = ("legacy", "2026")
_LEGACY_DEFAULTS = ("alter default privileges in schema public grant all on tables to anon, authenticated, service_role;\n"
                    "alter default privileges in schema public grant all on sequences to anon, authenticated, service_role;\n")


def server_version_num(conn: Any) -> int:
    return int(conn.execute("select current_setting('server_version_num')").fetchone()[0])


def stub_sql(profile: str, version_num: int) -> str:
    """The Supabase stub with idempotent role creation (roles are cluster-wide) and the chosen default privileges."""
    if profile not in PROFILES:
        raise ValueError(f"unknown profile {profile!r}")
    text = STUB.read_text(encoding="utf-8")
    text = re.sub(r"^create role (\w+)([^;]*);$",
                  lambda m: f"do $r$ begin create role {m[1]}{m[2]}; exception when duplicate_object then null; end $r$;",
                  text, flags=re.MULTILINE)
    if _LEGACY_DEFAULTS not in text:
        raise RuntimeError("the stub's default-privilege lines changed; update internpilot.rehearsal")
    if profile == "2026":
        privs = "truncate, references, trigger" + (", maintain" if version_num >= 170000 else "")
        text = text.replace(_LEGACY_DEFAULTS, f"alter default privileges in schema public grant {privs} on tables "
                                              "to anon, authenticated, service_role;\n")
        text += "create schema if not exists extensions;\ncreate extension if not exists pgcrypto with schema extensions;\n"
    return text


def apply_stub(conn: Any, profile: str) -> None:
    assert_local_connection(conn)
    conn.execute(stub_sql(profile, server_version_num(conn)))


def migration_files(upto: str | None = None) -> list[Path]:
    files = sorted(MIGRATIONS_DIR.glob("*.sql"))
    return [f for f in files if upto is None or f.name <= upto]


def apply_migrations(conn: Any, files: list[Path]) -> None:
    """One transaction per file (the Supabase CLI's behaviour, measured in G-C0): a failing file leaves the earlier
    ones applied and itself not applied at all."""
    assert_local_connection(conn)
    for f in files:
        with conn.transaction():
            conn.execute(f.read_text(encoding="utf-8"))


EXPECTED_BASELINE = REPO / "agents" / "src" / "internpilot" / "data" / "baseline_001_006_2026.json"


def expected_baseline(conn: Any) -> dict[str, Any]:
    """What the G-C2 baseline must produce on the staging project, measured on an EMPTY local database: the 2026
    stub, then 001-006 one file per transaction (as the Supabase CLI applies them). Records the catalogue digest after
    every file (to identify exactly how far a failed push got), the final catalogue, the privilege matrix and the
    exact grants of PUBLIC/anon/authenticated/service_role. Written to EXPECTED_BASELINE; a test keeps it current."""
    from internpilot import dbcheck, privileges

    assert_local_connection(conn)
    if conn.execute("select count(*) from pg_class where relnamespace = 'public'::regnamespace").fetchone()[0]:
        raise RuntimeError("expected_baseline() needs an empty database")
    apply_stub(conn, "2026")
    steps = [{"after": "stub", "digest": dbcheck.snapshot_digest(_lists(dbcheck.catalogue_snapshot(conn)))}]
    for f in migration_files():
        apply_migrations(conn, [f])
        steps.append({"after": f.name, "digest": dbcheck.snapshot_digest(_lists(dbcheck.catalogue_snapshot(conn)))})
    matrix = privileges.matrix(conn)
    return {
        "profile": "2026",
        "server_major": server_version_num(conn) // 10000,
        "migrations": [f.name for f in migration_files()],
        "steps": steps,
        "catalogue": _lists(dbcheck.catalogue_snapshot(conn)),
        "privileges": {k: v for k, v in matrix.items() if k != "server_version_num"},
        "acl": privileges.acl_snapshot(conn),
    }


def _lists(obj: Any) -> Any:
    import json

    return json.loads(json.dumps(obj, default=str))
