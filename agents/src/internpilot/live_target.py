"""The live target (P4.5, docs/v2/31 section 6): a separate, owner-approved path to the ONE project every staging tool
refuses. Nothing here relaxes ``internpilot.targets``: that module is imported, never changed, and its refusal of
production identifiers stays exactly as it is.

The rule is the inverse of the staging rule. A staging target is accepted only when it is NOT on the production
denylist. A live target is accepted only when it IS:

* its project ref is in the owner's explicit denylist file (``private/internpilot2/targets/production_targets.json``);
* its connection identity (host, port, user, database, ref) is the production connection of ``agents/.env``. That file
  is read for identifiers only, as every staging command already reads it for the denylist; no credential is taken
  from it.

Nothing can therefore be accepted by both families of tools. The live configuration lives in its own file with
``LIVE_*`` names only (``private/internpilot2/live/live.env``), has its own approval record
(``APPROVED_LIVE_TARGET.json``, which also binds the server fingerprint after the first read-only connect) and keeps
the staging connection discipline: explicit host, port 5432, user and database, ``sslmode=verify-full`` against the
project's CA certificate bound by its SHA-256, and a check on the open connection that libpq used exactly that
endpoint over TLS.

A ``LiveTarget`` is deliberately NOT a ``targets.WriteTarget``: the replay, the hosted check, the G-E tool, the history
import and the hosted-mode tests cannot be handed one. The database must also prove what it is, differently from
staging: no ``internpilot_env`` schema (the staging marker means "disposable"), exactly one ``app_owner`` row, and
the server fingerprint the owner's approval binds.

Messages never contain passwords, keys or full connection strings.
"""

from __future__ import annotations

import json
import urllib.parse
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from psycopg.conninfo import conninfo_to_dict

from internpilot import api_keys
from internpilot.targets import (
    DENYLIST_FILE,
    DSN_TLS_KEYS_REFUSED,
    POOLER_HOST_PARTS,
    PRODUCTION_ENV_FILES,
    REF_RE,
    STAGING_PORT,
    STAGING_SSLMODES,
    DbIdentity,
    TargetRefused,
    ca_file_state,
    dsn_secrets,
    encode_db_url,
    identify,
    password_state,
    production_denylist,
    project_ref_of_url,
    read_env_file,
    server_fingerprint,
    with_tls,
)

UTC = timezone.utc  # noqa: UP017 - the owner runs these tools with whatever Python is at hand (3.10 to 3.14)
LIVE_DIR = Path("private/internpilot2/live")
LIVE_ENV_FILE = LIVE_DIR / "live.env"
LIVE_APPROVAL_FILE = LIVE_DIR / "APPROVED_LIVE_TARGET.json"
LIVE_EVIDENCE_DIR = Path("private/internpilot2/live_evidence")
LIVE_DB_KEYS = ("LIVE_PROJECT_REF", "LIVE_DATABASE_URL", "LIVE_SSLROOTCERT")
LIVE_API_KEYS = ("LIVE_SUPABASE_URL", "LIVE_PUBLISHABLE_KEY")
LIVE_KEYS = frozenset(LIVE_DB_KEYS + LIVE_API_KEYS)
MARKER_SCHEMA = "internpilot_env"          # the staging marker's schema: a live database never carries it
APPROVAL_FIELDS = ("project_ref", "db_identity", "db_host", "db_port", "db_user", "db_name", "sslmode", "ca_sha256")
# The owner's exact instruction for each write (docs/v2/31, sections 7 and 8). The tool asks for it at its own prompt.
INSTRUCTIONS = {"009": "EXECUTE 009 ON LIVE", "007": "EXECUTE 007 ON LIVE", "008": "EXECUTE 008 ON LIVE"}
REVERT_INSTRUCTIONS = {k: f"EXECUTE REVERT {k} ON LIVE" for k in INSTRUCTIONS}

Check = tuple[str, bool, str]


@dataclass(frozen=True)
class LiveTarget:
    project_ref: str
    identity: DbIdentity
    dsn: str = field(repr=False)
    env_file: Path
    api_url: str | None = None
    publishable_key: str | None = field(default=None, repr=False)
    ca_file: Path | None = None
    ca_state: str = "missing"
    ca_sha256: str | None = None
    ca_certs: int = 0
    sslmode: str | None = None

    def label(self) -> str:
        return f"LIVE {self.identity.label()}"

    def secrets(self) -> list[str]:
        out = dsn_secrets(self.dsn)
        if self.publishable_key:
            out.append(self.publishable_key)
        return out

    def approval_record(self) -> dict[str, Any]:
        api_host = (urllib.parse.urlsplit(self.api_url).hostname or "") if self.api_url else ""
        return {"project_ref": self.project_ref, "db_identity": self.identity.fingerprint(),
                "db_host": self.identity.host, "db_port": self.identity.port, "db_user": self.identity.user,
                "db_name": self.identity.dbname, "api_host": api_host, "sslmode": self.sslmode,
                "ca_sha256": self.ca_sha256}


def _inside(path: Path, parent: Path) -> bool:
    try:
        path.relative_to(parent)
        return True
    except ValueError:
        return False


# ---- what "production" is: read from the owner's denylist and from the production env files (identifiers only) -------
def explicit_production_refs(root: Path) -> set[str]:
    """The project refs the owner listed in the denylist file itself (not those derived from the env files)."""
    try:
        data = json.loads((root / DENYLIST_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return set()
    return {str(r).strip().lower() for r in data.get("project_refs", []) if str(r).strip()}


def production_identity(root: Path) -> DbIdentity:
    """The connection the worker uses, as an identity: host, port, user, database and project ref of
    SUPABASE_DATABASE_URL in the production env files. The password is parsed and dropped; it never leaves here."""
    found: list[DbIdentity] = []
    for rel in PRODUCTION_ENV_FILES:
        p = root / rel
        if not p.exists():
            continue
        value = read_env_file(p).get("SUPABASE_DATABASE_URL")
        if not value:
            continue
        try:
            ident = identify(encode_db_url(value))
        except TargetRefused:
            continue
        if ident.kind == "supabase":
            found.append(ident)
    if not found:
        raise TargetRefused("the production connection is not known: no SUPABASE_DATABASE_URL that names a Supabase "
                            "project was found in agents/.env (only its identifiers are read)")
    if len({i.fingerprint() for i in found}) > 1:
        raise TargetRefused("the production env files name different database connections; the live target would be "
                            "ambiguous")
    return found[0]


# ---- configuration -------------------------------------------------------------------------------------------------
def load_live(env_file: Path | str | None, root: Path, *, need_api: bool = False) -> LiveTarget:
    """Read and check the live configuration (no approval check, no connection)."""
    if env_file is None or str(env_file).strip() == "":
        raise TargetRefused("no live env file was given (--live-env)")
    path = Path(env_file).expanduser().resolve()
    root = root.resolve()
    if not path.is_file():
        raise TargetRefused("the live env file does not exist")
    if any(path == (root / rel).resolve() for rel in PRODUCTION_ENV_FILES):
        raise TargetRefused("a production env file cannot be the live configuration: this tool never takes "
                            "credentials from it")
    if not _inside(path, root / "private"):
        raise TargetRefused("keep the live env file under the repository's git-ignored private/ folder")
    env = read_env_file(path)
    staging = sorted(k for k in env if k.startswith("STAGING_"))
    if staging:
        raise TargetRefused("the live env file contains staging setting names (" + ", ".join(staging)
                            + "); a staging file is never a live configuration")
    other = sorted(k for k in env if k not in LIVE_KEYS)
    if other:
        raise TargetRefused("the live env file may hold LIVE_* settings only; found " + ", ".join(other))
    need = list(LIVE_DB_KEYS) + (list(LIVE_API_KEYS) if need_api else [])
    missing = [k for k in need if not env.get(k)]
    if missing:
        raise TargetRefused("missing in the live env file: " + ", ".join(missing))
    ref = env["LIVE_PROJECT_REF"].strip().lower()
    if not REF_RE.match(ref):
        raise TargetRefused("LIVE_PROJECT_REF is not a Supabase project ref (20 lowercase letters/digits)")
    dsn = encode_db_url(env["LIVE_DATABASE_URL"].strip())
    ident = identify(dsn)
    if ident.kind != "supabase":
        raise TargetRefused(f"the live database must be a Supabase project, not {ident.kind} ({ident.label()})")
    if ident.project_ref != ref:
        raise TargetRefused("LIVE_DATABASE_URL names a different project than LIVE_PROJECT_REF")
    api_url = env.get("LIVE_SUPABASE_URL")
    if api_url:
        parts = urllib.parse.urlsplit(api_url)
        # the whole authority must be the host: no user, no password, no port; and no path, query or fragment
        if not (parts.scheme == "https" and parts.netloc == f"{ref}.supabase.co" and parts.path in ("", "/")
                and not parts.query and not parts.fragment and project_ref_of_url(api_url) == ref):
            raise TargetRefused("LIVE_SUPABASE_URL must be https://<this project>.supabase.co and nothing else")
    # The inverse proof: only the project the staging tools refuse.
    deny = production_denylist(root)                   # refuses when the owner's denylist file is missing or empty
    if ref not in explicit_production_refs(root) or deny.denies(ident) is None:
        raise TargetRefused("refusing the live target: its project is not on the production denylist. This tool "
                            "accepts only the project that every staging tool refuses")
    prod = production_identity(root)
    if ident.fingerprint() != prod.fingerprint():
        differs = [name for name, mine, theirs in (("host", ident.host, prod.host), ("port", ident.port, prod.port),
                                                   ("user", ident.user, prod.user), ("database", ident.dbname, prod.dbname))
                   if mine != theirs]
        raise TargetRefused("refusing the live target: its connection is not the production connection named in "
                            "agents/.env. It differs in: " + (", ".join(differs) or "the kind of connection")
                            + " (the values are never shown)")
    parts_dsn = {k: ("" if v is None else str(v)) for k, v in conninfo_to_dict(dsn).items()}
    implicit = [k for k in ("port", "user", "dbname") if not parts_dsn.get(k)]
    if implicit:
        raise TargetRefused("LIVE_DATABASE_URL must name " + ", ".join(implicit) + " explicitly (no libpq defaults)")
    if parts_dsn["port"] != STAGING_PORT:
        raise TargetRefused("LIVE_DATABASE_URL must use port 5432 (Session pooler or direct connection); the "
                            "transaction pooler on 6543 is refused")
    if parts_dsn.get("sslmode") not in STAGING_SSLMODES:
        raise TargetRefused("LIVE_DATABASE_URL must end with ?sslmode=verify-full (certificate and host name verified "
                            "against LIVE_SSLROOTCERT); require, verify-ca and weaker modes are refused")
    tls_overrides = sorted(k for k in parts_dsn if k in DSN_TLS_KEYS_REFUSED)
    if tls_overrides:
        raise TargetRefused("LIVE_DATABASE_URL may not set " + ", ".join(tls_overrides)
                            + "; TLS settings come only from LIVE_SSLROOTCERT")
    ca = Path(env["LIVE_SSLROOTCERT"]).expanduser()
    ca = (ca if ca.is_absolute() else root / ca).resolve()
    if not _inside(ca, root / "private"):
        raise TargetRefused("keep the CA certificate (LIVE_SSLROOTCERT) under the repository's private/ folder")
    ca_state, ca_sha, ca_n = ca_file_state(ca)
    key = env.get("LIVE_PUBLISHABLE_KEY")
    if key and api_keys.key_kind(key) != "publishable":
        raise TargetRefused("LIVE_PUBLISHABLE_KEY is " + api_keys.DESCRIBE[api_keys.key_kind(key)]
                            + "; only a publishable key is ever accepted here, and no secret key at all")
    return LiveTarget(ref, ident, with_tls(dsn, ca), path, api_url, key, ca, ca_state, ca_sha, ca_n, parts_dsn["sslmode"])


# ---- the owner's approval ------------------------------------------------------------------------------------------
def read_live_approval(root: Path) -> dict[str, Any] | None:
    f = root / LIVE_APPROVAL_FILE
    if not f.exists():
        return None
    try:
        data = json.loads(f.read_text(encoding="utf-8"))
    except ValueError as e:
        raise TargetRefused(f"{LIVE_APPROVAL_FILE} is not valid JSON") from e
    if not isinstance(data, dict):
        raise TargetRefused(f"{LIVE_APPROVAL_FILE} is not an approval record")
    return data


def check_live_approval(target: LiveTarget, root: Path) -> dict[str, Any]:
    approved = read_live_approval(root)
    if approved is None:
        raise TargetRefused(f"the live target is not approved: no {LIVE_APPROVAL_FILE} (the owner runs: "
                            "scripts/live_target.py approve --confirm-ref <ref>)")
    now = target.approval_record()
    changed = [k for k in APPROVAL_FIELDS if approved.get(k) != now.get(k)]
    if now.get("api_host") and approved.get("api_host") != now.get("api_host"):
        changed.append("api_host")
    if changed:
        raise TargetRefused("the live target changed since the owner approved it (" + ", ".join(changed)
                            + "); re-approve it explicitly or restore the approved configuration")
    return approved


def approved_fingerprint(root: Path) -> str | None:
    """The server fingerprint the owner bound into the approval after the first read-only connect, or None."""
    approved = read_live_approval(root)
    value = (approved or {}).get("server_fingerprint")
    return str(value) if value else None


def resolve_live(env_file: Path | str | None, root: Path, *, expect_ref: str | None, need_api: bool = False) -> LiveTarget:
    """For every command that connects: the project is named twice (the env file and --expect-ref), both agree with
    the owner's approval, the CA certificate is the approved one, and the password has been filled in by the owner."""
    target = load_live(env_file, root, need_api=need_api)
    if not expect_ref or not expect_ref.strip():
        raise TargetRefused("name the live project explicitly: --expect-ref <project ref>")
    if expect_ref.strip().lower() != target.project_ref:
        raise TargetRefused("--expect-ref names a different project than the live env file; nothing was done")
    if target.ca_state != "ok":
        raise TargetRefused(f"the CA certificate named by LIVE_SSLROOTCERT is {target.ca_state}; download it from the "
                            "live project's Database Settings (SSL Configuration) into private/")
    check_live_approval(target, root)
    state = password_state(target.dsn)
    if state != "set":
        raise TargetRefused(f"the live database password is {state} in the live env file; the owner fills it in "
                            "there through the hidden prompt of scripts/live_target.py, never in chat")
    return target


def write_live_approval(target: LiveTarget, root: Path, *, confirm_ref: str, replace: bool = False) -> Path:
    if confirm_ref.strip().lower() != target.project_ref:
        raise TargetRefused("--confirm-ref does not match LIVE_PROJECT_REF; nothing was approved")
    if target.ca_state != "ok" or not target.ca_sha256:
        raise TargetRefused(f"the CA certificate is {target.ca_state}; the approval binds it, so add it first")
    old = read_live_approval(root)
    now = target.approval_record()
    if old is not None and not replace and any(old.get(k) != now.get(k) for k in APPROVAL_FIELDS):
        raise TargetRefused("a different live configuration is already approved; pass --replace to approve this one "
                            "instead (the bound server fingerprint is then dropped)")
    f = root / LIVE_APPROVAL_FILE
    rec = now | {"approved_at": datetime.now(UTC).isoformat(timespec="seconds"),
                 "approved_via": "scripts/live_target.py approve"}
    unchanged = old is not None and all(old.get(k) == now.get(k) for k in APPROVAL_FIELDS)
    if unchanged and old is not None and old.get("server_fingerprint"):      # same target: the binding stays
        rec |= {k: old[k] for k in ("server_fingerprint", "fingerprint_source", "fingerprint_bound_at") if k in old}
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(rec, indent=1) + "\n", encoding="utf-8")
    return f


def bind_fingerprint(target: LiveTarget, root: Path, *, fingerprint: str, source: str, replace: bool = False) -> Path:
    """Record in the approval the server fingerprint the database itself reported in a passing read-only connect."""
    approved = check_live_approval(target, root)
    fp = fingerprint.strip().lower()
    if len(fp) != 64 or any(c not in "0123456789abcdef" for c in fp):
        raise TargetRefused("the server fingerprint is not a SHA-256 value")
    old = approved.get("server_fingerprint")
    if old and old != fp and not replace:
        raise TargetRefused("the approval already binds another server fingerprint; that is a different database "
                            "cluster. Pass --replace only after the owner has checked why")
    approved |= {"server_fingerprint": fp, "fingerprint_source": source,
                 "fingerprint_bound_at": datetime.now(UTC).isoformat(timespec="seconds")}
    f = root / LIVE_APPROVAL_FILE
    f.write_text(json.dumps(approved, indent=1) + "\n", encoding="utf-8")
    return f


# ---- before and on the connection -----------------------------------------------------------------------------------
def live_preconnect_checks(target: LiveTarget, root: Path) -> list[Check]:
    """Shown before any connection is opened: what is about to be contacted, re-checked against the approval file.
    Never contains a password or key; the project ref is shortened."""
    ref, ident, short = target.project_ref, target.identity, target.project_ref[:4] + "…"
    try:
        approved = read_live_approval(root) or {}
    except TargetRefused:
        approved = {}
    m = POOLER_HOST_PARTS.match(ident.host or "")
    role = (ident.user or "").split(".", 1)[0]
    deny = production_denylist(root)
    try:
        is_production = (ref in explicit_production_refs(root) and deny.denies(ident) is not None
                         and ident.fingerprint() == production_identity(root).fingerprint())
    except TargetRefused:
        is_production = False
    return [
        ("project ref matches --expect-ref, the live env file and the owner's approval",
         approved.get("project_ref") == ref, short),
        ("database user names this project" + (" through the pooler (<role>.<ref>)" if ident.pooler else ""),
         (ident.user == f"{role}.{ref}") if ident.pooler else bool(ident.user), (ident.user or "").replace(ref, short)),
        ("host is the approved " + ("Session pooler host" if ident.pooler else "direct host"),
         approved.get("db_host") == ident.host and (bool(m) if ident.pooler else ident.host == f"db.{ref}.supabase.co"),
         ((ident.host or "").replace(ref, short) + (f" (pooler {m.group(1)}, region {m.group(2)})" if m else ""))),
        ("port 5432 (session mode) and the approved database",
         ident.port == STAGING_PORT and approved.get("db_name") == ident.dbname, f"{ident.port}/{ident.dbname}"),
        ("TLS: sslmode=verify-full against the approved CA certificate", target.sslmode == "verify-full"
         and target.ca_state == "ok" and approved.get("ca_sha256") == target.ca_sha256,
         f"CA sha256 {(target.ca_sha256 or '')[:16]}…, {target.ca_certs} certificate(s)"),
        (("this IS the production project: its ref and its connection are on the production denylist, so every "
          "staging tool refuses it"), is_production,
         f"{len(deny.refs)} ref(s), {len(deny.hosts)} host(s), {len(deny.identities)} identity"),
    ]


def assert_live_connected_as(conn: Any, target: LiveTarget) -> None:
    """The client side of an open connection is exactly the approved endpoint, over TLS (no libpq fallback)."""
    info = conn.info
    got = {"host": str(info.host or "").lower(), "port": str(info.port or ""), "user": str(info.user or ""),
           "dbname": str(info.dbname or "")}
    want = {"host": target.identity.host or "", "port": target.identity.port or "", "user": target.identity.user or "",
            "dbname": target.identity.dbname or ""}
    differ = [k for k in want if got[k] != want[k]]
    if differ:
        raise TargetRefused("the open connection is not the approved live endpoint (" + ", ".join(differ) + " differ)")
    if not getattr(conn.pgconn, "ssl_in_use", False):
        raise TargetRefused("the live connection is not encrypted (TLS is not in use)")


def live_identity(conn: Any) -> dict[str, Any]:
    """What the database says about itself, read-only: the staging marker's schema (must be absent), the application
    (app_owner must hold exactly one row) and the migration history."""
    def one(sql: str) -> Any:
        row = conn.execute(sql).fetchone()
        return row[0] if row else None

    marker = bool(one(f"select to_regnamespace('{MARKER_SCHEMA}') is not null"))
    app = bool(one("select to_regclass('public.app_owner') is not null"))
    owners = int(one("select count(*) from public.app_owner") or 0) if app else None
    hist = bool(one("select to_regclass('supabase_migrations.schema_migrations') is not null"))
    rows = int(one("select count(*) from supabase_migrations.schema_migrations") or 0) if hist else None
    return {"marker_schema": marker, "app_owner_table": app, "app_owner_rows": owners, "history_rows": rows}


def verify_live_connection(conn: Any, *, expected_fingerprint: str | None) -> dict[str, Any]:
    """The database proves it is the live one, differently from staging: no staging marker, the application with its
    one owner, and (after the first connect) the server fingerprint the owner's approval binds."""
    info = live_identity(conn)
    if info["marker_schema"]:
        raise TargetRefused("the connected database carries the staging marker schema: it is a disposable staging "
                            "project, not the live one; this tool never runs there")
    if not info["app_owner_table"]:
        raise TargetRefused("the connected database does not hold the application (no public.app_owner)")
    if info["app_owner_rows"] != 1:
        raise TargetRefused("the connected database does not have exactly one app_owner row")
    if not info["history_rows"]:
        raise TargetRefused("the connected database has no migration history")
    current = server_fingerprint(conn)
    info["server_fingerprint"] = current
    if expected_fingerprint is not None and (current is None or current != expected_fingerprint.strip().lower()):
        raise TargetRefused("the server's fingerprint is not the one the owner's approval binds: this is not the "
                            "database cluster that was approved (or its identity cannot be read)")
    return info
