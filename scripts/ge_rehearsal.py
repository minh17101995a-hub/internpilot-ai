#!/usr/bin/env python3
"""P4.4 offline rehearsal of G-E (docs/v2/25): every command of scripts/ge_validate.py on a throwaway cluster built like
the staging project after 008, with Supabase's services emulated over the real database (scripts/ge_emulator.py).
Local only; never touches a hosted project.

    INTERNPILOT_SUPABASE_CLI=<pinned supabase 2.122.0 binary> \\
      python3 scripts/ge_rehearsal.py --pg-bin <PostgreSQL 17 bin dir> [--out <summary.json>] [--locale en_US.UTF-8]

Setup goes through the real commands of G-B to the 008 gate. Then:
A. refusals before connecting (no fingerprint, ge-run without --execute-ge, the flag on another phase, a local target
   without the emulator)
B. ge-preflight, which changes nothing; refusals when sign-ups are on, after an extra table, without the 008 evidence,
   and with data that no recorded G-E run wrote
C. ge-run --execute-ge, then independent checks of what it wrote, that no secret reached the output or the evidence,
   and ge-status
D. a second ge-run replaces the first run's synthetic owner; ge-status again; an owner that no G-E run created is never
   replaced

What the emulator cannot show is listed in its own docstring: status codes, Auth, signed URLs and Storage's bucket
limits are modelled; grants, row-level security, policies and functions are the database's own.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import shutil
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "agents" / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import g008_rehearsal as g8
import gc0_rehearsal as g0
import gd_rehearsal as gd
import ge_emulator
import ge_validate as ge
import psycopg
import staging_validate as sv

from internpilot.targets import SUPABASE_CLI

STEPS: list[dict[str, Any]] = []
EVIDENCE: dict[str, Any] = {}


def step(name: str, ok: bool, detail: str = "") -> bool:
    STEPS.append({"step": name, "ok": bool(ok), "detail": detail})
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""), flush=True)
    return bool(ok)


def run_ge(args: list[str], emu: ge_emulator.LocalSupabase | None, files: Path | None) -> tuple[int, str, dict[str, Any] | None]:
    buf = io.StringIO()
    extra = ["--files-dir", str(files)] if files else []
    with contextlib.redirect_stdout(buf):
        rc = ge.main([*args, *extra], api_factory=(lambda _t: emu) if emu else None, sleep=emu.advance if emu else time.sleep)
    out = buf.getvalue()
    ev = None
    if "--evidence-dir" in args:
        phase = args[args.index("--phase") + 1]
        found = sorted(Path(args[args.index("--evidence-dir") + 1]).glob(f"{phase}_*.json"), key=lambda p: p.stat().st_mtime)
        ev = json.loads(found[-1].read_text()) if found else None
    return rc, out, ev


def sql_rows(dsn: str, query: str, params: Any = None) -> list[tuple[Any, ...]]:
    with psycopg.connect(dsn) as c:
        return [tuple(r) for r in c.execute(query, params).fetchall()]


def rehearse(pg_bin: Path, locale: str, out_file: Path | None) -> int:
    if not os.environ.get("INTERNPILOT_SUPABASE_CLI"):
        print("set INTERNPILOT_SUPABASE_CLI to the pinned supabase 2.122.0 binary")
        return 2
    cl, base, pw = g8.cluster(pg_bin, locale)
    evd, hidden, files = base / "evidence", base / "hidden", base / "private_files"
    hidden.mkdir()
    emu: ge_emulator.LocalSupabase | None = None
    try:
        version = g8.server_17(cl)
        if version is None:
            return 2
        EVIDENCE.update(server=version, locale=locale, cli=SUPABASE_CLI)
        print(f"## G-E rehearsal — PostgreSQL {version}, {locale}", flush=True)
        gd.staging_like(cl, sv.measured_2026(), pw)
        url, owner, admin = cl.url(pw), cl.owner(), cl.admin()
        local = ["--local-dsn", url, "--evidence-dir", str(evd)]

        # ---- setup: the commands of G-B to the 008 gate, as on staging ----
        rc, _, ev = g0.run_validator(["--phase", "connect", *local])
        fp = (ev or {}).get("server_fingerprint_sha256") or ""
        g = ["--expect-server-fingerprint", fp]
        done = []
        for phase, flag in (("bootstrap-marker", "--execute-bootstrap"), ("baseline", "--execute-baseline"),
                            ("privileges-009", "--execute-009"), ("migrate-007", "--execute-007"), ("migrate-008", "--execute-008")):
            r, _, e = g0.run_validator(["--phase", phase, *local, *g, flag])
            done.append((phase, r, gd.counts(e)))
        step("setup as on staging: connect, marker, baseline 001-006, 009, 007 and 008, each through its real command",
             rc == 0 and all(r == 0 for _, r, _ in done), "; ".join(f"{p} {r}" for p, r, _ in done))
        emu = ge_emulator.LocalSupabase(f"host={base} port={cl.port} user=authenticator dbname=postgres", admin)
        s_008 = g8.state(owner)

        # ---- A. refusals before connecting ----
        rc, out, _ = run_ge(["--phase", "ge-preflight", *local], emu, files)
        step("ge-preflight without --expect-server-fingerprint is refused before connecting", rc == 2 and "REFUSED" in out)
        rc, out, _ = run_ge(["--phase", "ge-run", *local, *g], emu, files)
        step("ge-run without --execute-ge is refused before connecting; it points to the read-only preflight",
             rc == 2 and "needs --execute-ge" in out and emu.calls == 0)
        rc, out, _ = run_ge(["--phase", "ge-preflight", *local, *g, "--execute-ge"], emu, files)
        step("--execute-ge with another phase is refused", rc == 2 and "does not belong" in out)
        rc, out, _ = run_ge(["--phase", "ge-preflight", *local, *g], None, None)
        step("a local target without the emulator is refused (only the rehearsal runs one)", rc == 2 and "only the rehearsal" in out)

        # ---- B. preflight and its refusals ----
        rc, out, ev = run_ge(["--phase", "ge-preflight", *local, *g], emu, files)
        EVIDENCE["preflight_checks"] = gd.counts(ev)
        EVIDENCE["preflight_results"] = (ev or {}).get("results")
        step("ge-preflight passes on the state 008 left: read-only session, the services answer, nothing changed",
             rc == 0 and (ev or {}).get("failed") == 0 and g8.state(owner) == s_008 and (evd / ge.GE_BEFORE_SNAPSHOT).exists(),
             gd.counts(ev))
        emu.settings["disable_signup"] = False
        rc, out, ev = run_ge(["--phase", "ge-preflight", *local, *g], emu, files)
        emu.settings["disable_signup"] = True
        step("ge-preflight is refused while new sign-ups are on", rc == 1 and any("new sign-ups are off" in n for n in gd.failed(ev)), gd.counts(ev))
        with psycopg.connect(admin, autocommit=True) as su:
            su.execute("create table public.ge_drift (i int)")
        rc, out, ev = run_ge(["--phase", "ge-preflight", *local, *g], emu, files)
        with psycopg.connect(admin, autocommit=True) as su:
            su.execute("drop table public.ge_drift")
        step("ge-preflight after a schema change (one extra table) is refused",
             rc == 1 and any("no schema change since 008" in n for n in gd.failed(ev)), gd.counts(ev)[:120])
        for f in evd.glob("migrate-008_*.json"):
            f.rename(hidden / f.name)
        rc, out, ev = run_ge(["--phase", "ge-preflight", *local, *g], emu, files)
        for f in list(hidden.iterdir()):
            f.rename(evd / f.name)
        step("ge-preflight without the 008 execute evidence is refused",
             rc == 1 and any("008 execute evidence is in the evidence folder" in n for n in gd.failed(ev)), gd.counts(ev)[:120])
        with psycopg.connect(admin, autocommit=True) as su:
            su.execute("insert into auth.users(id, email) values ('99999999-9999-4999-8999-999999999999', 'stray@elsewhere.test')")
        rc, out, ev = run_ge(["--phase", "ge-run", *local, *g, "--execute-ge"], emu, files)
        with psycopg.connect(admin, autocommit=True) as su:
            su.execute("delete from auth.users where id = '99999999-9999-4999-8999-999999999999'")
        step("ge-run is refused when data is present that no recorded G-E run wrote; nothing was written",
             rc == 1 and "REFUSED" in out and not (ev or {}).get("created") and g8.state(owner) == s_008
             and sql_rows(owner, "select count(*) from auth.users") == [(0,)], gd.counts(ev)[:120])

        # ---- C. the write run ----
        rc, out, ev = run_ge(["--phase", "ge-run", *local, *g, "--execute-ge"], emu, files)
        EVIDENCE["run_checks"] = gd.counts(ev)
        EVIDENCE["run_results"] = (ev or {}).get("results")
        EVIDENCE["run_created"] = (ev or {}).get("created")
        created = (ev or {}).get("created") or {}
        step("ge-run --execute-ge: every check passes; the run keeps what it created", rc == 0 and (ev or {}).get("failed") == 0,
             gd.counts(ev))
        a = (created.get("users") or {}).get("A", {}).get("id")
        docs = dict(sql_rows(owner, "select status, count(*) from public.candidate_documents where owner_id = %s group by 1", (a,)))
        step("independently: two users under example.test, A is the app owner, documents uploaded 1 / failed 1 / pending 4",
             sql_rows(owner, "select count(*), count(*) filter (where email like '%%@example.test') from auth.users") == [(2, 2)]
             and sql_rows(owner, "select owner_id::text from public.app_owner") == [(a,)]
             and docs == {"uploaded": 1, "failed": 1, "pending": 4}, json.dumps(docs))
        objects = sorted(sql_rows(owner, "select bucket_id, count(*) from storage.objects group by 1"))
        step("independently: Storage holds the uploaded PDF and the two receipts; the rejected, oversize and wrong-type files are absent",
             objects == [("application-receipts", 2), ("candidate-originals", 1)], str(objects))
        pipe = sql_rows(owner, "select state, count(*) from public.opportunity_pipeline where owner_id = %s group by 1 order by 1", (a,))
        ev_owner = sql_rows(owner, "select count(*) from public.opportunity_events where owner_id = %s and actor = 'owner' "
                                   "and to_state = 'REJECTED_BY_OWNER'", (a,))
        step("independently: 9 replayed opportunities; one owner decision recorded as an owner event; one heartbeat item succeeded",
             sum(n for _, n in pipe) == 9 and ev_owner == [(1,)] and sql_rows(owner, "select status from public.work_items where "
                                                                               "owner_id = %s and kind = 'heartbeat'", (a,)) == [("succeeded",)],
             str(pipe))
        login = Path(str(created.get("login_file") or ""))
        secret_pw = json.loads(login.read_text())["password"] if login.is_file() else None
        ev_texts = "".join(p.read_text() for p in evd.glob("ge-*.json"))
        step("no secret reached the output or the evidence: A's password and every session token appear in neither",
             secret_pw is not None and secret_pw not in out and secret_pw not in ev_texts
             and not any(t in out or t in ev_texts for t in emu.tokens), f"{len(emu.tokens)} tokens checked")
        modes = {p.name: oct(p.stat().st_mode & 0o777) for p in [login, *Path(str(created.get("files_dir"))).iterdir()]} if login.is_file() else {}
        step("the login file and the five synthetic files for the browser part have mode 600",
             len(modes) == 6 and set(modes.values()) == {"0o600"}, str(sorted(modes)))
        rc, out, ev = run_ge(["--phase", "ge-status", *local, *g], emu, files)
        EVIDENCE["status_checks"] = gd.counts(ev)
        EVIDENCE["status_results"] = (ev or {}).get("results")
        EVIDENCE["end_state"] = (ev or {}).get("end_state")
        step("ge-status (read-only) records the end state: only data changed, A is the owner",
             rc == 0 and (ev or {}).get("failed") == 0 and set((ev or {}).get("changes") or {}) == {"auth_users", "storage_objects"},
             json.dumps((ev or {}).get("end_state", {}).get("documents_by_status")))

        # ---- D. a second run, and an owner no G-E run created ----
        rc, out, ev = run_ge(["--phase", "ge-run", *local, *g, "--execute-ge"], emu, files)
        a2 = (((ev or {}).get("created") or {}).get("users") or {}).get("A", {}).get("id")
        step("a second ge-run passes: new users under a new tag, and its A replaces the first run's synthetic owner",
             rc == 0 and (ev or {}).get("failed") == 0 and a2 != a and sql_rows(owner, "select owner_id::text from public.app_owner") == [(a2,)]
             and sql_rows(owner, "select count(*) from auth.users") == [(4,)], gd.counts(ev))
        rc, out, ev = run_ge(["--phase", "ge-status", *local, *g], emu, files)
        step("ge-status after the second run passes", rc == 0 and (ev or {}).get("failed") == 0, gd.counts(ev))
        with psycopg.connect(admin, autocommit=True) as su:
            su.execute("insert into auth.users(id, email) values ('99999999-9999-4999-8999-999999999999', 'stray@elsewhere.test')")
            su.execute("delete from public.app_owner")
            su.execute("insert into public.app_owner(owner_id) values ('99999999-9999-4999-8999-999999999999')")
        rc, out, ev = run_ge(["--phase", "ge-run", *local, *g, "--execute-ge"], emu, files)
        step("an app owner that no recorded G-E run created is never replaced: the run stops at that check",
             rc == 1 and any(n == "user A is the app owner" for n in gd.failed(ev))
             and sql_rows(owner, "select owner_id::text from public.app_owner") == [("99999999-9999-4999-8999-999999999999",)],
             gd.counts(ev)[:120])
        EVIDENCE["emulated_calls"] = emu.calls
    finally:
        if emu is not None:
            emu.close()
        cl.stop()
        shutil.rmtree(base, ignore_errors=True)
    failed = [s for s in STEPS if not s["ok"]]
    print(f"## G-E rehearsal: {len(STEPS) - len(failed)} passed, {len(failed)} failed", flush=True)
    if out_file:
        out_file.write_text(json.dumps({"steps": STEPS, **EVIDENCE}, indent=1) + "\n", encoding="utf-8")
    return 0 if not failed else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--pg-bin", required=True, help="PostgreSQL 17 bin directory (initdb, pg_ctl)")
    ap.add_argument("--locale", default="en_US.UTF-8")
    ap.add_argument("--out", help="write the summary as JSON")
    a = ap.parse_args(argv)
    return rehearse(Path(a.pg_bin), a.locale, Path(a.out) if a.out else None)


if __name__ == "__main__":
    sys.exit(main())
