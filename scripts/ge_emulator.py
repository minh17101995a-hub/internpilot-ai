"""Offline stand-in for Supabase's Auth, Data API and Storage over a throwaway local PostgreSQL, for the G-E rehearsal
and tests only (scripts/ge_rehearsal.py). It refuses any database that is not on this machine.

Real, because every request runs inside the database the way Supabase's API runs it: connected as `authenticator`,
switched to `anon`, `authenticated` or `service_role`, with the JWT claims in `request.jwt.claims` and nothing in the
legacy per-claim settings. Grants, row-level security, policies and functions are therefore the database's own, and so
is finding F1 (a service call through the Data API is not a service context).

Modelled from Supabase's documentation, so confirmed only on staging: HTTP status codes and error bodies, Auth's user
and token handling, signed URLs, and the bucket limits, which the Storage service enforces outside the database.
"""

from __future__ import annotations

import json
import secrets
import time
import urllib.parse
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import psycopg
from psycopg import sql

from internpilot.targets import assert_local_connection

PUBLISHABLE, SECRET = "emu-publishable", "emu-secret"


def _json(v: Any) -> Any:
    return json.loads(json.dumps(v, default=str))


def _rows(cur: Any) -> Any:
    return _json([dict(zip([d.name for d in cur.description], r, strict=True)) for r in cur.fetchall()])


class LocalSupabase:
    def __init__(self, api_dsn: str, service_dsn: str, *, disable_signup: bool = True) -> None:
        self.api = psycopg.connect(api_dsn, autocommit=True)            # as authenticator, like PostgREST and Storage
        self.svc = psycopg.connect(service_dsn, autocommit=True)        # Auth's and Storage's own table access
        for c in (self.api, self.svc):
            assert_local_connection(c)
        assert self.api.execute("select session_user").fetchone() == ("authenticator",), "the API connection must be authenticator"
        self.settings: dict[str, Any] = {"disable_signup": disable_signup, "mailer_autoconfirm": False, "external": {"email": True}}
        self.users: dict[str, tuple[str, str]] = {}                     # email -> (id, password)
        self.tokens: dict[str, str] = {}                                # access token -> user id
        self.signed: dict[str, tuple[str, str, str, str | None, float]] = {}   # token -> (kind, bucket, key, user, expiry)
        self.content: dict[tuple[str, str], bytes] = {}
        self.offset = 0.0
        self.calls = 0

    # -- the clock the signed URLs use; the rehearsal moves it instead of sleeping
    def now(self) -> float:
        return time.time() + self.offset

    def advance(self, seconds: float) -> None:
        self.offset += seconds

    def close(self) -> None:
        self.api.close()
        self.svc.close()

    def call(self, method: str, path: str, body: Any = None, *, key: str = "publishable", token: str | None = None,
             headers: dict[str, str] | None = None) -> tuple[int, Any]:
        self.calls += 1
        url = urllib.parse.urlsplit(path)
        q = {k: v[0] for k, v in urllib.parse.parse_qs(url.query, keep_blank_values=True).items()}
        for prefix, handler in (("/auth/v1", self._auth), ("/rest/v1", self._rest), ("/storage/v1", self._storage)):
            if url.path.startswith(prefix + "/"):
                return handler(method, url.path[len(prefix):], q, body, key, token, headers or {})
        return 404, {"message": "no route"}

    # -- roles, as PostgREST and Storage set them
    def _role(self, key: str, token: str | None) -> tuple[str, dict[str, Any]] | None:
        if token:
            uid = self.tokens.get(token)
            return None if uid is None else ("authenticated", {"sub": uid, "role": "authenticated"})
        return ("service_role", {"role": "service_role"}) if key == "secret" else ("anon", {"role": "anon"})

    def _as(self, role: tuple[str, dict[str, Any]], fn: Callable[[Any], Any]) -> Any:
        with self.api.transaction():
            self.api.execute(sql.SQL("set local role {}").format(sql.Identifier(role[0])))
            self.api.execute("select set_config('request.jwt.claims', %s, true)", (json.dumps(role[1]),))
            return fn(self.api)

    @staticmethod
    def _pg_error(e: psycopg.Error, role: str) -> tuple[int, Any]:
        code = e.sqlstate or ""
        msg = ((e.diag.message_primary if e.diag else None) or str(e)).splitlines()[0]
        st = (401 if role == "anon" else 403) if code == "42501" else 403 if code.startswith("28") else \
            404 if code in ("42883", "42P01") else 409 if code.startswith("23") else 400
        return st, {"code": code, "message": msg, "details": None, "hint": None}

    # -- Auth
    def _auth(self, method: str, path: str, q: dict[str, str], body: Any, key: str, token: str | None,
              headers: dict[str, str]) -> tuple[int, Any]:
        if method == "GET" and path == "/settings":
            return 200, dict(self.settings)
        if method == "POST" and path == "/admin/users":
            if key != "secret":
                return 401, {"message": "This endpoint requires a valid service key"}
            email = str(body.get("email") or "")
            if email in self.users:
                return 422, {"msg": "A user with this email address has already been registered"}
            uid = str(uuid.uuid4())
            self.svc.execute("insert into auth.users(id, email) values (%s, %s)", (uid, email))
            self.users[email] = (uid, str(body.get("password") or ""))
            confirmed = datetime.now(UTC).isoformat() if body.get("email_confirm") else None
            return 200, {"id": uid, "email": email, "email_confirmed_at": confirmed, "role": "authenticated"}
        if method == "POST" and path == "/token" and q.get("grant_type") == "password":
            uid, pw = self.users.get(str(body.get("email") or ""), ("", None))
            if not uid or pw != body.get("password"):
                return 400, {"error": "invalid_grant", "error_description": "Invalid login credentials"}
            tok = "emu." + secrets.token_urlsafe(24)
            self.tokens[tok] = uid
            return 200, {"access_token": tok, "token_type": "bearer", "refresh_token": "emu-r." + secrets.token_urlsafe(12),
                         "user": {"id": uid}}
        return 404, {"message": "no route"}

    # -- Data API
    def _columns(self, table: str) -> dict[str, str]:
        rows = self.svc.execute("select attname, format_type(atttypid, atttypmod) from pg_attribute where attrelid = "
                                "to_regclass(%s) and attnum > 0 and not attisdropped", (f"public.{table}",)).fetchall()
        return {r[0]: r[1] for r in rows}

    @staticmethod
    def _value(v: Any) -> Any:
        return json.dumps(v) if isinstance(v, (dict, list)) else v

    def _where(self, q: dict[str, str], cols: dict[str, str]) -> tuple[sql.Composable, list[Any]]:
        parts, args = [], []
        for k, v in q.items():
            if k in ("select", "limit") or not v.startswith("eq."):
                continue
            parts.append(sql.SQL("{} = %s::{}").format(sql.Identifier(k), sql.SQL(cols.get(k, "text"))))
            args.append(v[3:])
        return (sql.SQL(" where ") + sql.SQL(" and ").join(parts) if parts else sql.SQL("")), args

    def _rest(self, method: str, path: str, q: dict[str, str], body: Any, key: str, token: str | None,
              headers: dict[str, str]) -> tuple[int, Any]:
        role = self._role(key, token)
        if role is None:
            return 401, {"code": "PGRST301", "message": "JWT could not be decoded"}
        represent = "return=representation" in headers.get("Prefer", "")
        try:
            if path.startswith("/rpc/"):
                return self._rpc(path[5:], body or {}, role)
            table = path.strip("/")
            cols = self._columns(table)
            if not cols:
                return 404, {"code": "42P01", "message": f"relation public.{table} does not exist"}
            where, args = self._where(q, cols)
            ident = sql.Identifier("public", table)
            if method == "GET":
                sel = q.get("select", "*")
                what = sql.SQL("*") if sel == "*" else sql.SQL(", ").join(sql.Identifier(c) for c in sel.split(","))
                stmt = sql.SQL("select {} from {}{} limit {}").format(what, ident, where, sql.Literal(int(q.get("limit", "1000"))))
                return 200, self._as(role, lambda c: _rows(c.execute(stmt, args)))
            if method == "POST":
                names = list(body)
                stmt = sql.SQL("insert into {} ({}) values ({}) returning *").format(
                    ident, sql.SQL(", ").join(sql.Identifier(n) for n in names),
                    sql.SQL(", ").join(sql.SQL("%s::{}").format(sql.SQL(cols.get(n, "text"))) for n in names))
                rows = self._as(role, lambda c: _rows(c.execute(stmt, [self._value(body[n]) for n in names])))
                return 201, (rows if represent else b"")
            if method == "PATCH":
                names = list(body)
                sets = sql.SQL(", ").join(sql.SQL("{} = %s::{}").format(sql.Identifier(n), sql.SQL(cols.get(n, "text"))) for n in names)
                stmt = sql.SQL("update {} set {}{} returning *").format(ident, sets, where)
                rows = self._as(role, lambda c: _rows(c.execute(stmt, [*(self._value(body[n]) for n in names), *args])))
                return (200, rows) if represent else (204, b"")
        except psycopg.Error as e:
            return self._pg_error(e, role[0])
        return 405, {"message": "method not emulated"}

    def _rpc(self, fn: str, args: dict[str, Any], role: tuple[str, dict[str, Any]]) -> tuple[int, Any]:
        row = self.svc.execute(
            "select p.proargnames, array(select format_type(t, null) from unnest(p.proargtypes) t), p.proretset, "
            "format_type(p.prorettype, null), rt.typtype from pg_proc p join pg_type rt on rt.oid = p.prorettype "
            "where p.proname = %s and p.pronamespace = 'public'::regnamespace", (fn,)).fetchall()
        if len(row) != 1:
            return 404, {"code": "PGRST202", "message": f"Could not find the function public.{fn}"}
        names, types, setof, rettype, typtype = row[0]
        known = dict(zip(names or [], types))
        if any(k not in known for k in args):
            return 404, {"code": "PGRST202", "message": f"Could not find the function public.{fn} with these parameters"}
        call = sql.SQL("{}({})").format(sql.Identifier("public", fn), sql.SQL(", ").join(
            sql.SQL("{} => %s::{}").format(sql.Identifier(k), sql.SQL(known[k])) for k in args))
        values = [self._value(v) for v in args.values()]
        table_like = setof or typtype == "c"
        stmt = sql.SQL("select * from {}").format(call) if table_like else sql.SQL("select {}").format(call)

        def run(c: Any) -> Any:
            cur = c.execute(stmt, values)
            if table_like:
                return _rows(cur)
            rows = cur.fetchall()
            return _json(rows[0][0]) if rows else None
        out = self._as(role, run)
        return (204, b"") if rettype == "void" else (200, out)

    # -- Storage
    def _bucket(self, bucket: str) -> tuple[bool, int | None, list[str] | None] | None:
        row = self.svc.execute("select public, file_size_limit, allowed_mime_types from storage.buckets where id = %s", (bucket,)).fetchone()
        return None if row is None else (bool(row[0]), row[1], row[2])

    @staticmethod
    def _err(code: str, error: str, msg: str) -> tuple[int, Any]:
        return 400, {"statusCode": code, "error": error, "message": msg}

    def _storage(self, method: str, path: str, q: dict[str, str], body: Any, key: str, token: str | None,
                 headers: dict[str, str]) -> tuple[int, Any]:
        role = self._role(key, token)
        if role is None:
            return self._err("403", "Unauthorized", "invalid JWT")
        user = role[1].get("sub")
        try:
            if method == "GET" and path == "/bucket":
                if key != "secret":
                    return self._err("403", "Unauthorized", "the bucket list needs the service key")
                rows = self.svc.execute("select id, id, public, file_size_limit, allowed_mime_types from storage.buckets order by id").fetchall()
                return 200, [{"id": r[0], "name": r[1], "public": r[2], "file_size_limit": r[3], "allowed_mime_types": r[4]} for r in rows]
            parts = path.split("/", 4)               # '', 'object', <kind or bucket>, <bucket>, <key>
            if method == "POST" and path.startswith("/object/upload/sign/"):
                bucket, obj = parts[4].split("/", 1)
                self._as(role, lambda c: self._probe_insert(c, bucket, obj, user))
                tok = secrets.token_urlsafe(24)
                self.signed[tok] = ("upload", bucket, obj, user, self.now() + 7200)
                return 200, {"url": f"/object/upload/sign/{bucket}/{obj}?token={tok}", "token": tok}
            if method == "PUT" and path.startswith("/object/upload/sign/"):
                bucket, obj = parts[4].split("/", 1)
                grant = self.signed.get(q.get("token", ""))
                if grant is None or grant[:3] != ("upload", bucket, obj) or grant[4] < self.now():
                    return self._err("400", "InvalidJWT", "invalid upload token")
                conf = self._bucket(bucket)
                data = bytes(body or b"")
                ctype = headers.get("Content-Type", "")
                if conf and conf[1] is not None and len(data) > conf[1]:
                    return self._err("413", "Payload too large", "The object exceeded the maximum allowed size")
                if conf and conf[2] and ctype not in conf[2]:
                    return self._err("415", "invalid_mime_type", f"mime type {ctype} is not supported")
                owner = grant[3]
                signer = ("authenticated", {"sub": owner, "role": "authenticated"}) if owner else ("anon", {"role": "anon"})
                self._as(signer, lambda c: c.execute("insert into storage.objects(bucket_id, name, owner) values (%s, %s, %s)",
                                                     (bucket, obj, owner)))
                self.content[(bucket, obj)] = data
                return 200, {"Key": f"{bucket}/{obj}"}
            if method == "POST" and path.startswith("/object/sign/"):
                bucket, obj = parts[3], parts[4]
                if not self._as(role, lambda c: c.execute("select 1 from storage.objects where bucket_id = %s and name = %s",
                                                           (bucket, obj)).fetchone()):
                    return self._err("404", "not_found", "Object not found")
                tok = secrets.token_urlsafe(24)
                self.signed[tok] = ("download", bucket, obj, user, self.now() + float((body or {}).get("expiresIn", 60)))
                return 200, {"signedURL": f"/object/sign/{bucket}/{obj}?token={tok}"}
            if method == "GET" and path.startswith("/object/sign/"):
                bucket, obj = parts[3], parts[4]
                grant = self.signed.get(q.get("token", ""))
                if grant is None or grant[:3] != ("download", bucket, obj) or grant[4] < self.now():
                    return self._err("400", "InvalidJWT", "jwt expired")
                kept = self.content.get((bucket, obj))
                return (200, kept) if kept is not None else self._err("404", "not_found", "Object not found")
            if method == "GET" and path.startswith("/object/public/"):
                conf = self._bucket(parts[3])
                if conf is None or not conf[0]:
                    return self._err("404", "not_found", "Bucket not found")
                return 200, self.content.get((parts[3], parts[4]), b"")
            if method == "GET" and path.startswith("/object/authenticated/"):
                bucket, obj = parts[3], parts[4]
                if not self._as(role, lambda c: c.execute("select 1 from storage.objects where bucket_id = %s and name = %s",
                                                           (bucket, obj)).fetchone()):
                    return self._err("404", "not_found", "Object not found")
                return 200, self.content.get((bucket, obj), b"")
            if method == "DELETE" and path.startswith("/object/"):
                bucket, names = parts[2], list((body or {}).get("prefixes") or [])
                rows = self._as(role, lambda c: c.execute("delete from storage.objects where bucket_id = %s and name = any(%s) "
                                                          "returning name, bucket_id", (bucket, names)).fetchall())
                for name, _ in rows:
                    self.content.pop((bucket, name), None)
                return 200, [{"name": n, "bucket_id": b} for n, b in rows]
        except psycopg.Error as e:
            if (e.sqlstate or "") == "42501":
                return self._err("403", "Unauthorized", "new row violates row-level security policy")
            raise
        return 404, {"message": "no route"}

    @staticmethod
    def _probe_insert(c: Any, bucket: str, obj: str, user: str | None) -> None:
        """Storage checks the insert permission when it signs an upload URL; the probe row never survives."""
        c.execute("savepoint probe")
        try:
            c.execute("insert into storage.objects(bucket_id, name, owner) values (%s, %s, %s)", (bucket, obj, user))
        finally:
            c.execute("rollback to savepoint probe")
