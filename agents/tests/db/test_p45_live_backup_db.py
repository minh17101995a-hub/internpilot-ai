"""P4.5 (docs/v2/31, section 3): what the backup helper reads from a database, on the local throwaway database of the
harness. Every test runs in its own transaction, rolled back by the fixture. Synthetic rows only.

- a table the connecting role may not read is reported before anything is dumped, never skipped
- what is recorded at the dump's snapshot: tables, counts, digests, structure, roles, settings; never a row value
- what the restored dump says about stored files: records per bucket, sizes, the documents with a SHA-256 and a size
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "scripts"))
import live_backup as lb


def test_a_table_or_sequence_the_role_may_not_read_is_named_before_any_dump(db):
    assert lb.unreadable(db) == []                                   # the owner reads everything
    db.execute("create role p45_dumper nologin")
    db.execute("grant usage on schema public, auth, storage to p45_dumper")
    db.execute("grant select on all tables in schema public to p45_dumper")
    db.execute("set local role p45_dumper")
    refused = lb.unreadable(db)
    db.execute("reset role")
    assert refused and all(not name.startswith("public.") or name.endswith("_seq") for name in refused)
    assert {"auth.users", "storage.objects", "storage.buckets"} <= set(refused)
    assert "public.audit_events_id_seq" in refused                   # a sequence is read by a dump too
    assert lb.unreadable(db, ("public",)) == []


def test_the_tables_and_policies_of_the_backup_are_listed_by_schema(db):
    tables = lb.tables_in(db)
    assert ["auth", "users"] in tables and ["storage", "objects"] in tables and ["public", "jobs"] in tables
    assert tables == sorted(tables) and {t[0] for t in tables} <= set(lb.SCHEMAS)
    assert len([t for t in tables if t[0] == "public"]) >= 21      # plain tables only: a view holds no data to dump
    policies = lb.policies_of(db)
    assert {p[0] for p in policies} >= {"public", "storage"} and all(len(p) == 8 for p in policies)
    assert lb.policies_of(db, ("public",)) == [p for p in policies if p[0] == "public"]


def test_what_is_recorded_at_the_snapshot_holds_counts_and_digests_and_no_row_value(db, actors):
    facts_before = db.execute("select count(*)::int from public.evidence_facts").fetchone()[0]
    users = db.execute("select count(*)::int from auth.users").fetchone()[0]       # the two of this test, and any another test left
    actors.as_user(actors.A)
    pid = db.execute("select public.create_profile_version('{\"tracks\":[\"Synthetic track\"]}'::jsonb)").fetchone()[0]
    db.execute("insert into public.evidence_facts(owner_id, profile_id, category, claim, source_ref) values "
               "(%s, %s, 'skill', 'A claim nobody may read in a record', 'cv:synthetic')", (actors.A, pid))
    actors.as_superuser()
    facts = lb.snapshot_facts(db)
    assert set(facts) == {"left_out", "tables", "history", "data", "documents", "structure", "roles", "extensions", "settings"}
    assert facts["left_out"] == []
    assert set(facts["structure"]) == set(lb.STRUCTURE_PARTS) and set(facts["settings"]) == set(lb.SESSION_SETTINGS)
    assert facts["data"]["rows"]["evidence_facts"] == facts_before + 1 and facts["data"]["auth_users"] == [[users]]
    assert {"anon", "authenticated", "service_role"} <= set(facts["roles"]) and not any(r.startswith("pg_") for r in facts["roles"])
    text = json.dumps(facts)
    assert not any(word in text for word in ("A claim nobody may read", "a@example.test", str(actors.A), "Synthetic track"))
    assert json.loads(text) == facts                                 # exactly what a file will hold
    assert lb.structure_differences(facts["structure"], lb.structure(db)) == []
    grants = facts["structure"]["grants"]
    assert {g[0] for g in grants} == {"relation", "sequence", "column", "function", "schema"}
    assert ["schema", "public", "PUBLIC", "USAGE", False] == next(g for g in grants if g[:3] == ["schema", "public", "PUBLIC"])[:5]
    assert any(g[1] == "storage.objects" for g in grants) and any(g[1] == "auth.users" for g in grants)

    db.execute("create role p45_reader nologin")
    db.execute("grant select on public.applications to p45_reader")              # one grant more than recorded
    db.execute("drop policy if exists p45_extra on public.jobs")
    db.execute("create policy p45_extra on public.jobs for select to authenticated using (true)")
    diffs = lb.structure_differences(facts["structure"], lb.structure(db))
    assert "grants: 0 recorded entries are missing after the restore, 1 are new" in diffs      # a grant to any role counts
    assert not any(d.startswith("acl:") for d in diffs)                    # the API roles' own record did not move
    assert "policies: 0 recorded entries are missing after the restore, 1 are new" in diffs


def test_what_a_restored_dump_says_about_stored_files(db, actors):
    assert lb.stored_expectations(db) == {"counts": {}, "sizes": {}, "documents": []}
    actors.as_user(actors.A)
    docs = [db.execute("select * from public.register_candidate_document('original_cv', 'application/pdf', 2048, %s)", (label,)).fetchone()
            for label in ("one", "two", "three")]
    actors.as_superuser()
    for doc in docs[:2]:
        db.execute("insert into storage.objects(bucket_id, name, owner) values ('candidate-originals', %s, %s)", (doc[1], actors.A))
    actors.as_user(actors.A)
    db.execute("select public.mark_candidate_document_uploaded(%s, %s)", (docs[0][0], "ab" * 32))
    actors.as_superuser()
    got = lb.stored_expectations(db)
    assert got == {"counts": {"candidate-originals": 2}, "sizes": {},                 # the stand-in table records no size
                   "documents": [["candidate-originals", "ab" * 32, 2048]]}           # only the uploaded one records a SHA-256
    assert str(docs[0][1]) not in json.dumps(got)

    db.execute("alter table storage.objects add column metadata jsonb")              # as Supabase's table has it
    db.execute("update storage.objects set metadata = '{\"size\": 2048}'::jsonb")
    assert lb.stored_expectations(db)["sizes"] == {"candidate-originals": [2048, 2048]}
    db.execute("insert into storage.objects(bucket_id, name, owner, metadata) values ('candidate-originals', 'x/no-size.bin', %s, null)",
               (actors.A,))
    got = lb.stored_expectations(db)
    assert got["counts"] == {"candidate-originals": 3} and got["sizes"] == {}        # one record without a size: sizes are not compared


def test_row_level_security_that_would_stop_pg_dump_is_named(db):
    from internpilot import livecheck

    db.execute("create role p45_dumper nologin")
    db.execute("create role p45_bypass nologin bypassrls")
    db.execute("grant usage on schema storage, auth to p45_dumper, p45_bypass")
    db.execute("create table storage.p45_rls (i int)")
    db.execute("alter table storage.p45_rls enable row level security")
    db.execute("grant select on storage.p45_rls to p45_dumper, p45_bypass")
    db.execute("set local role p45_dumper")
    assert "storage.p45_rls" in livecheck.rls_blockers(db, ["storage"])          # row security on, not its owner, no bypass
    readiness = {name: (readable, blocked) for name, readable, blocked in livecheck.dump_readiness(db)}
    assert readiness["storage.p45_rls"] == (True, True) and readiness["auth.users"][0] is False
    db.execute("reset role")
    db.execute("alter table storage.p45_rls owner to p45_dumper")
    db.execute("set local role p45_dumper")
    assert "storage.p45_rls" not in livecheck.rls_blockers(db, ["storage"])      # the owner reads every row
    db.execute("reset role")
    db.execute("alter table storage.p45_rls force row level security")
    db.execute("set local role p45_dumper")
    assert "storage.p45_rls" in livecheck.rls_blockers(db, ["storage"])          # unless row security is forced on the owner too
    db.execute("reset role")
    db.execute("set local role p45_bypass")
    assert livecheck.rls_blockers(db, ["storage"]) == []                          # BYPASSRLS: nothing stops the dump
    db.execute("reset role")
