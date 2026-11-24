"""P4.5 (docs/v2/31, section 8.1; added in review): the web app in use against a privilege matrix, read from git.

Offline. The statements are synthetic TypeScript in a fictional repository; the two pinned runs at the end read this
repository's own git objects at fixed commits and are skipped where those commits are not present (an export).
"""

from __future__ import annotations

import io
import json
import subprocess
import sys
from contextlib import redirect_stdout
from pathlib import Path

import pytest

from internpilot import privileges

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts"))
import live_app_check as ac

APP_IN_USE = "5e93a44a73817623334ccfcf7b76ef313d43b703"      # p3/eligibility-scoring on 24 Nov 2026 (plan 31, section 8.1)
THIS_BRANCH = "200107efc34e90ce34d658ef99a990559ea8ab00"     # the web code that uses 007 and 008
CLIENT = ('import { createServerClient } from "@supabase/ssr";\n'
          "export const make = () => createServerClient(process.env.NEXT_PUBLIC_SUPABASE_URL!, "
          "process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY!, { cookies: {} });\n")


def statements(source: str, path: str = "apps/web/src/lib/db/x.ts") -> list[ac.Statement]:
    found = ac.statements_of(path, source)
    for st in found:
        ac.judge(st, privileges.TARGET_009, ac.known_columns())
    return found


def one(source: str) -> ac.Statement:
    found = statements(source)
    assert len(found) == 1, [(s.kind, s.target, s.verdict) for s in found]
    return found[0]


def unreadable(source: str) -> list[str]:
    return [v for st in statements(source) for v in st.verdict if v.startswith("unreadable")]


def test_a_read_names_its_relation_its_columns_and_what_it_embeds():
    st = one('const { data } = await supabase.from("jobs").select("id, title, employer:employer, job_sources(enabled, provider)")'
             '.eq("id", id).order("last_seen_at", { ascending: false }).maybeSingle();')
    assert (st.kind, st.target) == ("read", "jobs")
    assert st.columns == ["id", "title", "employer", "last_seen_at"]
    assert st.embedded == [("job_sources", ["enabled", "provider"])]
    assert st.verdict == []


def test_a_query_kept_in_a_variable_collects_the_calls_made_on_it_later():
    st = one("export async function list(q: string) {\n"
             '  let query = supabase.from("jobs").select("id, title");\n'
             "  if (q) {\n"
             "    query = query.or(`title.ilike.%${escapeLike(q)}%,employer.ilike.%${escapeLike(q)}%`);\n"
             "  }\n"
             '  query = query.order("last_seen_at").limit(20);\n'
             "  return await query;\n"
             "}\n")
    assert st.columns == ["id", "title", "employer", "last_seen_at"]
    assert st.calls == ["select", "or", "order", "limit"]
    assert st.interpolated is True and st.verdict == []


def test_a_write_is_compared_column_by_column_with_the_grants():
    inside = one('await supabase.from("evidence_facts").insert({ owner_id: o, profile_id: p, category, claim, "source_ref": s })'
                 '.select("id").single();')
    assert (inside.kind, inside.returning) == ("insert", True)
    assert inside.written == ["owner_id", "profile_id", "category", "claim", "source_ref"]
    assert inside.verdict == []

    more = one('await supabase.from("evidence_facts").update({ claim, review_state: "accepted" }).eq("id", id);')
    assert more.verdict == ["authenticated may not update evidence_facts (review_state)"]
    assert one('await supabase.from("jobs").insert({ title });').verdict == ["authenticated may not insert jobs"]
    assert one('await supabase.from("evidence_facts").delete().eq("id", id);').verdict == [
        "authenticated may not delete from evidence_facts"]
    upsert = one('await supabase.from("job_sources").upsert({ config });')
    assert upsert.verdict == ["authenticated may not insert job_sources"]            # UPDATE (config) is granted, INSERT is not


def test_relations_columns_and_functions_outside_the_matrix_are_named():
    assert one('await supabase.from("applications").select("*");').verdict == ["authenticated may not read applications"]
    assert one('await supabase.from("jobs").select("id, salary");').verdict == ["jobs has no column salary"]
    assert one('await supabase.from("jobs").select("id, approvals(id)");').verdict == [
        "authenticated may not read approvals (embedded)"]
    assert one('await supabase.rpc("review_fact", { p_fact_id: id, p_decision: d });').verdict == []
    assert one('await supabase.rpc("log_audit", { p_action: a });').verdict == ["authenticated may not execute log_audit()"]
    assert one('await supabase.rpc("pipeline_transition", { p: 1 });').verdict == [
        "authenticated may not execute pipeline_transition()"]                         # arrives with 007, not part of 009


def test_storage_and_built_ins_are_not_data_statements():
    found = statements("const a = Array.from(set);\nconst b = Buffer.from(text, 'utf8');\n"
                       "const dl = await ctx.supabase.storage.from(row.bucket_id).download(row.storage_key);\n")
    assert [(s.kind, s.calls) for s in found] == [("storage", ["download"])]
    assert found[0].verdict == []


@pytest.mark.parametrize("source", [
    "await supabase.from(table).select('*');",                                        # a name only known at run time
    "await supabase.from(`jobs_${year}`).select('*');",
    "await supabase.rpc(fn, {});",
    'await supabase.from("jobs").select(columns);',
    'await supabase.from("evidence_facts").insert({ ...fact, claim });',              # a spread: written columns unknown
    'await supabase.from("evidence_facts").update(patch).eq("id", id);',
    'await supabase.from("jobs").select("id").eq(column, value);',
    'await supabase.from("jobs").select("id").or(`${column}.eq.1`);',                 # a column put in at run time
    'await supabase.from("jobs").select("id").or(filters);',
    'await supabase.from("jobs").select("id").order("provider", { referencedTable: "job_sources" });',
    'await supabase.from("jobs").select("id").fancy("x");',                           # a call this check does not know
    'const t = supabase.from("jobs");',                                              # nothing called on it here
    "const r = await fetch(`${url}/rest/v1/jobs?select=*`);",                         # a raw path
    'await supabase.schema("private").from("jobs").select("id");',
    'supabase.channel("room").on("postgres_changes", { event: "*", schema: "public" }, cb).subscribe();',
    'await supabase["from"]("jobs").select("id");',
    'await supabase.from("jobs").select("id").eq("title", s.replace(/\'/g, ""));',   # a quote that never closes on its line
])
def test_what_cannot_be_read_for_certain_fails_instead_of_being_guessed(source):
    assert unreadable(source), source


def test_every_occurrence_is_accounted_for_even_where_the_reading_of_comments_could_be_wrong():
    comment_line = statements('// was: supabase.from("jobs").select("*")\n/* supabase.rpc("log_audit") */\n')
    assert [(s.kind, s.verdict) for s in comment_line] == [("comment", []), ("comment", [])]

    trailing = statements('const n = 1; // then supabase.from("applications").select("*")\n')
    assert trailing[0].kind == "comment" and trailing[0].verdict and "shares its line" in trailing[0].verdict[0]
    block = statements('/*\n   supabase.from("applications").select("*")\n*/\n')
    assert block[0].kind == "comment" and block[0].verdict

    quoted = statements("""const hint = "call supabase.from('jobs') first";\n""")
    assert quoted[0].kind == "string" and "inside a string" in quoted[0].verdict[0]

    # a URL in page text starts what looks like a comment: the statement after it on the line is not dropped
    hidden = statements('const page = <a>http://example.test</a>; await supabase.from("applications").select("*");\n')
    assert hidden[0].verdict, "an occurrence the lexer placed in a comment was dropped without a word"


def test_an_apostrophe_in_page_text_does_not_spoil_a_statement_elsewhere_in_the_file():
    source = ("export function Page() {\n  return <p>You haven't uploaded a CV yet.</p>;\n}\n"
              'export const load = async () => await supabase.from("jobs").select("id").limit(5);\n')
    code, _, hazards = ac.lex(source)
    assert hazards == [2] and len(code) == len(source)
    st = one(source)
    assert (st.target, st.verdict) == ("jobs", [])


def test_the_lexer_blanks_comments_keeps_strings_and_knows_code_inside_a_template():
    source = 'const a = "x // not a comment"; // gone\nconst b = `k ${ fn("y") /* c */ } z`;\n'
    code, kind, hazards = ac.lex(source)
    assert code == 'const a = "x // not a comment";        \nconst b = `k ${ fn("y")         } z`;\n'
    assert hazards == []
    assert kind[source.index("not a comment")] == 1 and kind[source.index("gone")] == 2
    assert kind[source.index("fn(")] == 0 and kind[source.index(" z`")] == 1 and kind[source.index('"y"') + 1] == 1


def test_a_string_constant_counts_only_when_it_is_certain():
    top = 'const COLUMNS = "id, title";\nexport const f = async () => await supabase.from("jobs").select(COLUMNS).limit(1);\n'
    assert one(top).columns == ["id", "title"]
    assert one('const TABLE = "jobs";\nawait supabase.from(TABLE).select("id");\n').target == "jobs"
    for uncertain in (
        'function f() {\n  const COLUMNS = "id";\n  return supabase.from("jobs").select(COLUMNS);\n}\n',      # not top level
        'const COLUMNS = "id";\nfunction g() { const COLUMNS = "salary"; }\nawait supabase.from("jobs").select(COLUMNS);\n',
        'const columns = "id";\nawait supabase.from("jobs").select(columns);\n',                                 # not a constant by name
        'const COLUMNS = "id, " + extra;\nawait supabase.from("jobs").select(COLUMNS);\n',                       # put together
    ):
        assert unreadable(uncertain), uncertain


def test_a_client_with_another_key_or_a_secret_name_is_reported():
    assert ac.client_keys("apps/web/src/lib/supabase/server.ts", CLIENT) == []
    assert ac.client_keys("a.ts", "export function createClient() { return make(); }\nconst c = createClient();\n") == []
    assert ac.client_keys("a.ts", 'const FORBIDDEN = ["SUPABASE_SECRET_KEY", "SUPABASE_SERVICE_ROLE_KEY"] as const;\n') == []
    bad = ac.client_keys("a.ts", "const admin = createClient(url, process.env.SUPABASE_SECRET_KEY!);\n")
    assert len(bad) == 2 and "reads SUPABASE_SECRET_KEY" in bad[0] and "not the publishable one" in bad[1]
    assert ac.client_keys("a.ts", 'const k = process.env["SUPABASE_SERVICE_ROLE_KEY"];\n')
    assert ac.client_keys("a.ts", "const c = createBrowserClient(url, key);\n")


# ---- the run: git objects only ---------------------------------------------------------------------------------------
GOOD = ('export const jobs = async () => await supabase.from("jobs").select("id, title").limit(5);\n'
        'export const review = async (id: string) => await supabase.rpc("review_fact", { p_fact_id: id });\n')
BAD = 'export const all = async () => await supabase.from("applications").select("*");\n'


def git(root: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(root), "-c", "user.name=T", "-c", "user.email=t@example.test",
                    "-c", "commit.gpgsign=false", *args], check=True, capture_output=True)


@pytest.fixture()
def app(tmp_path: Path) -> Path:
    root = tmp_path / "checkout"
    for name, text in (("apps/web/src/lib/db/jobs.ts", GOOD), ("apps/web/src/lib/supabase/server.ts", CLIENT),
                       ("apps/web/tests/jobs.test.ts", BAD), ("apps/web/next.config.ts", "export default {};\n"),
                       ("agents/worker.ts", BAD)):
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "app")
    return root


def run(argv: list[str]) -> tuple[int, str]:
    out = io.StringIO()
    with redirect_stdout(out):
        code = ac.main(argv)
    return code, out.getvalue()


def test_the_run_reads_the_commit_and_never_the_working_files(app, tmp_path):
    report = ac.run_check(app, "HEAD", "009")
    assert report["failed"] == 0 and report["kind"] == "live-app-check"
    assert (report["files"], report["relations_read"], report["functions_called"]) == (3, ["jobs"], ["review_fact"])

    (app / "apps/web/src/lib/db/jobs.ts").write_text(GOOD + BAD, encoding="utf-8")       # changed, not committed
    again = ac.run_check(app, "HEAD", "009")
    assert again["failed"] == 0 and again["relations_read"] == ["jobs"], "the working file was read"

    inside = app / "apps" / "web"                                        # started from a folder inside the repository:
    assert ac.run_check(inside, "HEAD", "009")["relations_read"] == ["jobs"]          # the same answer, the same 3 files
    assert ac.run_check(inside, "HEAD", "009")["files"] == 3
    named_inside = [c["check"] for c in ac.run_check(app, "HEAD", "009", inside)["checks"] if not c["ok"]]
    assert named_inside[0].startswith("the folder named is the top of a git checkout")

    with_checkout = ac.run_check(app, "HEAD", "009", app)
    failed = [c for c in with_checkout["checks"] if not c["ok"]]
    assert len(failed) == 1 and "no changed or untracked file" in failed[0]["check"]
    assert failed[0]["detail"] == "1 file(s): apps/web/src/lib/db/jobs.ts"           # which file, so the owner can act on it

    git(app, "commit", "-q", "-am", "the app now reads applications")
    code, text = run(["--repo", str(app), "--ref", "HEAD", "--matrix", "009", "--checkout", str(app),
                      "--out", str(tmp_path / "report.json")])
    assert code == 1 and "[FAIL] every relation the app reads is readable" in text
    saved = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))
    assert saved["failed"] == 1 and saved["checkout"] == str(app.resolve())
    assert [c["ok"] for c in saved["checks"]][-3:] == [True, True, True]


def test_exit_codes_and_an_unknown_ref(app):
    assert run(["--repo", str(app), "--ref", "HEAD"])[0] == 0
    code, text = run(["--repo", str(app), "--ref", "no-such-branch"])
    assert code == 2 and text.startswith("REFUSED:")


def _has(commit: str) -> bool:
    r = subprocess.run(["git", "-C", str(REPO), "cat-file", "-e", f"{commit}^{{commit}}"], capture_output=True, check=False)
    return r.returncode == 0


@pytest.mark.skipif(not _has(APP_IN_USE), reason="the commit of the app in use is not in this repository")
def test_the_app_in_use_on_24_nov_is_inside_the_009_matrix():
    report = ac.run_check(REPO, APP_IN_USE, "009")
    assert report["failed"] == 0, [c for c in report["checks"] if not c["ok"]]
    assert (len(report["relations_read"]), len(report["functions_called"])) == (13, 14)        # plan 31, section 8.1
    assert [(w["kind"], w["relation"], w["columns"]) for w in report["writes"]] == [
        ("insert", "evidence_facts", ["owner_id", "profile_id", "category", "claim", "source_ref"]),
        ("update", "evidence_facts", ["category", "claim", "source_ref"])]
    assert report["not_statements"] == [] and len(report["storage_calls"]) == 4


@pytest.mark.skipif(not _has(THIS_BRANCH), reason="the commit of this branch's web code is not in this repository")
def test_the_newer_web_code_needs_007_and_008_and_is_inside_the_008_matrix():
    assert ac.run_check(REPO, THIS_BRANCH, "008")["failed"] == 0
    early = ac.run_check(REPO, THIS_BRANCH, "009")
    assert [c["check"].split(" is ")[0] for c in early["checks"] if not c["ok"]] == [
        "every relation the app reads", "every function the app calls"]
