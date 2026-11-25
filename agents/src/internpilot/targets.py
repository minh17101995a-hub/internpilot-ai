"""Database target safety (P4.4 G-A). Every operation that can write to a database names its target, and the target
is proven before the first write. Anything missing, ambiguous or unprovable is refused (fail closed).

Two kinds of write target exist:

* ``LocalTarget``: a throwaway PostgreSQL on this machine. The connection string must name only this machine, and the
  open connection must confirm it (``inet_server_addr()`` is a loopback address, or the connection is a Unix socket).
* ``StagingTarget``: the owner's disposable Supabase project. It is configured only in an explicit staging env file
  that uses ``STAGING_*`` names, approved by the owner (the approval records the project's identity), never one of the
  known production identifiers, and recognised on the database itself: empty before the baseline, carrying the staging
  marker after it. Every command that connects to it also names the project ref (``--expect-ref``), connects with an
  explicit host, port, user and database over TLS with ``sslmode=verify-full`` against the owner-supplied Supabase CA
  certificate (bound into the approval by its SHA-256), and checks on the open connection that libpq did not fall back
  to anything else (P4.4 G-B).

The production env files (``agents/.env``, ``apps/web/.env.local``) are never used as a staging target or as staging
credentials. They are read only to add their project identifiers to the production denylist.

Messages never contain passwords, keys or full connection strings.
"""

from __future__ import annotations

import hashlib
import ipaddress
import json
import os
import re
import subprocess
import urllib.parse
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from psycopg import ProgrammingError
from psycopg.conninfo import conninfo_to_dict

UTC = timezone.utc  # noqa: UP017 - the owner runs these tools with whatever Python is at hand (3.10 to 3.14)
REF_RE = re.compile(r"^[a-z0-9]{20}$")
LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})
SUPABASE_DIRECT_HOST = re.compile(r"^db\.([a-z0-9]{20})\.supabase\.co$")
SUPABASE_API_HOST = re.compile(r"^([a-z0-9]{20})\.supabase\.co$")
SUPABASE_POOLER_HOST = re.compile(r"^[a-z0-9-]+\.pooler\.supabase\.com$")
POOLER_USER = re.compile(r"^[a-z_]+\.([a-z0-9]{20})$")  # postgres.<ref>

STAGING_MARKER = "disposable-staging"
PRODUCTION_ENV_FILES = ("agents/.env", "apps/web/.env.local")
PRODUCTION_URL_KEYS = ("SUPABASE_DATABASE_URL", "SUPABASE_URL", "NEXT_PUBLIC_SUPABASE_URL")
# Names that belong to the production configuration: a staging env file that contains any of them is ambiguous.
PRODUCTION_KEYS = frozenset(
    {"SUPABASE_DATABASE_URL", "SUPABASE_URL", "NEXT_PUBLIC_SUPABASE_URL", "SUPABASE_SECRET_KEY",
     "NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY", "SUPABASE_SERVICE_ROLE_KEY", "OWNER_USER_ID", "INTERNPILOT_HOSTED_DSN"}
)
STAGING_DB_KEYS = ("STAGING_PROJECT_REF", "STAGING_DATABASE_URL", "STAGING_SSLROOTCERT")
STAGING_API_KEYS = ("STAGING_SUPABASE_URL", "STAGING_SECRET_KEY", "STAGING_PUBLISHABLE_KEY")
DENYLIST_FILE = Path("private/internpilot2/targets/production_targets.json")
APPROVAL_FILE = Path("private/internpilot2/staging/APPROVED_TARGET.json")
LIBPQ_ENV = ("PGHOST", "PGHOSTADDR", "PGSERVICE", "PGSERVICEFILE")
# A staging connection string must be complete and encrypted: no libpq defaults, no plaintext fallback, session mode.
STAGING_SSLMODES = frozenset({"verify-full"})   # owner decision (G-B): the server's certificate AND host name are verified
# TLS settings come only from STAGING_SSLROOTCERT; the connection string itself may not carry any (no weaker override).
DSN_TLS_KEYS_REFUSED = ("sslrootcert", "sslcert", "sslkey", "sslpassword", "sslcrl", "sslcrldir", "sslsni",
                        "sslnegotiation", "sslcompression", "ssl_min_protocol_version", "ssl_max_protocol_version",
                        "sslcertmode", "requiressl", "gssencmode")
CA_MAX_BYTES = 65536
STAGING_PORT = "5432"          # Session pooler or direct connection; the transaction pooler (6543) breaks session checks
PASSWORD_PLACEHOLDERS = ("replace_with", "your-password", "your-database-password", "<password>")
# Never handed to the Supabase CLI: anything that could carry production credentials or redirect a connection.
CLI_ENV_DROP = re.compile(r"^(SUPABASE_|PG|NEXT_PUBLIC_SUPABASE_|INTERNPILOT_)|^DATABASE_URL$")
# The Supabase CLI that applied migrations 003-006 to the live project (P2/P3 evidence). Pinned: an unpinned `npx supabase`
# resolves to whatever is newest (3.x at the time of P4.4 G-A, a major version change). Change only with a recorded test run.
SUPABASE_CLI_VERSION = "2.122.0"
SUPABASE_CLI = f"supabase@{SUPABASE_CLI_VERSION}"


def supabase_cli_env(base: dict[str, str] | None = None) -> dict[str, str]:
    """Environment for `npx supabase@<pin>`: npx may install exactly the pinned package without an interactive prompt.
    The target is only ever --db-url: no Supabase, libpq or database variable from the caller's shell is passed on
    (no platform token, no PGPASSWORD/PGHOST, no production URL)."""
    env = {k: v for k, v in (os.environ if base is None else base).items() if not CLI_ENV_DROP.match(k)}
    env["npm_config_yes"] = "true"
    return env


class TargetRefused(RuntimeError):
    """Raised before any write when the target cannot be proven safe. The message never carries a secret."""


# ---- identity of a connection string ---------------------------------------------------------------------------------
@dataclass(frozen=True)
class DbIdentity:
    kind: Literal["local", "supabase", "other"]
    host: str | None          # None: Unix socket (libpq default)
    port: str | None
    user: str | None
    dbname: str | None
    project_ref: str | None
    pooler: bool = False

    def label(self) -> str:
        """Redacted description for messages: no password, project ref shortened."""
        host, user, ref = self.host or "unix-socket", self.user or "?", ""
        if self.project_ref:
            short = self.project_ref[:4] + "…"
            host, user, ref = host.replace(self.project_ref, short), user.replace(self.project_ref, short), f" project {short}"
        return f"{self.kind} {user}@{host}:{self.port or 'default'}/{self.dbname or '?'}{ref}"

    def fingerprint(self) -> str:
        canon = "|".join([self.kind, self.host or "", self.port or "", self.user or "", self.dbname or "", self.project_ref or ""])
        return hashlib.sha256(canon.encode()).hexdigest()


def identify(dsn: str) -> DbIdentity:
    """Classify a connection string without connecting. Refuses forms whose real destination is ambiguous."""
    if not dsn or not dsn.strip():
        raise TargetRefused("no database target was given")
    try:
        d: dict[str, str | None] = {k: (None if v is None else str(v)) for k, v in conninfo_to_dict(dsn).items()}
    except Exception as e:
        raise TargetRefused("the connection string cannot be parsed") from e
    if "service" in d:
        raise TargetRefused("a libpq service name hides the real host; give host, port, user and dbname explicitly")
    host = d.get("host") or os.environ.get("PGHOST") or None
    hostaddr = d.get("hostaddr") or os.environ.get("PGHOSTADDR") or None
    if os.environ.get("PGSERVICE") or os.environ.get("PGSERVICEFILE"):
        raise TargetRefused("PGSERVICE/PGSERVICEFILE is set in the environment; unset it so the target is explicit")
    if (host and "," in host) or (hostaddr and "," in hostaddr):
        raise TargetRefused("several hosts in one connection string are refused (ambiguous target)")
    port, user, dbname = d.get("port") or None, d.get("user") or None, d.get("dbname") or None
    if port and "," in port:
        raise TargetRefused("several ports in one connection string are refused (ambiguous target)")
    if hostaddr:
        # libpq connects to hostaddr and uses host only for authentication and TLS: both must name this machine
        try:
            loop = ipaddress.ip_address(hostaddr).is_loopback
        except ValueError as e:
            raise TargetRefused("hostaddr is not an IP address") from e
        if loop and (host is None or host in LOCAL_HOSTS or host.startswith("/")):
            return DbIdentity("local", host, port, user, dbname, None)
        return DbIdentity("other", host, port, user, dbname, None)
    if host is None or host.startswith("/") or host in LOCAL_HOSTS:
        return DbIdentity("local", host, port, user, dbname, None)
    h = host.lower()
    m = SUPABASE_DIRECT_HOST.match(h)
    if m:
        ref = m.group(1)
        mu = POOLER_USER.match(user or "")
        if mu and mu.group(1) != ref:
            raise TargetRefused("the user names a different project than the host (ambiguous target)")
        return DbIdentity("supabase", h, port, user, dbname, ref)
    if SUPABASE_POOLER_HOST.match(h):
        mu = POOLER_USER.match(user or "")
        if not mu:
            raise TargetRefused("a Supabase pooler connection must name its project in the user (postgres.<ref>)")
        return DbIdentity("supabase", h, port, user, dbname, mu.group(1), pooler=True)
    return DbIdentity("other", h, port, user, dbname, None)


def project_ref_of_url(url: str) -> str | None:
    host = (urllib.parse.urlsplit(url).hostname or "").lower()
    m = SUPABASE_API_HOST.match(host)
    return m.group(1) if m else None


def dsn_secrets(dsn: str) -> list[str]:
    """Strings to scrub from any output: the whole string and its password (raw and percent-decoded)."""
    out = {dsn}
    pw: str | None
    try:
        raw = conninfo_to_dict(dsn).get("password")
        pw = None if raw is None else str(raw)
    except ProgrammingError:
        pw = None
    if not pw and "://" in dsn:
        pw = urllib.parse.urlsplit(dsn).password
    if pw:
        out.update({pw, urllib.parse.unquote(pw), urllib.parse.quote(pw, safe="")})
    return [s for s in out if s and len(s) >= 4]


def scrub(text: str, secrets: list[str]) -> str:
    for s in sorted(secrets, key=len, reverse=True):
        text = text.replace(s, "<redacted>")
    return text


def password_state(dsn: str) -> Literal["set", "placeholder", "missing"]:
    """Whether the connection string carries a real password, without ever returning it."""
    try:
        raw = conninfo_to_dict(dsn).get("password")
    except ProgrammingError:
        return "missing"
    pw = "" if raw is None else str(raw)
    if not pw:
        return "missing"
    if any(p in pw.lower() for p in PASSWORD_PLACEHOLDERS) or (pw.startswith("[") and pw.endswith("]")):
        return "placeholder"
    return "set"


def encode_db_url(u: str) -> str:
    """Percent-encode a raw password so libpq parses the URL (dashboard strings may contain '@' or '#')."""
    m = re.match(r"^(?P<s>[a-z]+)://(?P<u>[^:/]+):(?P<p>.*)@(?P<r>[^@]+)$", u)
    if not m or "%" in m["p"]:
        return u
    return f"{m['s']}://{m['u']}:{urllib.parse.quote(m['p'], safe='')}@{m['r']}"


def read_env_file(path: Path) -> dict[str, str]:
    """KEY=VALUE lines; '#' comments and ' #' trailing comments ignored. Never consults os.environ."""
    env: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        v = v.split(" #", 1)[0].strip().strip('"').strip("'")
        if v:
            env[k.strip()] = v
    return env


# ---- local target ----------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class LocalTarget:
    identity: DbIdentity
    dsn: str = field(repr=False)

    def label(self) -> str:
        return self.identity.label()


def resolve_local(dsn: str) -> LocalTarget:
    ident = identify(dsn)
    if ident.kind != "local":
        raise TargetRefused(f"not a database on this machine: {ident.label()}")
    return LocalTarget(ident, dsn)


def assert_local_connection(conn: Any) -> None:
    """The server's own answer decides: a loopback address, or a Unix socket (NULL)."""
    row = conn.execute("select inet_server_addr()::text").fetchone()
    addr = row[0] if row else None
    if addr is None:
        return
    if not ipaddress.ip_address(str(addr).split("/")[0]).is_loopback:
        raise TargetRefused("the connected server is not on this machine")


# ---- production denylist ---------------------------------------------------------------------------------------------
@dataclass
class Denylist:
    refs: set[str] = field(default_factory=set)
    hosts: set[str] = field(default_factory=set)
    identities: set[str] = field(default_factory=set)   # DbIdentity fingerprints of production connection strings
    explicit_refs: int = 0
    sources: list[str] = field(default_factory=list)

    def denies(self, ident: DbIdentity) -> str | None:
        if ident.project_ref and ident.project_ref in self.refs:
            return "its project is on the production denylist"
        if ident.host and not ident.pooler and ident.host in self.hosts:
            return "its host is on the production denylist"
        if ident.fingerprint() in self.identities:
            return "it is the production connection (inherited production credentials)"
        return None


def production_denylist(root: Path, *, require_explicit: bool = True) -> Denylist:
    """Explicit denylist file (owner-maintained) plus the identifiers of the production env files."""
    dl = Denylist()
    f = root / DENYLIST_FILE
    if f.exists():
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except ValueError as e:
            raise TargetRefused(f"{DENYLIST_FILE} is not valid JSON") from e
        refs = {str(r).strip().lower() for r in data.get("project_refs", []) if str(r).strip()}
        bad = [r for r in refs if not REF_RE.match(r)]
        if bad:
            raise TargetRefused(f"{DENYLIST_FILE} holds {len(bad)} value(s) that are not Supabase project refs")
        dl.refs |= refs
        dl.hosts |= {str(h).strip().lower() for h in data.get("hosts", []) if str(h).strip()}
        dl.explicit_refs = len(refs)
        dl.sources.append(str(DENYLIST_FILE))
    if require_explicit and dl.explicit_refs == 0:
        raise TargetRefused(f"the production denylist is missing or empty: create {DENYLIST_FILE} "
                            "(scripts/staging_target.py init-denylist)")
    for rel in PRODUCTION_ENV_FILES:
        p = root / rel
        if not p.exists():
            continue
        env = read_env_file(p)
        for k in PRODUCTION_URL_KEYS:
            v = env.get(k)
            if not v:
                continue
            if k == "SUPABASE_DATABASE_URL":
                try:
                    ident = identify(encode_db_url(v))
                except TargetRefused:
                    continue
                dl.identities.add(ident.fingerprint())
                if ident.project_ref:
                    dl.refs.add(ident.project_ref)
                if ident.host and not ident.pooler:
                    dl.hosts.add(ident.host)
            else:
                ref = project_ref_of_url(v)
                if ref:
                    dl.refs.add(ref)
                    dl.hosts |= {f"{ref}.supabase.co", f"db.{ref}.supabase.co"}
        dl.sources.append(rel)
    return dl


def write_denylist_from_env(root: Path) -> tuple[Path, int]:
    """Create the explicit denylist from the production env files. Never overwrites an existing file."""
    f = root / DENYLIST_FILE
    if f.exists():
        raise TargetRefused(f"{DENYLIST_FILE} already exists; edit it by hand instead")
    dl = production_denylist(root, require_explicit=False)
    if not dl.refs:
        raise TargetRefused("no production project ref found in agents/.env or apps/web/.env.local")
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({"comment": "Known production (live) Supabase identifiers. Staging operations refuse them.",
                             "project_refs": sorted(dl.refs), "hosts": sorted(dl.hosts),
                             "created_at": datetime.now(UTC).isoformat(timespec="seconds")}, indent=1) + "\n",
                 encoding="utf-8")
    return f, len(dl.refs)


# ---- TLS: the Supabase CA certificate --------------------------------------------------------------------------------
def ca_file_state(path: Path) -> tuple[Literal["ok", "missing", "invalid"], str | None, int]:
    """(state, sha256, certificate count) of a CA file: PEM certificates only, no private key, small."""
    if not path.is_file():
        return "missing", None, 0
    data = path.read_bytes()
    n = data.count(b"-----BEGIN CERTIFICATE-----")
    if len(data) > CA_MAX_BYTES or n == 0 or b"PRIVATE KEY" in data or n != data.count(b"-----END CERTIFICATE-----"):
        return "invalid", None, n
    return "ok", hashlib.sha256(data).hexdigest(), n


def with_tls(dsn: str, ca_file: Path) -> str:
    """The connection string the tools actually use: the owner's string plus the absolute CA path and no GSSAPI
    encryption (TLS is then the only possible encryption, so verify-full always applies)."""
    extra = {"sslrootcert": str(ca_file), "gssencmode": "disable"}
    if "://" not in dsn:
        from psycopg.conninfo import make_conninfo

        return make_conninfo(dsn, **extra)
    u = urllib.parse.urlsplit(dsn)
    q = urllib.parse.parse_qsl(u.query, keep_blank_values=True) + list(extra.items())
    return urllib.parse.urlunsplit(u._replace(query=urllib.parse.urlencode(q, quote_via=urllib.parse.quote)))


# ---- staging target --------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class StagingTarget:
    project_ref: str
    identity: DbIdentity
    dsn: str = field(repr=False)
    env_file: Path
    api_url: str | None = None
    secret_key: str | None = field(default=None, repr=False)
    publishable_key: str | None = field(default=None, repr=False)
    owner_user_id: str | None = None
    ca_file: Path | None = None
    ca_state: str = "missing"
    ca_sha256: str | None = None
    ca_certs: int = 0
    sslmode: str | None = None

    def label(self) -> str:
        return f"staging {self.identity.label()}"

    def secrets(self) -> list[str]:
        out = dsn_secrets(self.dsn)
        out += [s for s in (self.secret_key, self.publishable_key) if s]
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


def load_staging(env_file: Path | str | None, root: Path, *, need_api: bool = False) -> StagingTarget:
    """Read and check the staging configuration (no approval check, no connection)."""
    if env_file is None or str(env_file).strip() == "":
        raise TargetRefused("no staging env file was given (--staging-env or INTERNPILOT_STAGING_ENV)")
    path = Path(env_file).expanduser().resolve()
    root = root.resolve()
    if not path.is_file():
        raise TargetRefused("the staging env file does not exist")
    if any(path == (root / rel).resolve() for rel in PRODUCTION_ENV_FILES):
        raise TargetRefused("a production env file cannot be used as the staging configuration")
    if _inside(path, root) and not _inside(path, root / "private"):
        raise TargetRefused("keep the staging env file under private/ (git-ignored) or outside the repository")
    env = read_env_file(path)
    clash = sorted(PRODUCTION_KEYS & env.keys())
    if clash:
        raise TargetRefused("the staging env file contains production setting names (" + ", ".join(clash)
                            + "); use STAGING_* names only")
    need = list(STAGING_DB_KEYS) + (list(STAGING_API_KEYS) if need_api else [])
    missing = [k for k in need if not env.get(k)]
    if missing:
        raise TargetRefused("missing in the staging env file: " + ", ".join(missing))
    ref = env["STAGING_PROJECT_REF"].strip().lower()
    if not REF_RE.match(ref):
        raise TargetRefused("STAGING_PROJECT_REF is not a Supabase project ref (20 lowercase letters/digits)")
    dsn = encode_db_url(env["STAGING_DATABASE_URL"].strip())
    ident = identify(dsn)
    if ident.kind != "supabase":
        raise TargetRefused(f"the staging database must be a Supabase project, not {ident.kind} ({ident.label()})")
    if ident.project_ref != ref:
        raise TargetRefused("STAGING_DATABASE_URL names a different project than STAGING_PROJECT_REF")
    api_url = env.get("STAGING_SUPABASE_URL")
    if api_url:
        aref = project_ref_of_url(api_url)
        if aref != ref:
            raise TargetRefused("STAGING_SUPABASE_URL names a different project than STAGING_PROJECT_REF")
    deny = production_denylist(root)
    why = deny.denies(ident)
    if why:
        raise TargetRefused(f"refusing the staging target: {why}")
    if api_url and (project_ref_of_url(api_url) or "") in deny.refs:
        raise TargetRefused("refusing the staging API URL: its project is on the production denylist")
    # only after the production checks: a live identifier is always reported as such
    parts = {k: ("" if v is None else str(v)) for k, v in conninfo_to_dict(dsn).items()}
    implicit = [k for k in ("port", "user", "dbname") if not parts.get(k)]
    if implicit:
        raise TargetRefused("STAGING_DATABASE_URL must name " + ", ".join(implicit) + " explicitly (no libpq defaults)")
    if parts["port"] != STAGING_PORT:
        raise TargetRefused("STAGING_DATABASE_URL must use port 5432 (Session pooler or direct connection); "
                            "the transaction pooler on 6543 is refused")
    if parts.get("sslmode") not in STAGING_SSLMODES:
        raise TargetRefused("STAGING_DATABASE_URL must end with ?sslmode=verify-full (certificate and host name "
                            "verified against STAGING_SSLROOTCERT); require, verify-ca and weaker modes are refused")
    tls_overrides = sorted(k for k in parts if k in DSN_TLS_KEYS_REFUSED)
    if tls_overrides:
        raise TargetRefused("STAGING_DATABASE_URL may not set " + ", ".join(tls_overrides)
                            + "; TLS settings come only from STAGING_SSLROOTCERT")
    ca = Path(env["STAGING_SSLROOTCERT"]).expanduser()
    ca = (ca if ca.is_absolute() else root / ca).resolve()
    if _inside(ca, root) and not _inside(ca, root / "private"):
        raise TargetRefused("keep the CA certificate (STAGING_SSLROOTCERT) under private/ or outside the repository")
    ca_state, ca_sha, ca_n = ca_file_state(ca)
    owner = env.get("STAGING_OWNER_USER_ID")
    return StagingTarget(ref, ident, with_tls(dsn, ca), path, api_url, env.get("STAGING_SECRET_KEY"),
                         env.get("STAGING_PUBLISHABLE_KEY"), owner, ca, ca_state, ca_sha, ca_n, parts["sslmode"])


def check_approval(target: StagingTarget, root: Path) -> None:
    f = root / APPROVAL_FILE
    if not f.exists():
        raise TargetRefused(f"the staging target is not approved: no {APPROVAL_FILE} "
                            "(the owner runs: scripts/staging_target.py approve --staging-env <file> --confirm-ref <ref>)")
    try:
        approved = json.loads(f.read_text(encoding="utf-8"))
    except ValueError as e:
        raise TargetRefused(f"{APPROVAL_FILE} is not valid JSON") from e
    now = target.approval_record()
    changed = [k for k in ("project_ref", "db_identity", "db_host", "db_port", "db_user", "db_name", "sslmode", "ca_sha256")
               if approved.get(k) != now.get(k)]
    if now.get("api_host") and approved.get("api_host") != now.get("api_host"):
        changed.append("api_host")
    if changed:
        raise TargetRefused("the staging target changed since the owner approved it (" + ", ".join(changed)
                            + "); re-approve it explicitly or restore the approved configuration")


def resolve_staging(env_file: Path | str | None, root: Path, *, expect_ref: str | None,
                    need_api: bool = False) -> StagingTarget:
    """For every command that connects: the project is named twice (the env file and --expect-ref), both agree with
    the owner's approval, and the database password has been filled in by the owner."""
    target = load_staging(env_file, root, need_api=need_api)
    if not expect_ref or not expect_ref.strip():
        raise TargetRefused("name the staging project explicitly: --expect-ref <project ref> "
                            "(INTERNPILOT_STAGING_REF for pytest)")
    if expect_ref.strip().lower() != target.project_ref:
        raise TargetRefused("--expect-ref names a different project than the staging env file; nothing was done")
    if target.ca_state != "ok":
        raise TargetRefused(f"the CA certificate named by STAGING_SSLROOTCERT is {target.ca_state}; download it from the "
                            "staging project's Database Settings (SSL Configuration) into private/")
    check_approval(target, root)
    state = password_state(target.dsn)
    if state != "set":
        raise TargetRefused(f"the staging database password is {state} in the staging env file; the owner fills it "
                            "in there, never in chat")
    return target


POOLER_HOST_PARTS = re.compile(r"^(aws-\d+)-([a-z0-9-]+)\.pooler\.supabase\.com$")


def preconnect_checks(target: StagingTarget, root: Path) -> list[tuple[str, bool, str]]:
    """Shown before any connection is opened: what is about to be contacted, re-checked against the approval file.
    Never contains a password or key; the project ref is shortened."""
    ref, ident, short = target.project_ref, target.identity, target.project_ref[:4] + "…"
    try:
        approved = json.loads((root / APPROVAL_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        approved = {}
    m = POOLER_HOST_PARTS.match(ident.host or "")
    role = (ident.user or "").split(".", 1)[0]
    deny = production_denylist(root)
    return [
        ("project ref matches --expect-ref, the staging env file and the owner's approval",
         approved.get("project_ref") == ref, short),
        ("database user names this project" + (" through the pooler (<role>.<ref>)" if ident.pooler else ""),
         (ident.user == f"{role}.{ref}") if ident.pooler else bool(ident.user), (ident.user or "").replace(ref, short)),
        ("host is the approved " + ("Session pooler host" if ident.pooler else "direct host"),
         approved.get("db_host") == ident.host and (bool(m) if ident.pooler else ident.host == f"db.{ref}.supabase.co"),
         ((ident.host or "").replace(ref, short) + (f" (pooler {m.group(1)}, region {m.group(2)})" if m else ""))),
        ("port 5432 (session mode) and the approved database", ident.port == STAGING_PORT and approved.get("db_name") == ident.dbname,
         f"{ident.port}/{ident.dbname}"),
        ("TLS: sslmode=verify-full against the approved CA certificate", target.sslmode == "verify-full"
         and target.ca_state == "ok" and approved.get("ca_sha256") == target.ca_sha256,
         f"CA sha256 {(target.ca_sha256 or '')[:16]}…, {target.ca_certs} certificate(s)"),
        ("not a production identifier (denylist)", deny.denies(ident) is None,
         f"{len(deny.refs)} ref(s), {len(deny.hosts)} host(s), {len(deny.identities)} identity"),
    ]


def assert_connected_as(conn: Any, target: StagingTarget) -> None:
    """The client side of an open connection is exactly the approved endpoint, over TLS. libpq can fall back (another
    host, environment defaults, plaintext under sslmode=prefer); this proves on the live connection that it did not."""
    info = conn.info
    got = {"host": str(info.host or "").lower(), "port": str(info.port or ""), "user": str(info.user or ""),
           "dbname": str(info.dbname or "")}
    want = {"host": target.identity.host or "", "port": target.identity.port or "", "user": target.identity.user or "",
            "dbname": target.identity.dbname or ""}
    differ = [k for k in want if got[k] != want[k]]
    if differ:
        raise TargetRefused("the open connection is not the approved staging endpoint (" + ", ".join(differ) + " differ)")
    if not getattr(conn.pgconn, "ssl_in_use", False):
        raise TargetRefused("the staging connection is not encrypted (TLS is not in use)")


def checked_repo_root(path: str | Path) -> Path:
    """A --repo-root given on the command line (tools run from an exported copy of the branch): an InternPilot checkout
    whose private/ folder is git-ignored, so staging settings and evidence can never be committed."""
    p = Path(path).expanduser().resolve()
    if not (p / ".git").exists() or not (p / "agents").is_dir() or not (p / "supabase" / "migrations").is_dir():
        raise TargetRefused("--repo-root is not an InternPilot repository checkout")
    r = subprocess.run(["git", "-C", str(p), "check-ignore", "-q", "private/internpilot2/staging/staging.env"],
                       capture_output=True, check=False, env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"})
    if r.returncode != 0:
        raise TargetRefused("--repo-root: private/ is not git-ignored in that checkout; refusing to keep staging files there")
    return p


def write_approval(target: StagingTarget, root: Path, *, confirm_ref: str, replace: bool = False) -> Path:
    if confirm_ref.strip().lower() != target.project_ref:
        raise TargetRefused("--confirm-ref does not match STAGING_PROJECT_REF; nothing was approved")
    if target.ca_state != "ok" or not target.ca_sha256:
        raise TargetRefused(f"the CA certificate is {target.ca_state}; the approval binds it, so add it first")
    f = root / APPROVAL_FILE
    if f.exists() and not replace:
        old = json.loads(f.read_text(encoding="utf-8"))
        if old.get("project_ref") != target.project_ref or old.get("db_identity") != target.identity.fingerprint():
            raise TargetRefused("another staging target is already approved; pass --replace to approve this one instead")
    rec = target.approval_record() | {"approved_at": datetime.now(UTC).isoformat(timespec="seconds"),
                                      "approved_via": "scripts/staging_target.py approve"}
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(rec, indent=1) + "\n", encoding="utf-8")
    return f


# ---- what the database says about itself -----------------------------------------------------------------------------
StagingState = Literal["empty", "marked", "unmarked"]


def server_fingerprint(conn: Any) -> str | None:
    """SHA-256 of the cluster's system identifier: fixed when the cluster was created, unique to it, and independent of
    the pooler address, host name or version string. None if the server does not let this role read it."""
    try:
        with conn.transaction():
            row = conn.execute("select system_identifier::text from pg_control_system()").fetchone()
    except Exception:  # noqa: BLE001 - any refusal means "not readable"; callers treat None as a failed check
        return None
    return hashlib.sha256(str(row[0]).encode()).hexdigest() if row and row[0] else None


def staging_state(conn: Any) -> tuple[StagingState, dict[str, Any]]:
    """'empty': no migration history, no app tables, no marker. 'marked': exactly one staging marker row in the G-C
    format (project ref, bootstrap id, server fingerprint). 'unmarked': anything else (for example a database that
    already holds the application without the marker, or a marker row of another shape)."""
    def one(sql: str) -> Any:
        row = conn.execute(sql).fetchone()
        return row[0] if row else None

    history = 0
    if one("select to_regclass('supabase_migrations.schema_migrations') is not null"):
        history = int(one("select count(*) from supabase_migrations.schema_migrations") or 0)
    app = bool(one("select to_regclass('public.app_owner') is not null"))
    marker_rows: list[Any] = []
    if one("select to_regclass('internpilot_env.marker') is not null"):
        marker_rows = [r[0] for r in conn.execute("select to_jsonb(m) from internpilot_env.marker m").fetchall()]
    info: dict[str, Any] = {"migration_history_rows": history, "app_tables": app, "marker_rows": len(marker_rows)}
    if marker_rows:
        row = marker_rows[0]
        if (len(marker_rows) == 1 and row.get("kind") == STAGING_MARKER and row.get("bootstrap_id")
                and row.get("server_fingerprint")):
            info.update(marker_ref=row.get("project_ref"), bootstrap_id=str(row["bootstrap_id"]),
                        marker_fingerprint=row["server_fingerprint"])
            return "marked", info
        return "unmarked", info
    if history == 0 and not app:
        return "empty", info
    return "unmarked", info


def verify_staging_connection(conn: Any, target: StagingTarget, *, expect: Literal["empty", "marked"]) -> dict[str, Any]:
    state, info = staging_state(conn)
    if expect == "empty":
        if state != "empty":
            raise TargetRefused("the staging database is not an empty, new project (it already holds migrations, "
                                "application tables or a marker); the baseline runs only on a fresh project")
        return info
    if state != "marked":
        raise TargetRefused("the connected database does not carry the staging marker; it is not the approved "
                            "disposable project, or its marker bootstrap has not run")
    if info.get("marker_ref") != target.project_ref:
        raise TargetRefused("the staging marker names a different project than the approved target")
    current = server_fingerprint(conn)
    if current is None or current != info.get("marker_fingerprint"):
        raise TargetRefused("the server's fingerprint does not match the one recorded in the staging marker: this is "
                            "not the cluster that was bootstrapped (or its identity cannot be read)")
    return info


# The marker (G-C1): created once, by the bootstrap, in a transaction that first proves the database is the approved,
# untouched project. Strict DDL on purpose: `create schema` fails if anything by that name exists.
MARKER_DDL = """
create schema internpilot_env;
comment on schema internpilot_env is 'InternPilot P4.4: identifies the disposable staging project. Not application data.';
create table internpilot_env.marker (
  kind text primary key check (kind = 'disposable-staging'),
  project_ref text not null check (project_ref ~ '^[a-z0-9]{20}$'),
  bootstrap_id uuid not null unique,
  server_fingerprint text not null check (server_fingerprint ~ '^[0-9a-f]{64}$'),
  created_at timestamptz not null default now()
);
alter table internpilot_env.marker enable row level security;
"""
MARKER_ROLES = ("anon", "authenticated", "service_role")


def write_staging_marker(conn: Any, target: StagingTarget | str, *, bootstrap_id: uuid.UUID | None = None,
                         fingerprint: str | None = None) -> uuid.UUID:
    """Create the marker schema, table and its one row. Low level: no checks of its own. Hosted, only the bootstrap
    (internpilot.bootstrap) calls it, inside the transaction that verified the database first."""
    ref = target if isinstance(target, str) else target.project_ref
    bid = bootstrap_id or uuid.uuid4()
    fp = fingerprint or server_fingerprint(conn)
    if not fp:
        raise TargetRefused("the server fingerprint is not readable; the marker records it")
    conn.execute(MARKER_DDL)
    for stmt in marker_revoke_statements(conn):
        conn.execute(stmt)
    conn.execute(MARKER_INSERT_SQL, (STAGING_MARKER, ref, bid, fp))
    return bid


MARKER_INSERT_SQL = ("insert into internpilot_env.marker(kind, project_ref, bootstrap_id, server_fingerprint) "
                     "values (%s, %s, %s, %s)")


def marker_revoke_statements(conn: Any) -> list[str]:
    """No privilege on the marker for PUBLIC or any Data API role that exists on this server."""
    present = [r for r in MARKER_ROLES if conn.execute("select 1 from pg_roles where rolname = %s", (r,)).fetchone()]
    out: list[str] = []
    for who in ["public", *present]:
        out.append(f"revoke all on schema internpilot_env from {who}")
        out.append(f"revoke all on table internpilot_env.marker from {who}")
    return out


WriteTarget = LocalTarget | StagingTarget


def verify_write_target(conn: Any, target: WriteTarget | None) -> None:
    """The single check every writer calls on its open connection before the first write."""
    if isinstance(target, LocalTarget):
        assert_local_connection(conn)
    elif isinstance(target, StagingTarget):
        assert_connected_as(conn, target)
        verify_staging_connection(conn, target, expect="marked")
    else:
        raise TargetRefused("no verified write target")
