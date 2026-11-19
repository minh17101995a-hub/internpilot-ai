"""Concurrent profile saves (UAT Observation E, requirement 9): two sessions that both read the latest version and call
create_profile_version() cannot both succeed — the unique (owner_id, profile_version) constraint makes the loser fail
with 23505 instead of silently overwriting the winner's fields (last-write-wins is excluded). The web layer maps
23505 to STALE_VERSION ("reload and save again")."""
from __future__ import annotations

import json
import threading
import uuid

import psycopg
import pytest

O = uuid.UUID("abababab-1111-4111-8111-abababababab")


def _owner(c):
    c.execute("select set_config('request.jwt.claim.sub', %s, false)", (str(O),))


def test_two_concurrent_saves_on_the_same_latest_version_cannot_both_succeed(pg_dsn):
    with psycopg.connect(pg_dsn, autocommit=True) as admin:
        admin.execute("insert into auth.users(id,email) values (%s,'h@example.test') on conflict do nothing", (O,))
        admin.execute("delete from public.app_owner"); admin.execute("insert into public.app_owner(owner_id) values (%s)", (O,))
        admin.execute("delete from public.candidate_profiles where owner_id=%s", (O,))
        audit0 = admin.execute("select count(*) from public.audit_events where owner_id=%s", (O,)).fetchone()[0]
        _owner(admin)
        admin.execute("select public.create_profile_version(%s::jsonb)", (json.dumps({"education": "imported", "tracks": ["a"]}),))
    a = psycopg.connect(pg_dsn, autocommit=False); b = psycopg.connect(pg_dsn, autocommit=False)
    _owner(a); _owner(b)
    # both sessions read the same latest version (1) and merge their own patch into it
    la = a.execute("select career_brief from public.candidate_profiles where owner_id=%s order by profile_version desc limit 1", (O,)).fetchone()[0]
    lb = b.execute("select career_brief from public.candidate_profiles where owner_id=%s order by profile_version desc limit 1", (O,)).fetchone()[0]
    assert la == lb
    a.execute("select public.create_profile_version(%s::jsonb)", (json.dumps({**la, "tracks": ["from-a"]}),))  # version 2, uncommitted
    errors: list[str] = []

    def second():
        try:
            b.execute("select public.create_profile_version(%s::jsonb)", (json.dumps({**lb, "notes": "from-b"}),))  # blocks on the unique index
            b.commit()
        except psycopg.errors.UniqueViolation as e:
            errors.append(e.sqlstate)
            b.rollback()

    t = threading.Thread(target=second); t.start()
    t.join(timeout=1.0)
    assert t.is_alive(), "the second save must wait for the first transaction, not proceed"
    a.commit()
    t.join(timeout=10)
    assert errors == ["23505"], errors  # the loser fails loudly; nothing of the winner's version is overwritten
    with psycopg.connect(pg_dsn, autocommit=True) as c:
        rows = c.execute("select profile_version, career_brief from public.candidate_profiles where owner_id=%s order by 1", (O,)).fetchall()
        assert [r[0] for r in rows] == [1, 2]
        assert rows[1][1] == {"education": "imported", "tracks": ["from-a"]}
        assert c.execute("select count(*) from public.audit_events where owner_id=%s", (O,)).fetchone()[0] == audit0 + 2  # one event per successful version; none for the refused save
        c.execute("delete from public.candidate_profiles where owner_id=%s", (O,))
    a.close(); b.close()


def test_merge_contract_mirrors_the_web_rule_on_the_database_side(pg_dsn):
    """create_profile_version stores exactly the jsonb it is given (no server-side merge): the merge happens in the web
    layer, so a version written with a merged brief keeps imported keys and a version written with a bare form brief does
    not — which is what UAT version 2 showed. Documented here so the DB behaviour is explicit."""
    with psycopg.connect(pg_dsn, autocommit=True) as c:
        c.execute("insert into auth.users(id,email) values (%s,'h@example.test') on conflict do nothing", (O,))
        c.execute("delete from public.app_owner"); c.execute("insert into public.app_owner(owner_id) values (%s)", (O,))
        c.execute("delete from public.candidate_profiles where owner_id=%s", (O,))
        _owner(c)
        c.execute("select public.create_profile_version(%s::jsonb)", (json.dumps({"education": "imported", "work_auth": "reported"}),))
        c.execute("select public.create_profile_version(%s::jsonb)", (json.dumps({"tracks": ["x"]}),))  # the former overwrite path
        latest = c.execute("select career_brief, work_auth_status, school_eligibility_status from public.candidate_profiles where owner_id=%s order by profile_version desc limit 1", (O,)).fetchone()
        assert latest[0] == {"tracks": ["x"]} and latest[1] == "unknown" and latest[2] == "unknown"  # brief keys never touch hard statuses
        c.execute("select public.create_profile_version(%s::jsonb)", (json.dumps({"tracks": ["x"], "education": "imported", "work_auth": "reported"}),))  # the merge path
        latest = c.execute("select career_brief, work_auth_status from public.candidate_profiles where owner_id=%s order by profile_version desc limit 1", (O,)).fetchone()
        assert latest[0]["education"] == "imported" and latest[1] == "unknown"  # imported work_auth text is context, not a confirmed status
        c.execute("delete from public.candidate_profiles where owner_id=%s", (O,))
