#!/usr/bin/env python3
"""P4.5 backup helpers (docs/v2/31, section 3): the owner's backup before any change, and the proof that it works.

    python3 scripts/live_backup.py dump --repo-root <checkout> --live-env <checkout>/private/internpilot2/live/live.env \\
        --expect-ref <live ref> --expect-server-fingerprint <sha256> --pg-bin <PostgreSQL 17 bin dir> \\
        --out <a new private folder of the owner's choosing> [--exclude-table <auth or storage table> ...]
    python3 scripts/live_backup.py restore-test --repo-root <checkout> --backup <that folder> --pg-bin <PostgreSQL 17 bin dir>
        [--files <the folder that holds <bucket>/ sub-folders; default <that folder>/files>] [--no-files]
        [--clear-leftovers]

Both are run by the owner. For the live project, `dump` with --live-env and `restore-test` with --repo-root ask for
a terminal: started from a pipe or a script that sets up none, they refuse before they read anything. That guards
against mistakes; it is not a barrier, since any process can open a pseudo-terminal. That the backup is the owner's
own step remains a rule for whoever runs these tools. The dump holds the owner's real data: it is never read, copied or
uploaded by anyone else, and it never enters git. What may be read afterwards is the record this tool files in the evidence folder:
counts, digests, sizes, versions, times and exit codes. No name of a stored file, no row value, no password.

`dump` (the only command that contacts the database; it only reads):
  - the same target rules as scripts/live_rollout.py: the owner-approved live target, typed --expect-ref, the server
    fingerprint the approval binds; or --local-dsn for a rehearsal on this machine, with its own --evidence-dir;
  - before anything is dumped it names every table the role may not read, and every table where row-level security
    would stop pg_dump (pg_dump switches row security off and fails at the first table it cannot read in full);
  - --exclude-table leaves out a table of auth or storage that the owner names, for instance one of Supabase's own
    that the role may not read. The record lists it as NOT in the backup. The application's tables, the migration
    history, the Auth users and the stored-object and bucket records can never be left out;
  - one REPEATABLE READ, READ ONLY transaction. In it the tool proves where it is, checks that the connecting role
    may read every table and sequence of the schemas in the backup (a refused table is reported before anything is
    dumped, never skipped), records what the database holds at that instant (row counts and digests, never values),
    and exports its snapshot;
  - PostgreSQL's own `pg_dump` of the same major version, custom format, of exactly these schemas: public,
    supabase_migrations, auth and storage. It is given that snapshot, so the dump and the record are the same
    instant. The password travels in the environment, never in an argument; TLS stays verify-full;
  - the output folder must be new or empty and must not be a tracked or trackable place in a git checkout. Folder
    0700, files 0600. The record says what the dump holds: its SHA-256 and size, and that it lists table data for
    exactly the tables recorded.

`restore-test` (offline; nothing is contacted): the dump is restored into a throwaway PostgreSQL cluster of the same
major version that listens on no network address, in a private temporary folder that is removed at the end. If
an earlier run was cut off and left such a folder behind, this one refuses to start until --clear-leftovers stops and
removes it: restored rows never lie around unnoticed. The
restored database must equal the record of the dump's snapshot: the table list, every row count and record digest,
the Auth users, the stored-object records, the migration history, and in structure the schema inventory, every grant
of every role in the dumped schemas, the default privileges, the bucket rows, the owners and the policies. It prints
counts only.

The owner's copy of the stored files (added in review). No database dump contains a stored file, and no tool of this
plan reads Storage. The owner downloads the files in the dashboard into `files/<bucket>/` inside the backup folder.
The restore test then hashes them and compares them with the restored dump: per bucket as many files as
stored-object records; for every document that still has a stored file and records a SHA-256 and a size, a file with
exactly those; and, where the records hold sizes, the same sizes. The record shows each file's size and SHA-256 and
a digest of its path, never the path. --no-files says in the record that the files were not checked.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "agents" / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import live_rollout as lr
import psycopg
import staging_validate as sv
from psycopg import sql

from internpilot import dbcheck, livecheck, privileges
from internpilot import live_target as lt
from internpilot.targets import TargetRefused, checked_repo_root, scrub

SCHEMAS = ("public", "supabase_migrations", "auth", "storage")
EXCLUDABLE = ("auth", "storage")                     # only Supabase's own schemas; never public or the migration history
NEVER_LEFT_OUT = ("auth.users", "storage.objects", "storage.buckets")   # the account, the stored-object and bucket records
BUCKETS = tuple(str(b[0]) for b in dbcheck.BUCKETS_AFTER_008)
PHASE_DUMP, PHASE_RESTORE = "live-backup", "live-backup-restore"
DUMP_FILE, RECORD_FILE = "database.dump", "backup-record.json"
RESTORE_RECORD, RESTORE_LOG, FILES_DIR = "restore-test-record.json", "restore-test.log", "files"
APP_NAME = "internpilot-live-backup"
SESSION_SETTINGS = ("TimeZone", "DateStyle", "IntervalStyle", "extra_float_digits", "bytea_output")
STRUCTURE_PARTS = ("catalogue", "acl", "grants", "default_acl", "buckets", "owners", "policies")
IGNORED_FILES = (".DS_Store",)                       # what Finder leaves in a folder; never a stored file
THROWAWAY_SETTINGS: dict[str, str] = {}             # a rehearsal may give the throwaway server other defaults
# No password file and no service file of the caller's reach a PostgreSQL tool: both names point at nothing.
TOOL_ENV = {"PATH": "/usr/bin:/bin", "LC_ALL": "C", "PGPASSFILE": "/nonexistent/internpilot/pgpass",
            "PGSERVICEFILE": "/nonexistent/internpilot/pg_service.conf"}
say, check, report_all = sv.say, sv.check, sv.report_all
Check = tuple[str, bool, str]


# ---- the PostgreSQL tools ---------------------------------------------------------------------------------------------
def tool(pg_bin: Path, name: str) -> tuple[Path, str, int | None]:
    """(path, version line, major version) of one PostgreSQL program in --pg-bin; the major is None when it does not run."""
    path = pg_bin / name
    try:
        r = subprocess.run([str(path), "--version"], capture_output=True, text=True, check=False, env=TOOL_ENV, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return path, "", None
    m = re.search(r"\(PostgreSQL\)\s+(\d+)", r.stdout or "")
    return path, (r.stdout or "").strip(), int(m.group(1)) if r.returncode == 0 and m else None


def libpq_env(dsn: str) -> dict[str, str]:
    """The connection as environment variables for pg_dump. The password is never an argument, and nothing of the
    caller's shell reaches the tool: no service file, no password file, no other PG* variable."""
    p = psycopg.conninfo.conninfo_to_dict(dsn)
    env = {**TOOL_ENV, "PGAPPNAME": APP_NAME, "PGCONNECT_TIMEOUT": "15"}
    for key, var in (("host", "PGHOST"), ("port", "PGPORT"), ("user", "PGUSER"), ("password", "PGPASSWORD"),
                     ("dbname", "PGDATABASE"), ("sslmode", "PGSSLMODE"), ("sslrootcert", "PGSSLROOTCERT"),
                     ("gssencmode", "PGGSSENCMODE")):
        if p.get(key) is not None:
            env[var] = str(p[key])
    return env


def dump_command(pg_dump: Path, out_file: Path, snapshot: str | None, schemas: tuple[str, ...] = SCHEMAS,
                 left_out: tuple[str, ...] | list[str] = ()) -> list[str]:
    """pg_dump's arguments: no connection detail among them. --strict-names: a schema that is not there is an error.
    A table left out is named exactly (quoted), so no pattern can match more than that one table."""
    args = [str(pg_dump), "--format=custom", f"--file={out_file}", "--strict-names", "--no-password", "--lock-wait-timeout=30s"]
    if snapshot:
        args.append(f"--snapshot={snapshot}")
    args += [f"--schema={s}" for s in schemas]
    return [*args, *[f'--exclude-table="{t.split(".")[0]}"."{t.split(".")[1]}"' for t in left_out]]


def exclusions(values: list[str] | None) -> list[str]:
    """The tables the owner named to leave out, checked before anything is contacted."""
    out: list[str] = []
    for value in values or []:
        name = value.strip()
        m = re.fullmatch(r"([a-z_][a-z0-9_]*)\.([a-z_][a-z0-9_]*)", name)
        if not m:
            raise TargetRefused("--exclude-table takes <schema>.<table> in plain lower-case names")
        if m.group(1) not in EXCLUDABLE:
            raise TargetRefused("only tables of auth and storage can be left out: the application's tables and the migration "
                                "history never are")
        if name in NEVER_LEFT_OUT:
            raise TargetRefused(f"{name} is never left out: the backup needs the Auth users and the stored-object and bucket "
                                "records")
        if name not in out:
            out.append(name)
    return sorted(out)


def _kept(name: str, left_out: list[str] | tuple[str, ...]) -> bool:
    """False for a table left out, and for its columns."""
    return not any(name == t or name.startswith(t + ".") for t in left_out)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def toc_summary(text: str) -> dict[str, Any]:
    """What `pg_restore --list` says a dump holds: the tables it has data for, and how many entries of the kinds the
    plan names (policies, grants, default privileges)."""
    data: list[list[str]] = []
    kinds: Counter[str] = Counter()
    for line in text.splitlines():
        m = re.match(r"^\d+; \d+ \d+ (DEFAULT ACL|TABLE DATA|ROW SECURITY|POLICY|ACL|SCHEMA|TABLE|FUNCTION|SEQUENCE SET)\b ?(.*)$", line)
        if not m:
            continue
        kinds[m.group(1)] += 1
        if m.group(1) == "TABLE DATA":
            parts = m.group(2).split(" ")
            if len(parts) >= 3:
                data.append([parts[0], " ".join(parts[1:-1])])
    return {"table_data": sorted(data), "entries": dict(sorted(kinds.items()))}


# ---- where a backup may be written -------------------------------------------------------------------------------------
def output_refusal(out: Path) -> str | None:
    """Why this folder may not receive a backup (None: it may). A backup never overwrites anything and never lands
    where git could pick it up."""
    if out.is_symlink():
        return "the output folder is a symbolic link"
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        return "the output folder exists and is not empty: a backup never overwrites anything"
    parent = out if out.exists() else out.parent
    if not parent.is_dir():
        return "the folder that would hold the output folder does not exist"
    env = {**os.environ, "GIT_OPTIONAL_LOCKS": "0"}
    inside = subprocess.run(["git", "-C", str(parent), "rev-parse", "--is-inside-work-tree"], capture_output=True, text=True,
                            check=False, env=env)
    if inside.returncode == 0 and inside.stdout.strip() == "true":
        ignored = subprocess.run(["git", "-C", str(parent), "check-ignore", "-q", str(out.resolve())], capture_output=True,
                                 check=False, env=env)
        if ignored.returncode != 0:
            return "the output folder is inside a git checkout and not ignored there: a backup never goes where git can pick it up"
    return None


# ---- what the database holds at the snapshot ---------------------------------------------------------------------------
def _rows(conn: Any, query: str, args: Any = None) -> list[list[Any]]:
    return [list(r) for r in conn.execute(query, args).fetchall()]


def _row(conn: Any, query: str, args: Any = None) -> tuple[Any, ...]:
    row = conn.execute(query, args).fetchone()
    if row is None:
        raise RuntimeError("a query that must return one row returned none")
    return tuple(row)


def tables_in(conn: Any, schemas: tuple[str, ...] = SCHEMAS, left_out: list[str] | tuple[str, ...] = ()) -> list[list[str]]:
    rows = _rows(conn, """select n.nspname::text, c.relname::text from pg_class c join pg_namespace n on n.oid = c.relnamespace
                           where n.nspname = any(%s) and c.relkind = 'r' order by 1, 2""", (list(schemas),))
    return [r for r in rows if _kept(f"{r[0]}.{r[1]}", left_out)]


def unreadable(conn: Any, schemas: tuple[str, ...] = SCHEMAS) -> list[str]:
    """Tables and sequences of these schemas the connecting role may not read: pg_dump would stop at the first."""
    return [str(r[0]) for r in _rows(conn, """
        select n.nspname || '.' || c.relname from pg_class c join pg_namespace n on n.oid = c.relnamespace
         where n.nspname = any(%s) and ((c.relkind in ('r', 'p') and not has_table_privilege(c.oid, 'SELECT'))
                                        or (c.relkind = 'S' and not has_sequence_privilege(c.oid, 'SELECT'))) order by 1""",
                                         (list(schemas),))]


def policies_of(conn: Any, schemas: tuple[str, ...] = SCHEMAS, left_out: list[str] | tuple[str, ...] = ()) -> list[list[Any]]:
    rows = _rows(conn, """select schemaname::text, tablename::text, policyname::text, permissive::text, roles::text, cmd::text,
                                 coalesce(qual, ''), coalesce(with_check, '') from pg_policies
                           where schemaname = any(%s) order by 1, 2, 3""", (list(schemas),))
    return [r for r in rows if _kept(f"{r[0]}.{r[1]}", left_out)]


def grants_of(conn: Any, schemas: tuple[str, ...] = SCHEMAS, left_out: list[str] | tuple[str, ...] = ()) -> list[list[Any]]:
    """Every privilege every role holds on the schemas of the backup and on what they contain: relations, sequences,
    columns, functions and the schemas themselves, one row per grant with its grantor. An object nobody ever granted
    on counts with PostgreSQL's built-in defaults, so a restore that leaves them implicit compares equal."""
    rows = _rows(conn, """
      with o(kind, name, acl) as (
        select case c.relkind when 'S' then 'sequence' else 'relation' end, format('%%I.%%I', n.nspname, c.relname),
               coalesce(c.relacl, acldefault((case when c.relkind = 'S' then 's' else 'r' end)::"char", c.relowner))
          from pg_class c join pg_namespace n on n.oid = c.relnamespace
         where n.nspname = any(%(schemas)s) and c.relkind in ('r', 'p', 'v', 'm', 'f', 'S')
        union all
        select 'column', format('%%I.%%I.%%I', n.nspname, c.relname, a.attname), a.attacl
          from pg_attribute a join pg_class c on c.oid = a.attrelid join pg_namespace n on n.oid = c.relnamespace
         where n.nspname = any(%(schemas)s) and a.attnum > 0 and not a.attisdropped and a.attacl is not null
        union all
        select 'function', format('%%I.%%I(%%s)', n.nspname, p.proname, pg_get_function_identity_arguments(p.oid)),
               coalesce(p.proacl, acldefault('f'::"char", p.proowner))
          from pg_proc p join pg_namespace n on n.oid = p.pronamespace
         where n.nspname = any(%(schemas)s) and """ + privileges.NOT_EXTENSION_MEMBER + """
        union all
        select 'schema', n.nspname::text, coalesce(n.nspacl, acldefault('n'::"char", n.nspowner))
          from pg_namespace n where n.nspname = any(%(schemas)s))
      select o.kind, o.name, case when x.grantee = 0 then 'PUBLIC' else pg_get_userbyid(x.grantee)::text end,
             x.privilege_type::text, x.is_grantable, pg_get_userbyid(x.grantor)::text
        from o cross join lateral aclexplode(o.acl) x order by 1, 2, 3, 4, 6""", {"schemas": list(schemas)})
    return [r for r in rows if r[0] == "schema" or _kept(str(r[1]), left_out)]


def structure(conn: Any, schemas: tuple[str, ...] = SCHEMAS, left_out: list[str] | tuple[str, ...] = ()) -> dict[str, Any]:
    """What a backup must hold besides rows (plan 31, section 3): the schema inventory of public; the grants, both as
    the project's own exact-grants record of the API roles and as every grant of every role in the dumped schemas;
    the default privileges there; the bucket rows; the owners; and the policies."""
    out: dict[str, Any] = livecheck.normal({
        "catalogue": dbcheck.catalogue_snapshot(conn),
        "acl": privileges.acl_snapshot(conn, default_roles=(lr.OWNER,)),
        "grants": grants_of(conn, schemas, left_out),
        "default_acl": [list(r) for r in sv.live_default_acl(conn) if r[1] in schemas],
        "buckets": dbcheck.buckets(conn),
        "owners": livecheck.object_owners(conn),
        "policies": policies_of(conn, schemas, left_out)})
    return out


def _entries(rows: Any) -> list[str]:
    """The rows of one part as texts in one fixed order: a server sorts names by its own collation, a fact is the same
    fact wherever it stands in the list."""
    return sorted(json.dumps(r, sort_keys=True) for r in rows) if isinstance(rows, list) else [json.dumps(rows, sort_keys=True)]


def structure_differences(recorded: dict[str, Any], restored: dict[str, Any]) -> list[str]:
    """Which parts differ between the record of the snapshot and the restored database (empty: none)."""
    a, b = lr.canonical_defaults(livecheck.normal(recorded)), lr.canonical_defaults(livecheck.normal(restored))
    out: list[str] = []
    for part in STRUCTURE_PARTS:
        x, y = a.get(part), b.get(part)
        pairs = ([(f"{part}.{k}", x.get(k), y.get(k)) for k in sorted(set(x) | set(y))]
                 if isinstance(x, dict) and isinstance(y, dict) else [(part, x, y)])
        for name, left, right in pairs:
            lx, ly = _entries(left), _entries(right)
            if lx != ly:
                missing = len([e for e in lx if e not in set(ly)])
                new = len([e for e in ly if e not in set(lx)])
                out.append(f"{name}: {missing} recorded entries are missing after the restore, {new} are new")
    return out


def snapshot_facts(conn: Any, schemas: tuple[str, ...] = SCHEMAS, left_out: list[str] | tuple[str, ...] = ()) -> dict[str, Any]:
    """Everything the restore test compares with, read inside the transaction whose snapshot the dump uses."""
    facts: dict[str, Any] = livecheck.normal({
        "left_out": list(left_out),
        "tables": tables_in(conn, schemas, left_out),
        "history": lr.names([list(r) for r in sv.history_with_digests(conn)]),
        "data": livecheck.data_record(conn),
        "documents": livecheck.documents(conn),
        "structure": structure(conn, schemas, left_out),
        "roles": [r[0] for r in _rows(conn, "select rolname::text from pg_roles where rolname !~ '^pg_' order by 1")],
        "extensions": _rows(conn, """select e.extname::text, n.nspname::text, e.extversion::text from pg_extension e
                                      join pg_namespace n on n.oid = e.extnamespace order by 1"""),
        "settings": {s: str(_row(conn, "select current_setting(%s)", (s,))[0]) for s in SESSION_SETTINGS}})
    return facts


# ---- dump --------------------------------------------------------------------------------------------------------------
def preconnect(target: lr.Target, root: Path, fp: str, ev: sv.Evidence) -> bool:
    """The live target is the one the owner approved, and the fingerprint is the one the approval binds. Nothing has
    been contacted when this runs."""
    if not isinstance(target, lt.LiveTarget):
        return True
    say("## pre-connection target verification (nothing has been contacted yet)")
    shown = [check(n, ok, d) for n, ok, d in lt.live_preconnect_checks(target, root)]
    bound = lt.approved_fingerprint(root)
    shown.append(check("the expected fingerprint is the one the owner bound into the approval", bound is not None and bound == fp,
                       f"{(bound or 'not bound yet')[:16]}…"))
    ev.data["preconnect"] = [{"check": n, "ok": ok, "detail": d} for n, ok, d in sv.RESULTS]
    return all(shown)


def cmd_dump(a: argparse.Namespace) -> int:
    say(f"# P4.5 backup — dump — {datetime.now().astimezone().isoformat(timespec='seconds')}")
    fp = (a.expect_server_fingerprint or "").strip().lower()
    out = Path(a.out).expanduser()
    try:
        if a.live_env and not a.repo_root:
            raise TargetRefused("--repo-root <your checkout> is required with --live-env: the live files and records are read "
                                "from that checkout's private/ folder, never from where the tools lie")
        root = checked_repo_root(a.repo_root) if a.repo_root else ROOT
        target = lr.resolve_target(a, root)
        live = isinstance(target, lt.LiveTarget)
        if live and a.evidence_dir:
            raise TargetRefused("--evidence-dir belongs to a local rehearsal; the live project's records go to its own folder")
        if not live and not a.evidence_dir:
            raise TargetRefused("a local rehearsal needs its own --evidence-dir, so that it can never mix with the live records")
        if not re.fullmatch(r"[0-9a-f]{64}", fp):
            raise TargetRefused("--expect-server-fingerprint <64 hex characters> is required (from the read-only connect)")
        why = output_refusal(out)
        if why:
            raise TargetRefused(why)
        left_out = exclusions(a.exclude_table)
        pg_dump, version, major = tool(Path(a.pg_bin), "pg_dump")
        pg_restore, _, restore_major = tool(Path(a.pg_bin), "pg_restore")
        if major is None or restore_major != major:
            raise TargetRefused("--pg-bin must hold pg_dump and pg_restore of one PostgreSQL version")
        env = libpq_env(target.dsn)
        if live and env.get("PGSSLMODE") != "verify-full":
            raise TargetRefused("the live connection is not verify-full")
    except TargetRefused as e:
        say(f"REFUSED: {e}")
        return 2
    say(f"target: {target.label()}")
    ev = sv.Evidence(Path(a.evidence_dir) if a.evidence_dir else root / lt.LIVE_EVIDENCE_DIR, PHASE_DUMP)
    ev.data.update(server_fingerprint=fp, target="live" if live else "local", pg_dump=version, schemas=list(SCHEMAS))
    if not preconnect(target, root, fp, ev):
        say("REFUSED: the target does not match the owner's approval; no connection was opened")
        ev.data["refused"] = "pre-connection verification failed"
        ev.finish()
        return 2
    record: dict[str, Any] = {"kind": PHASE_DUMP, "target": "live" if live else "local", "server_fingerprint": fp,
                              "schemas": list(SCHEMAS), "pg_dump": version, "pg_major": major,
                              "started_at": datetime.now().astimezone().isoformat(timespec="seconds")}
    dump_path = out / DUMP_FILE
    code, err = -1, ""
    try:
        with psycopg.connect(target.dsn, autocommit=False, application_name=APP_NAME, connect_timeout=15) as conn:
            conn.read_only = True
            conn.isolation_level = psycopg.IsolationLevel.REPEATABLE_READ
            try:
                say("## the database, in one REPEATABLE READ, READ ONLY transaction")
                row = _row(conn, "select current_setting('transaction_read_only'), current_setting('transaction_isolation'), "
                                 "current_setting('server_version_num')::int, current_setting('server_version')")
                ok = check("one read-only transaction with one snapshot holds everything that follows", tuple(row[:2]) == ("on", "repeatable read"),
                           f"read_only={row[0]}, isolation={row[1]}")
                ok &= lr.identity_checks(conn, target, fp)
                ok &= check(f"pg_dump is of the server's major version ({row[3]})", int(row[2]) // 10000 == major, version)
                present = {r[0] for r in _rows(conn, "select nspname::text from pg_namespace where nspname = any(%s)", (list(SCHEMAS),))}
                ok &= check(f"the schemas of the backup exist: {', '.join(SCHEMAS)}", present == set(SCHEMAS),
                            f"missing: {', '.join(sorted(set(SCHEMAS) - present)) or 'none'}")
                exists = {r[0] for r in _rows(conn, """select n.nspname || '.' || c.relname from pg_class c
                                                         join pg_namespace n on n.oid = c.relnamespace
                                                        where c.relkind in ('r', 'p') and n.nspname || '.' || c.relname = any(%s)""",
                                              (left_out,))}
                if left_out:
                    ok &= check(f"every table named to leave out is a table of the backup's schemas: {', '.join(left_out)}",
                                exists == set(left_out), f"not found: {', '.join(sorted(set(left_out) - exists))}" if exists != set(left_out) else "")
                refused = [t for t in unreadable(conn) if t not in left_out] if present == set(SCHEMAS) else []
                ok &= check("the connecting role may read every table and sequence of these schemas: nothing would be skipped",
                            not refused, f"{len(refused)} refused: {', '.join(refused[:6])}" if refused else "")
                blocked = [t for t in livecheck.rls_blockers(conn, SCHEMAS) if t not in left_out]
                ok &= check("row-level security will not stop the dump: the connecting role bypasses it, or owns every table "
                            "that has it on", not blocked, f"it would stop at: {', '.join(blocked[:6])}" if blocked else "")
                if not ok:
                    say("REFUSED: a check above failed; nothing was dumped")
                    ev.finish()
                    return 1
                snapshot = None if a.no_shared_snapshot else str(_row(conn, "select pg_export_snapshot()")[0])
                facts = snapshot_facts(conn, SCHEMAS, left_out)
                record.update(facts, shared_snapshot=snapshot is not None)
                if left_out:
                    say(f"  left out, and NOT in this backup: {', '.join(left_out)}")
                say(f"  recorded at the snapshot: {len(facts['tables'])} tables in {len(SCHEMAS)} schemas, "
                    f"{sum(n or 0 for n in facts['data']['rows'].values())} rows in public, Auth users and stored-object records by count")
                out.mkdir(mode=0o700, exist_ok=True)
                out.chmod(0o700)
                say("## pg_dump (it only reads; the password is in its environment, never in an argument)")
                r = subprocess.run(dump_command(pg_dump, dump_path, snapshot, SCHEMAS, left_out), capture_output=True, text=True,
                                   check=False, env=env)
                code, err = r.returncode, scrub((r.stderr or "") + (r.stdout or ""), sv.SECRETS)
                xid = _row(conn, "select txid_current_if_assigned()")[0]
                check("no transaction id was assigned in this session: it wrote nothing", xid is None, f"txid_current_if_assigned={xid}")
            finally:
                conn.rollback()
    except TargetRefused as e:
        say(f"REFUSED: {e}")
        ev.data["refused"] = str(e)
        ev.finish()
        return 2
    except psycopg.Error as e:
        check("the database could be read", False, scrub(f"{type(e).__name__}: {str(e).splitlines()[0] if str(e) else ''}", sv.SECRETS)[:200])
        ev.finish()
        return 1
    record["finished_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
    if dump_path.is_file():
        dump_path.chmod(0o600)                           # also what a dump that failed half-way left
    good = check("pg_dump exit 0", code == 0, f"exit {code}" + (f": {err.strip().splitlines()[-1][:200]}" if code and err.strip() else ""))
    if good and dump_path.is_file():
        listing = subprocess.run([str(pg_restore), "--list", str(dump_path)], capture_output=True, text=True, check=False, env=TOOL_ENV)
        toc = toc_summary(listing.stdout or "")
        record["dump"] = {"file": DUMP_FILE, "bytes": dump_path.stat().st_size, "sha256": sha256_file(dump_path),
                          "finished_at": record["finished_at"], "toc": toc["entries"]}
        check("the dump can be listed, and it holds table data for exactly the tables recorded at its snapshot",
              listing.returncode == 0 and toc["table_data"] == record["tables"],
              f"{len(toc['table_data'])} of {len(record['tables'])} tables")
        check("it holds every policy and every default-privilege entry recorded for these schemas",
              toc["entries"].get("POLICY", 0) == len(record["structure"]["policies"])
              and toc["entries"].get("DEFAULT ACL", 0) == len(record["structure"]["default_acl"]),
              f"{toc['entries'].get('POLICY', 0)} policies, {toc['entries'].get('DEFAULT ACL', 0)} default-privilege entries")
        say(f"  dump: {record['dump']['bytes']} bytes, sha256 {record['dump']['sha256'][:16]}…")
    record["checks"] = [{"check": n, "ok": ok, "detail": d} for n, ok, d in sv.RESULTS]
    record["failed"] = sum(1 for _, ok, _ in sv.RESULTS if not ok)
    if out.is_dir():
        (out / RECORD_FILE).write_text(json.dumps(record, indent=1, default=str) + "\n", encoding="utf-8")
        (out / RECORD_FILE).chmod(0o600)
    ev.data.update(dump=record.get("dump"), data=record.get("data"), documents=record.get("documents"), tables=len(record.get("tables", [])),
                   left_out=record.get("left_out", []),
                   history=record.get("history"), shared_snapshot=record.get("shared_snapshot"),
                   structure_digests={k: livecheck.digest(v) for k, v in record.get("structure", {}).items()},
                   started_at_local=record["started_at"], finished_at_local=record["finished_at"], folder=out.name)
    path = ev.finish()
    failed = sum(1 for _, ok, _ in sv.RESULTS if not ok)
    say(f"## summary: {len(sv.RESULTS) - failed} passed, {failed} failed — record: {path.name}")
    if failed:
        say("  STOP: this folder is not a backup. Keep the record; nothing was changed in the database.")
    else:
        say("  next: download the stored files into files/<bucket>/ inside this folder, then run restore-test")
    return 0 if failed == 0 else 1


# ---- the throwaway cluster of the restore test ------------------------------------------------------------------------
class Throwaway:
    """A PostgreSQL cluster for one restore test. It listens on no network address: a Unix socket in its own private
    temporary folder is the only way in. The folder, with every restored row, is removed at the end."""

    PREFIX = "ipb-"

    def __init__(self, pg_bin: Path):
        self.pg_bin, self.port = pg_bin, 54329
        self.base = Path(tempfile.mkdtemp(prefix=self.PREFIX))
        self.data = self.base / "data"
        self.started = False
        try:
            self._run("initdb", "-D", str(self.data), "-U", "restore_admin", "--auth-local=trust", "--auth-host=reject",
                      "-E", "UTF8", "--locale=C")
            with (self.data / "postgresql.conf").open("a", encoding="utf-8") as f:
                f.write(f"\nlisten_addresses = ''\nunix_socket_directories = '{self.base}'\nunix_socket_permissions = 0700\n"
                        f"port = {self.port}\nfsync = off\n")
                for key, value in THROWAWAY_SETTINGS.items():
                    f.write(f"{key} = '{value}'\n")
            self._run("pg_ctl", "-D", str(self.data), "-w", "-t", "60", "-l", str(self.base / "server.log"), "start")
            self.started = True
        except BaseException:
            self.remove()                               # never leave a half-made cluster behind
            raise

    @classmethod
    def leftovers(cls) -> list[Path]:
        """Folders of earlier restore tests that did not reach their end. They may hold restored rows."""
        return sorted(p for p in Path(tempfile.gettempdir()).glob(f"{cls.PREFIX}*") if p.is_dir() and not p.is_symlink())

    @classmethod
    def clear(cls, pg_bin: Path) -> int:
        """Stop and remove every leftover; returns how many are still there."""
        for folder in cls.leftovers():
            subprocess.run([str(pg_bin / "pg_ctl"), "-D", str(folder / "data"), "-m", "immediate", "-w", "stop"],
                           capture_output=True, check=False, env=TOOL_ENV)
            shutil.rmtree(folder, ignore_errors=True)
        return len(cls.leftovers())

    def _run(self, name: str, *args: str) -> None:
        r = subprocess.run([str(self.pg_bin / name), *args], capture_output=True, text=True, check=False, env=TOOL_ENV)
        if r.returncode != 0:
            raise RuntimeError(f"{name} exit {r.returncode}: {(r.stderr or r.stdout).strip().splitlines()[-1][:200] if (r.stderr or r.stdout).strip() else ''}")

    def dsn(self, db: str) -> str:
        return f"host={self.base} port={self.port} user=restore_admin dbname={db}"

    def env(self, db: str) -> dict[str, str]:
        return {**TOOL_ENV, "PGHOST": str(self.base), "PGPORT": str(self.port), "PGUSER": "restore_admin", "PGDATABASE": db}

    def remove(self) -> bool:
        if self.started:
            subprocess.run([str(self.pg_bin / "pg_ctl"), "-D", str(self.data), "-m", "immediate", "-w", "stop"],
                           capture_output=True, check=False, env=TOOL_ENV)
        shutil.rmtree(self.base, ignore_errors=True)
        return not self.base.exists()


def creates_public(pg_restore: Path, dump_path: Path) -> bool:
    """Whether the dump itself creates the schema public. pg_dump writes that statement when the schema is not the
    untouched default one, and still writes its grants as changes to the schema a new database starts with. So the
    schema stays, and that one statement is refused by the server, as it must be. The statements are read here in
    memory (definitions only, never rows) and not kept."""
    r = subprocess.run([str(pg_restore), "--section=pre-data", "--file=-", str(dump_path)], capture_output=True, text=True,
                       check=False, env=TOOL_ENV)
    return r.returncode == 0 and re.search(r"^CREATE SCHEMA public;$", r.stdout or "", re.MULTILINE) is not None


def prepare(conn: Any, record: dict[str, Any]) -> list[str]:
    """Before the restore: the roles the dump names (as names only, without login) and the extensions the project has,
    in their schemas, where this machine has them. Returns the extensions it could not provide."""
    have = {r[0] for r in conn.execute("select rolname::text from pg_roles").fetchall()}
    for role in record.get("roles", []):
        if role not in have:
            conn.execute(sql.SQL("create role {} nologin").format(sql.Identifier(str(role))))
    available = {r[0] for r in conn.execute("select name::text from pg_available_extensions").fetchall()}
    missing: list[str] = []
    for name, schema, _ in record.get("extensions", []):
        if name == "plpgsql":
            continue
        if name not in available or (schema in SCHEMAS and schema != "public"):   # the dump creates its own schemas
            missing.append(str(name))
            continue
        try:
            conn.execute(sql.SQL("create schema if not exists {}").format(sql.Identifier(str(schema))))
            conn.execute(sql.SQL("create extension if not exists {} with schema {}").format(
                sql.Identifier(str(name)), sql.Identifier(str(schema))))
        except psycopg.Error:
            missing.append(str(name))
    return missing


# ---- the owner's copy of the stored files ------------------------------------------------------------------------------
def local_files(files_dir: Path) -> tuple[dict[str, list[dict[str, Any]]], list[str]]:
    """({bucket folder: [{bytes, sha256, path_digest}]}, problems). Names never leave this function: a path is kept
    only as a digest. A symbolic link or anything that is not a plain file is a problem, never followed."""
    found: dict[str, list[dict[str, Any]]] = {}
    problems: list[str] = []
    for top in sorted(files_dir.iterdir()):
        if top.name in IGNORED_FILES:
            continue
        if top.is_symlink() or not top.is_dir():
            problems.append("an entry beside the bucket folders that is not a folder")
            continue
        entries: list[dict[str, Any]] = []
        for folder, subdirs, names in os.walk(top, followlinks=False):
            for sub in list(subdirs):
                if (Path(folder) / sub).is_symlink():
                    problems.append(f"a symbolic link in {top.name}")
                    subdirs.remove(sub)
            for name in sorted(names):
                path = Path(folder) / name
                if name in IGNORED_FILES:
                    continue
                if path.is_symlink() or not path.is_file():
                    problems.append(f"an entry in {top.name} that is not a plain file")
                    continue
                entries.append({"bytes": path.stat().st_size, "sha256": sha256_file(path),
                                "path_digest": hashlib.sha256(str(path.relative_to(files_dir)).encode("utf-8")).hexdigest()})
        found[top.name] = sorted(entries, key=lambda e: (e["sha256"], e["bytes"], e["path_digest"]))
    return found, problems


def stored_expectations(conn: Any) -> dict[str, Any]:
    """What the restored dump says about stored files: records per bucket, their sizes where every record of a bucket
    holds one, and the documents that still have a stored file and record a SHA-256 and a size."""
    counts = {str(b): int(n) for b, n in conn.execute("select bucket_id::text, count(*) from storage.objects group by 1").fetchall()}
    has_meta = bool(_row(conn, """select exists (select 1 from pg_attribute where attrelid = 'storage.objects'::regclass
                                                  and attname = 'metadata' and not attisdropped)""")[0])
    sizes: dict[str, list[int]] = {}
    if has_meta:
        for bucket, n, with_size, values in conn.execute("""
                select bucket_id::text, count(*), count(*) filter (where metadata ->> 'size' ~ '^[0-9]+$'),
                       coalesce(array_agg((metadata ->> 'size')::bigint order by (metadata ->> 'size')::bigint)
                                filter (where metadata ->> 'size' ~ '^[0-9]+$'), '{}')
                  from storage.objects group by 1""").fetchall():
            if n == with_size:
                sizes[str(bucket)] = [int(v) for v in values]
    documents = [[str(b), str(s), int(z)] for b, s, z in conn.execute("""
        select d.bucket_id::text, lower(d.sha256), d.size_bytes from public.candidate_documents d
         where d.sha256 is not null and d.size_bytes is not null
           and exists (select 1 from storage.objects o where o.bucket_id = d.bucket_id and o.name = d.storage_key)""").fetchall()]
    return {"counts": counts, "sizes": sizes, "documents": documents}


def compare_files(expected: dict[str, Any], found: dict[str, list[dict[str, Any]]], problems: list[str]) -> tuple[list[Check], dict[str, Any]]:
    """The checks of the owner's copy, in counts only, and what the record keeps of it."""
    counts: dict[str, int] = expected["counts"]
    buckets = sorted(set(BUCKETS) | set(counts))
    unknown = sorted(set(found) - set(buckets))
    per_bucket = {b: {"files": len(found.get(b, [])), "stored_object_records": counts.get(b, 0)} for b in buckets}
    checks: list[Check] = [
        ("the copy holds bucket folders only, and plain files only in them", not problems and not unknown,
         "; ".join([*problems[:3], *([f"{len(unknown)} folder(s) that are not a bucket"] if unknown else [])])),
        ("per bucket there are as many downloaded files as stored-object records",
         all(v["files"] == v["stored_object_records"] for v in per_bucket.values()),
         ", ".join(f"{b} {v['files']}/{v['stored_object_records']}" for b, v in per_bucket.items()))]
    have = Counter((b, f["sha256"], f["bytes"]) for b, files in found.items() for f in files)
    need = Counter((b, s, z) for b, s, z in expected["documents"])
    matched = sum(min(n, have.get(k, 0)) for k, n in need.items())
    checks.append((("every document that still has a stored file and records a SHA-256 and a size has a downloaded file with "
                    "exactly those"), matched == sum(need.values()), f"{matched} of {sum(need.values())} match"))
    sized = {b: s for b, s in expected["sizes"].items() if s}
    if sized:
        same = all(sorted(f["bytes"] for f in found.get(b, [])) == s for b, s in sized.items())
        checks.append(("the downloaded files have the sizes the stored-object records hold", same,
                       f"{len(sized)} bucket(s) with recorded sizes"))
    record = {"checked": True, "buckets": per_bucket, "documents_expected": sum(need.values()), "documents_matched": matched,
              "files": [{"bucket": b, **f} for b, files in sorted(found.items()) for f in files]}
    return checks, record


# ---- restore-test ------------------------------------------------------------------------------------------------------
PUBLIC_EXISTS = "CREATE SCHEMA public;"          # the one statement a new database must refuse (see creates_public)


def restore_errors(stderr: str) -> tuple[int, list[str]]:
    """(errors, the start of each statement that failed). A statement of a dump is a definition or the header of a
    table's data, never a row. The error text itself may quote a row, so it is never printed or recorded: the full
    text stays in the backup folder, beside the dump."""
    m = re.search(r"errors ignored on restore: (\d+)", stderr)
    commands = [line.split("Command was:", 1)[1].strip()[:100] for line in stderr.splitlines() if line.startswith("Command was:")]
    errors = int(m.group(1)) if m else len([line for line in stderr.splitlines() if line.startswith("pg_restore: error:")])
    return errors, commands


def cmd_restore(a: argparse.Namespace) -> int:
    say(f"# P4.5 backup — restore test (offline) — {datetime.now().astimezone().isoformat(timespec='seconds')}")
    backup = Path(a.backup).expanduser()
    try:
        try:
            record = json.loads((backup / RECORD_FILE).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raise TargetRefused(f"{backup.name} holds no readable {RECORD_FILE}: not a folder this tool wrote") from None
        if record.get("kind") != PHASE_DUMP or not isinstance(record.get("dump"), dict) or record.get("failed") != 0:
            raise TargetRefused("the dump in this folder did not pass its own checks: there is nothing to test")
        live = record.get("target") == "live"
        if live and (a.evidence_dir or not a.repo_root):
            raise TargetRefused("a backup of the live project needs --repo-root: its record goes to the live evidence folder")
        if not live and not a.evidence_dir:
            raise TargetRefused("a rehearsal backup needs its own --evidence-dir")
        if a.no_files and a.files:
            raise TargetRefused("give either --files or --no-files")
        root = checked_repo_root(a.repo_root) if a.repo_root else ROOT
        pg_bin = Path(a.pg_bin)
        pg_restore, version, major = tool(pg_bin, "pg_restore")
        if major is None or major != record.get("pg_major") or any(tool(pg_bin, t)[2] != major for t in ("initdb", "pg_ctl")):
            raise TargetRefused(f"--pg-bin must hold PostgreSQL {record.get('pg_major')}: the version that wrote the dump")
        left = len(Throwaway.leftovers())
        if left and (not a.clear_leftovers or Throwaway.clear(pg_bin)):
            raise TargetRefused(f"{left} folder(s) of an earlier restore test that did not finish are still in the temporary "
                                "folder and may hold restored rows; run again with --clear-leftovers to stop and remove them first")
    except TargetRefused as e:
        say(f"REFUSED: {e}")
        return 2
    ev = sv.Evidence(Path(a.evidence_dir) if a.evidence_dir else root / lt.LIVE_EVIDENCE_DIR, PHASE_RESTORE)
    ev.data.update(server_fingerprint=record.get("server_fingerprint"), target=record.get("target"), pg_restore=version,
                   dump=record["dump"], data=record.get("data"), folder=backup.name, left_out=record.get("left_out", []))
    dump_path = backup / DUMP_FILE
    files_dir = Path(a.files).expanduser() if a.files else backup / FILES_DIR
    files_record: dict[str, Any] = {"checked": False, "reason": "--no-files" if a.no_files else "not reached"}
    say("## the dump")
    intact = check("the dump file is the one the record describes: same size, same SHA-256",
                   dump_path.is_file() and dump_path.stat().st_size == record["dump"]["bytes"]
                   and sha256_file(dump_path) == record["dump"]["sha256"], f"sha256 {str(record['dump']['sha256'])[:16]}…")
    cluster: Throwaway | None = None
    removed = True
    try:
        if intact:
            say("## a throwaway PostgreSQL cluster on this machine (no network address; removed at the end)")
            cluster = Throwaway(pg_bin)
            with psycopg.connect(cluster.dsn("postgres"), autocommit=True) as su:
                su.execute("create database restored template template0 encoding 'UTF8'")
            with psycopg.connect(cluster.dsn("restored"), autocommit=True) as su:
                missing = prepare(su, record)
            if missing:
                say(f"  note: extensions of the project this machine does not have: {', '.join(missing)}")
            r = subprocess.run([str(pg_restore), "--no-password", "--dbname=restored", str(dump_path)], capture_output=True,
                               text=True, check=False, env=cluster.env("restored"))
            errors, commands = restore_errors(r.stderr or "")
            if (r.stderr or "").strip():
                (backup / RESTORE_LOG).write_text(r.stderr, encoding="utf-8")
                (backup / RESTORE_LOG).chmod(0o600)
            due = creates_public(pg_restore, dump_path) and commands.count(PUBLIC_EXISTS) == 1      # refused as it must be
            unexpected = [c for c in commands if c != PUBLIC_EXISTS] if due else commands
            wrong = errors - (1 if due else 0)
            check("pg_restore restored every entry of the dump" + (
                ": one statement apart, the dump's own CREATE SCHEMA public, which a new database must refuse" if due else ""),
                  wrong == 0 and not unexpected and r.returncode == (1 if due else 0),
                  f"exit {r.returncode}, {wrong} unexpected error(s)" + (
                      f"; statements: {'; '.join(unexpected[:3])}; full text in {RESTORE_LOG}, inside the backup folder" if wrong else ""))
            ev.data["restore"] = {"exit": r.returncode, "errors": wrong, "expected_refusals": 1 if due else 0,
                                  "statements_with_errors": unexpected[:20], "extensions_missing": missing}
            with psycopg.connect(cluster.dsn("restored"), autocommit=True) as conn:
                for name, value in (record.get("settings") or {}).items():
                    conn.execute("select set_config(%s, %s, false)", (name, value))
                say("## the restored database against the record of the dump's snapshot (counts and digests only)")
                left_out = list(record.get("left_out") or [])
                if left_out:
                    say(f"  left out of this backup when it was taken, so not compared: {', '.join(left_out)}")
                tables = livecheck.normal(tables_in(conn, SCHEMAS, left_out))
                check("the same tables, schema for schema", tables == record["tables"], f"{len(tables)} of {len(record['tables'])}")
                moved = livecheck.data_differences(record["data"], livecheck.normal(livecheck.data_record(conn)))
                check("every row count and record digest, the Auth users and the stored-object records are those recorded",
                      not moved, "; ".join(moved[:3]) or f"{sum(n or 0 for n in record['data']['rows'].values())} rows in public")
                history = lr.names([list(r) for r in sv.history_with_digests(conn)])
                check("the migration history is the one recorded", history == record["history"], f"{len(history)} migration(s)")
                diffs = structure_differences(record["structure"], structure(conn, SCHEMAS, left_out))
                check("in structure: the schema inventory, every grant of every role, the default privileges, the bucket rows, "
                      "the owners and the policies are those recorded", not diffs, "; ".join(diffs[:3]))
                if a.no_files:
                    say("## the owner's copy of the stored files: NOT checked in this run (--no-files)")
                else:
                    say("## the owner's copy of the stored files against the restored dump (counts only; no name is printed)")
                    if check("the folder with the downloaded files is there", files_dir.is_dir() and not files_dir.is_symlink(),
                             files_dir.name):
                        found, problems = local_files(files_dir)
                        file_checks, files_record = compare_files(stored_expectations(conn), found, problems)
                        before = len(sv.RESULTS)
                        report_all(file_checks)
                        files_record["failed"] = sum(1 for _, ok, _ in sv.RESULTS[before:] if not ok)
                    else:
                        files_record = {"checked": False, "reason": "no folder with downloaded files", "failed": 1}
    except (RuntimeError, psycopg.Error, OSError) as e:
        check("the restore test could run to its end", False, scrub(f"{type(e).__name__}: {str(e).splitlines()[0] if str(e) else ''}", sv.SECRETS)[:200])
    finally:
        if cluster is not None:
            removed = cluster.remove()
    if cluster is not None:
        check("the throwaway cluster is stopped and its folder, with every restored row, is removed", removed)
    ev.data["files"] = files_record
    result = {"kind": PHASE_RESTORE, "finished_at": datetime.now().astimezone().isoformat(timespec="seconds"),
              "dump_sha256": record["dump"]["sha256"], "files": files_record,
              "checks": [{"check": n, "ok": ok, "detail": d} for n, ok, d in sv.RESULTS],
              "failed": sum(1 for _, ok, _ in sv.RESULTS if not ok)}
    try:
        (backup / RESTORE_RECORD).write_text(json.dumps(result, indent=1, default=str) + "\n", encoding="utf-8")
        (backup / RESTORE_RECORD).chmod(0o600)
    except OSError:
        check("the result could be written into the backup folder", False)
    path = ev.finish()
    failed = sum(1 for _, ok, _ in sv.RESULTS if not ok)
    say(f"## summary: {len(sv.RESULTS) - failed} passed, {failed} failed — record: {path.name}")
    return 0 if failed == 0 else 1


def main(argv: list[str] | None = None, *, interactive: bool | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="command", required=True)
    d = sub.add_parser("dump", help="the backup itself: one read-only transaction and pg_dump with its snapshot")
    d.add_argument("--live-env", help="the live env file (LIVE_* names), owner-approved")
    d.add_argument("--expect-ref", help="the approved live project ref, typed for this command (required with --live-env)")
    d.add_argument("--repo-root", help="the InternPilot checkout whose private/ folder holds the live files and evidence")
    d.add_argument("--local-dsn", help="offline rehearsal against a throwaway PostgreSQL on this machine")
    d.add_argument("--expect-server-fingerprint", help="SHA-256 of the server's system identifier (from the read-only connect)")
    d.add_argument("--pg-bin", required=True, help="the bin folder of the PostgreSQL version the server runs (pg_dump, pg_restore)")
    d.add_argument("--out", required=True, help="a new or empty private folder for the backup, outside git")
    d.add_argument("--exclude-table", action="append", default=[], metavar="SCHEMA.TABLE",
                   help="leave out this table of auth or storage (repeatable); the record lists it as not in the backup")
    d.add_argument("--no-shared-snapshot", action="store_true",
                   help="only if the server refuses a shared snapshot: the record is then read moments before the dump, not at its instant")
    d.add_argument("--evidence-dir", help="local rehearsal only, and required there")
    r = sub.add_parser("restore-test", help="offline: restore the dump into a throwaway cluster and compare it with the record")
    r.add_argument("--backup", required=True, help="the folder `dump` wrote")
    r.add_argument("--pg-bin", required=True, help="the bin folder of the PostgreSQL version that wrote the dump")
    r.add_argument("--repo-root", help="the InternPilot checkout whose private/ folder holds the evidence (a live backup)")
    r.add_argument("--files", help="the folder with the downloaded stored files, one sub-folder per bucket (default: <backup>/files)")
    r.add_argument("--no-files", action="store_true", help="do not check stored files in this run; the record says so")
    r.add_argument("--clear-leftovers", action="store_true",
                   help="first stop and remove what an earlier restore test that was cut off left in the temporary folder")
    r.add_argument("--evidence-dir", help="rehearsal backups only, and required there")
    a = ap.parse_args(argv)
    sv.RESULTS.clear()
    sv.LINES.clear()
    sv.SECRETS.clear()
    live = bool(a.live_env) if a.command == "dump" else bool(a.repo_root)
    if live and not (sys.stdin.isatty() if interactive is None else interactive):
        say("REFUSED: run this in a terminal: a backup of the live project is made and tested by the owner only; "
            "nothing was read and no connection was opened")
        return 2
    return cmd_dump(a) if a.command == "dump" else cmd_restore(a)


if __name__ == "__main__":
    sys.exit(main())
