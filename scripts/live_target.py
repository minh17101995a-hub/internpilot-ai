#!/usr/bin/env python3
"""Owner commands for the P4.5 live target (docs/v2/31, section 6). Nothing here connects to a database or to any
service: every command is local.

Every command asks for a terminal: started from a pipe or a script that sets up none, it refuses before it reads a
file. `approve`, `bind-fingerprint` and `retire --execute-retire` also ask for the project's ref at this tool's own
prompt, so that the owner types it, not an argument of some other process. This guards against mistakes; it is not a
barrier, since any process can open a pseudo-terminal and answer a prompt. That these commands are the owner's own
remains a rule for whoever runs the tools.

    python3 scripts/live_target.py init --repo-root <checkout> --confirm-ref <live ref> --ca <downloaded certificate>
        OWNER ONLY, in a terminal. Writes private/internpilot2/live/live.env (mode 600) with LIVE_* names only. Host,
        port, user and database are taken from the production connection of agents/.env as identifiers; the database
        password is NOT taken from there: it is typed at a hidden prompt, never shown, never an argument.
    python3 scripts/live_target.py set-key --repo-root <checkout> --confirm-ref <live ref>
        Optional. Adds the project's publishable key at a hidden prompt, for one read of Auth's public settings
        (new sign-ups on or off). A secret key or a legacy key is refused. No secret key is used anywhere.
    python3 scripts/live_target.py check --repo-root <checkout>
        Offline check of the live configuration, its approval and whether the server fingerprint is bound yet.
    python3 scripts/live_target.py approve --repo-root <checkout> --confirm-ref <live ref> [--replace]
        OWNER ONLY: approve exactly this project and endpoint as the live target.
    python3 scripts/live_target.py bind-fingerprint --repo-root <checkout> --confirm-ref <live ref> [--replace]
        After a passing read-only `live_rollout.py --phase connect`: record in the approval the server fingerprint that
        the database itself reported. Every later command must then reach that same database cluster.
    python3 scripts/live_target.py retire --repo-root <checkout> --confirm-ref <live ref> [--execute-retire]
        When the rollout is closed: remove live.env (the extra copy of the database password). The approval record, the
        CA certificate and all evidence stay. Without the flag it only lists what would be removed.

The live target is the inverse of a staging target: it is accepted only if its ref and its connection are on the
production denylist. The staging tools keep refusing it; no flag here or there changes that.
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import re
import secrets
import stat
import sys
import urllib.parse
import warnings
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "agents" / "src"))

from internpilot import api_keys
from internpilot import live_target as lt
from internpilot.targets import (
    PASSWORD_PLACEHOLDERS,
    STAGING_PORT,
    TargetRefused,
    ca_file_state,
    checked_repo_root,
    password_state,
    production_denylist,
    read_env_file,
)

UTC = timezone.utc  # noqa: UP017 - owner tools also run on Python 3.10
CONNECT_PHASE = "live-connect"


class Refused(Exception):
    """Nothing was written."""


def short(ref: str) -> str:
    return ref[:4] + "…"


def _mode(path: Path) -> str:
    return oct(stat.S_IMODE(path.stat().st_mode))


def _write_private(path: Path, text: str) -> None:
    """Create or replace `path` atomically with mode 600; the folder is created with mode 700."""
    path.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(path.parent, 0o700)
    tmp = path.with_name(f".{path.name}.{secrets.token_hex(4)}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()
    os.chmod(path, 0o600)


def _name(line: str) -> str | None:
    s = line.strip()
    return s.split("=", 1)[0].strip() if s and not s.startswith("#") and "=" in s else None


def updated_text(text: str, values: dict[str, str]) -> str:
    """The file with exactly the lines of `values` set (replaced in place, or appended); every other line unchanged."""
    seen = dict.fromkeys(values, 0)
    out = []
    for line in text.splitlines(keepends=True):
        name = _name(line)
        if name in values:
            seen[name] += 1
            out.append(f"{name}={values[name]}\n")
        else:
            out.append(line)
    twice = [k for k, n in seen.items() if n > 1]
    if twice:
        raise Refused("the live env file has more than one line for " + ", ".join(twice) + "; fix it by hand first")
    if out and not out[-1].endswith("\n"):
        out[-1] += "\n"
    out += [f"{k}={values[k]}\n" for k, n in seen.items() if n == 0]
    return "".join(out)


def summary(target: lt.LiveTarget, root: Path) -> list[str]:
    """Redacted description of the live configuration: no password, no key, the project ref shortened."""
    ident = target.identity
    api_host = (urllib.parse.urlsplit(target.api_url).hostname or "") if target.api_url else ""
    ca = target.ca_file
    ca_rel = (ca.relative_to(root) if ca and ca.is_relative_to(root) else ca) or "(not set)"
    key = target.publishable_key
    return [
        f"  live env file:      {target.env_file.relative_to(root)} (mode {_mode(target.env_file)})",
        f"  project ref:        {short(target.project_ref)}",
        f"  database endpoint:  {ident.label()}",
        f"  connection type:    {'Supabase session pooler' if ident.pooler else 'direct connection'}, sslmode={target.sslmode}",
        f"  CA certificate:     {ca_rel} ({target.ca_state}"
        + (f", sha256 {target.ca_sha256[:16]}…, {target.ca_certs} certificate(s)" if target.ca_sha256 else "") + ")",
        f"  database password:  {password_state(target.dsn)} (never shown)",
        f"  API host:           {api_host.replace(target.project_ref, short(target.project_ref)) if api_host else '(not set)'}",
        "  publishable key:    " + (f"present ({api_keys.key_kind(key)}, {len(key)} characters)" if key else "not set"),
        "  secret key:         none; this tool has no setting for one",
        "  on the production denylist by ref and by connection: yes (checked; the staging tools refuse this project)",
    ]


def typed_ref(ref: str, what: str, confirm: Callable[[str], str] | None) -> None:
    """The owner types the project's ref at this tool's own prompt, in a terminal. Anything else stops the command."""
    given = (confirm or input)(f"Type the ref of the live project {short(ref)} to {what}: ")
    if given.strip().lower() != ref:
        raise Refused("the ref typed at the prompt is not this project's")


def passing_connect_evidence(ev_dir: Path, target: lt.LiveTarget) -> tuple[dict[str, Any] | None, str]:
    """The newest passing read-only connect check for exactly this target: every check passed, one READ ONLY
    transaction, no transaction id, over TLS, for the approved identity. Its fingerprint was read from the database."""
    found: tuple[dict[str, Any] | None, str] = (None, "no passing read-only live connect check in the evidence folder")
    for f in sorted(ev_dir.glob(f"{CONNECT_PHASE}_*.json")):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        good = (isinstance(d, dict) and d.get("phase") == CONNECT_PHASE and d.get("failed") == 0 and bool(d.get("passed"))
                and not d.get("refused") and d.get("read_only") is True and d.get("txid_assigned") is None
                and d.get("tls") is True and d.get("approved_identity") == target.identity.fingerprint()
                and re.fullmatch(r"[0-9a-f]{64}", str(d.get("server_fingerprint_sha256") or "")) is not None)
        if good:
            found = (d, f.name)
    return found


# ---- commands ------------------------------------------------------------------------------------------------------
def cmd_init(root: Path, a: argparse.Namespace, ask: Callable[[str], str]) -> list[str]:
    ident = lt.production_identity(root)
    ref = a.confirm_ref.strip().lower()
    if ref != ident.project_ref or ref not in lt.explicit_production_refs(root):
        raise Refused("--confirm-ref is not the production project of agents/.env and of the owner's denylist")
    if not ident.pooler or ident.port != STAGING_PORT or not ident.user or not ident.dbname or not ident.host:
        raise Refused("the production connection in agents/.env is not a Session pooler connection on port 5432 with an "
                      "explicit user and database; the live tool keeps that rule")
    env_path = root / lt.LIVE_ENV_FILE
    if env_path.exists() and not a.replace:
        raise Refused(f"{lt.LIVE_ENV_FILE} already exists; pass --replace to write it again")
    given = Path(a.ca).expanduser()
    if given.is_symlink() or not given.is_file():           # asked before resolving: afterwards a link is never seen
        raise Refused("--ca must name the downloaded certificate file itself: a regular file, not a link")
    src = given.resolve()
    state, sha, _ = ca_file_state(src)
    if state != "ok":
        raise Refused(f"the certificate file is {state}: it must hold PEM certificates only")
    dest = src if src.parent == (root / lt.LIVE_DIR).resolve() else (root / lt.LIVE_DIR / src.name).resolve()
    if dest != src:
        if dest.exists() and ca_file_state(dest)[1] != sha:
            raise Refused(f"another certificate is already at {dest.relative_to(root)}; remove or rename it first")
        _write_private(dest, src.read_text(encoding="utf-8"))
    password = ask(f"Database password of the live project {short(ref)} (hidden, never shown): ").strip("\r\n")
    if not password or any(p in password.lower() for p in PASSWORD_PLACEHOLDERS):
        raise Refused("no password was typed")
    url = (f"postgresql://{urllib.parse.quote(ident.user, safe='')}:{urllib.parse.quote(password, safe='')}"
           f"@{ident.host}:{ident.port}/{urllib.parse.quote(ident.dbname, safe='')}?sslmode=verify-full")
    text = (f"LIVE_PROJECT_REF={ref}\nLIVE_DATABASE_URL={url}\nLIVE_SSLROOTCERT={dest.relative_to(root)}\n"
            f"LIVE_SUPABASE_URL=https://{ref}.supabase.co\n")
    tmp = env_path.with_name(f".{env_path.name}.{secrets.token_hex(4)}.check")
    _write_private(tmp, text)
    try:
        lt.load_live(tmp, root)                           # the inverse proof and every format rule, before the real file
    finally:
        tmp.unlink()
    _write_private(env_path, text)
    target = lt.load_live(env_path, root)
    return [f"written: {lt.LIVE_ENV_FILE} (mode {_mode(env_path)}); nothing was contacted", *summary(target, root),
            "next: scripts/live_target.py approve --confirm-ref <ref>"]


def cmd_set_key(root: Path, a: argparse.Namespace, ask: Callable[[str], str]) -> list[str]:
    env_path = root / lt.LIVE_ENV_FILE
    target = lt.load_live(env_path, root)
    if a.confirm_ref.strip().lower() != target.project_ref:
        raise Refused("--confirm-ref does not match the live env file")
    if target.publishable_key and not a.replace:
        raise Refused("a publishable key is already set; pass --replace to write it again")
    key = ask(f"Publishable key of the live project {short(target.project_ref)} (sb_publishable_..., hidden): ").strip()
    kind = api_keys.key_kind(key)
    if kind != "publishable":
        raise Refused("that value is " + api_keys.DESCRIBE[kind] + "; only a publishable key is accepted")
    old_text = env_path.read_text(encoding="utf-8")
    old_env = read_env_file(env_path)
    new_text = updated_text(old_text, {"LIVE_PUBLISHABLE_KEY": key})
    _write_private(env_path, new_text)
    new_env = read_env_file(env_path)
    same = {k: v for k, v in new_env.items() if k != "LIVE_PUBLISHABLE_KEY"} == \
        {k: v for k, v in old_env.items() if k != "LIVE_PUBLISHABLE_KEY"}
    if not same or new_env.get("LIVE_PUBLISHABLE_KEY") != key:
        _write_private(env_path, old_text)
        raise Refused("the rewritten file did not read back as intended; the old file was restored")
    lt.load_live(env_path, root, need_api=True)
    return [(f"LIVE_PUBLISHABLE_KEY written: {kind} key, {len(key)} characters; every other setting is unchanged; "
             f"file mode {_mode(env_path)}; nothing was contacted")]


def cmd_check(root: Path, a: argparse.Namespace) -> tuple[int, list[str]]:
    dl = production_denylist(root)
    lines = [(f"production denylist: {len(dl.refs)} ref(s), {len(dl.hosts)} host(s), "
              f"{len(dl.identities)} production connection identit{'y' if len(dl.identities) == 1 else 'ies'}")]
    target = lt.load_live(root / lt.LIVE_ENV_FILE, root, need_api=a.need_api)
    lines += [f"live configuration OK: {target.label()}", *summary(target, root)]
    ready = True
    try:
        approved = lt.check_live_approval(target, root)
        lines.append(f"approved: yes ({lt.LIVE_APPROVAL_FILE})")
        fp = approved.get("server_fingerprint")
        lines.append("server fingerprint bound: " + (f"yes, {str(fp)[:16]}… (from {approved.get('fingerprint_source')})" if fp
                                                     else "no (after the first read-only connect: bind-fingerprint)"))
    except TargetRefused as e:
        lines.append(f"approved: NO: {e}")
        ready = False
    if target.ca_state != "ok":
        lines.append("ready to connect: NO (the CA certificate is missing or invalid)")
        ready = False
    if password_state(target.dsn) != "set":
        lines.append("ready to connect: NO (the database password is not filled in)")
        ready = False
    if _mode(target.env_file) != "0o600":
        lines.append(f"ready to connect: NO (the live env file has mode {_mode(target.env_file)}, not 600)")
        ready = False
    if ready:
        lines.append("ready to connect: yes (every hosted step still needs the owner's go-ahead)")
    return (0 if ready else 3), lines


def cmd_bind(root: Path, a: argparse.Namespace, confirm: Callable[[str], str] | None) -> list[str]:
    target = lt.load_live(root / lt.LIVE_ENV_FILE, root)
    if a.confirm_ref.strip().lower() != target.project_ref:
        raise Refused("--confirm-ref does not match the live env file")
    rec, source = passing_connect_evidence(root / lt.LIVE_EVIDENCE_DIR, target)     # the live evidence folder, no other
    if rec is None:
        raise Refused(source)
    typed_ref(target.project_ref, "bind the server fingerprint its own connect check reported", confirm)
    lt.bind_fingerprint(target, root, fingerprint=str(rec["server_fingerprint_sha256"]), source=source, replace=a.replace)
    return [(f"bound: server fingerprint {str(rec['server_fingerprint_sha256'])[:16]}… from {source} is now part of "
             f"{lt.LIVE_APPROVAL_FILE}; nothing was contacted")]


def cmd_retire(root: Path, a: argparse.Namespace, confirm: Callable[[str], str] | None) -> list[str]:
    env_path = root / lt.LIVE_ENV_FILE
    approved = lt.read_live_approval(root) or {}
    ref = str(approved.get("project_ref") or "")
    if not ref and env_path.is_file() and not env_path.is_symlink():     # made by init, never approved: still retirable
        ref = str(read_env_file(env_path).get("LIVE_PROJECT_REF") or "").strip().lower()
    if not ref or a.confirm_ref.strip().lower() != ref:
        raise Refused("--confirm-ref does not match the live target (its approval, or the live env file where there is none)")
    live_dir = root / lt.LIVE_DIR
    kept = sorted(p.name for p in live_dir.iterdir() if p.is_file() and p != env_path) if live_dir.is_dir() else []
    if not env_path.exists():
        return ["nothing to remove: the live env file does not exist", f"kept: {', '.join(kept) or 'nothing'}"]
    if env_path.is_symlink() or not env_path.is_file():
        raise Refused("the live env file is not a regular file; nothing was removed")
    if not a.execute_retire:
        return [f"would remove: {lt.LIVE_ENV_FILE} (the extra copy of the live database password)",
                f"would keep: {', '.join(kept) or 'nothing'}; all of {lt.LIVE_EVIDENCE_DIR}",
                "(dry run; pass --execute-retire when the rollout is closed)"]
    typed_ref(ref, "remove its password file", confirm)
    ev_dir = root / lt.LIVE_EVIDENCE_DIR
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    final = ev_dir / f"live-retired_{stamp}.json"
    pending = final.with_name(f".{final.name}.pending")
    record = {"phase": "live-retire", "at": datetime.now(UTC).isoformat(timespec="seconds"),
              "removed": [str(lt.LIVE_ENV_FILE)], "kept": kept, "note": "names only; no value was read or recorded"}
    try:                                                   # the record first: a removal is never left without one
        ev_dir.mkdir(parents=True, exist_ok=True)
        pending.write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    except OSError:
        raise Refused("the record of the retirement could not be written, so the live env file was not removed") from None
    try:
        env_path.unlink()
    except OSError:
        pending.unlink(missing_ok=True)
        raise Refused("the live env file could not be removed") from None
    os.replace(pending, final)
    return [f"removed: {lt.LIVE_ENV_FILE}", f"kept: {', '.join(kept) or 'nothing'}",
            f"recorded: live-retired_{stamp}.json; every live command now refuses (the live env file does not exist)"]


def main(argv: list[str] | None = None, *, ask: Callable[[str], str] | None = None, interactive: bool | None = None,
         confirm: Callable[[str], str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--repo-root", required=True, help="the InternPilot checkout whose private/ folder holds the live files")
    sub = ap.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("init", parents=[common])
    i.add_argument("--confirm-ref", required=True, help="type the live project ref; it must be the production project")
    i.add_argument("--ca", required=True, help="the live project's CA certificate, as downloaded from its Database Settings")
    i.add_argument("--replace", action="store_true", help="write live.env again")
    k = sub.add_parser("set-key", parents=[common])
    k.add_argument("--confirm-ref", required=True)
    k.add_argument("--replace", action="store_true")
    c = sub.add_parser("check", parents=[common])
    c.add_argument("--need-api", action="store_true", help="also require the API URL and the publishable key")
    p = sub.add_parser("approve", parents=[common])
    p.add_argument("--confirm-ref", required=True, help="type the live project ref again; it must match the file")
    p.add_argument("--replace", action="store_true", help="replace an approval of a different configuration")
    b = sub.add_parser("bind-fingerprint", parents=[common])
    b.add_argument("--confirm-ref", required=True)
    b.add_argument("--replace", action="store_true", help="replace a bound fingerprint (a different database cluster)")
    r = sub.add_parser("retire", parents=[common])
    r.add_argument("--confirm-ref", required=True)
    r.add_argument("--execute-retire", action="store_true", help="remove live.env (otherwise a dry run)")
    a = ap.parse_args(argv)
    if not (sys.stdin.isatty() if interactive is None else interactive):
        print("REFUSED: run this in a terminal: the commands of the live target are the owner's own, and a password, a key "
              "or an approval is not read from a pipe or a file; nothing was read or written")
        return 2
    try:
        root = checked_repo_root(a.repo_root)
        if a.cmd in ("init", "set-key"):
            if ask is None:
                warnings.simplefilter("error", getpass.GetPassWarning)       # never fall back to echoed input

                def ask(prompt: str) -> str:
                    return getpass.getpass(prompt)
            lines = cmd_init(root, a, ask) if a.cmd == "init" else cmd_set_key(root, a, ask)
        elif a.cmd == "check":
            code, lines = cmd_check(root, a)
            print("\n".join(lines))
            return code
        elif a.cmd == "approve":
            target = lt.load_live(root / lt.LIVE_ENV_FILE, root)
            if a.confirm_ref.strip().lower() != target.project_ref:
                raise Refused("--confirm-ref does not match the live env file")
            typed_ref(target.project_ref, "approve it as the live target", confirm)
            path = lt.write_live_approval(target, root, confirm_ref=a.confirm_ref, replace=a.replace)
            lines = [f"approved {target.label()}; recorded in {path.relative_to(root)}; nothing was contacted"]
        elif a.cmd == "bind-fingerprint":
            lines = cmd_bind(root, a, confirm)
        else:
            lines = cmd_retire(root, a, confirm)
    except (Refused, TargetRefused, getpass.GetPassWarning, EOFError, KeyboardInterrupt) as e:
        tail = {"check": "", "init": "; the live env file was not written",
                "set-key": "; the live env file was not changed"}.get(a.cmd, "; nothing was written")
        print(f"REFUSED: {e or type(e).__name__}{tail}")
        return 2
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
