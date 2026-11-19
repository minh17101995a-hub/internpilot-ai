from pathlib import Path

REPO = Path(__file__).resolve().parents[3]


def test_supabase_copy_of_001_is_verbatim():
    kit = (REPO / "db/migrations/001_initial.sql").read_text()
    copy = (REPO / "supabase/migrations/20261025000000_001_initial.sql").read_text()
    assert copy.split("\n", 1)[1] == kit, (
        "supabase/migrations copy of 001 drifted from the kit baseline"
    )


def test_all_tables_have_rls(db):
    rows = db.execute(
        "select relname, relrowsecurity from pg_class where relnamespace='public'::regnamespace and relkind='r' order by 1"
    ).fetchall()
    assert rows, "no tables?"
    missing = [r[0] for r in rows if not r[1]]
    assert missing == [], f"RLS disabled on {missing}"
    names = {r[0] for r in rows}
    for t in ("app_owner", "work_items", "execution_permissions", "candidate_documents"):
        assert t in names


def test_no_delete_policy_for_authenticated(db):
    rows = db.execute(
        "select tablename from pg_policies where schemaname='public' and cmd='DELETE'"
    ).fetchall()
    assert rows == []


def test_private_buckets_and_storage_policies(db):
    buckets = db.execute("select id, public from storage.buckets order by 1").fetchall()
    assert [b[0] for b in buckets] == [
        "application-receipts",
        "candidate-originals",
        "tailored-resumes",
    ]
    assert all(b[1] is False for b in buckets)
    cmds = db.execute(
        "select policyname, cmd from pg_policies where schemaname='storage' and tablename='objects'"
    ).fetchall()
    assert {c[1] for c in cmds} == {"SELECT", "INSERT"}, (
        "storage must have no UPDATE/DELETE policies for authenticated"
    )
