"""Safe, GET-only HTTP client for public job boards (docs/SOURCE_INTEGRATION.md §3).

Policy enforced in code, not in prompts: HTTPS only, hostname allowlist, SSRF guard (resolved addresses must be
public), at most 2 redirects and only to allowlisted hosts, 5 MB cap, bounded retries with Retry-After/backoff.
There is deliberately no POST/PUT/DELETE method on this client.
"""

from __future__ import annotations

import ipaddress
import json
import random
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

USER_AGENT = "InternPilot/0.2 (read-only job discovery; owner contact UNVERIFIED)"
MAX_BYTES = 5 * 1024 * 1024
REDIRECT_CODES = {301, 302, 303, 307, 308}


SIZE_CAP_MESSAGE = "response exceeds size cap"


class HttpError(Exception):
    """Classified failure. `code` is one of the A1 error codes from docs/04_AGENT_CONTRACTS.md."""

    def __init__(self, code: str, message: str, status: int | None = None):
        super().__init__(f"{code}: {message}")
        self.code = code
        self.status = status
        self.message = message


def is_size_cap(e: HttpError) -> bool:
    """True only for the client's own response-size refusal (not for any other INVALID_RESPONSE)."""
    return e.code == "INVALID_RESPONSE" and e.message == SIZE_CAP_MESSAGE


@dataclass
class HttpResponse:
    status: int
    headers: dict[str, str]
    body: bytes
    url: str

    def json(self) -> Any:
        try:
            return json.loads(self.body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as e:
            raise HttpError("INVALID_RESPONSE", f"body is not JSON: {e}") from e


Transport = Callable[[str, dict[str, str], float], HttpResponse]
Resolver = Callable[[str], list[str]]


def _default_resolver(host: str) -> list[str]:
    try:
        infos = socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)
    except socket.gaierror as e:
        raise HttpError("SOURCE_UNAVAILABLE", f"DNS failure for {host}") from e
    return sorted({str(i[4][0]) for i in infos})


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(
        self, req: Any, fp: Any, code: Any, msg: Any, headers: Any, newurl: Any
    ) -> None:
        return None


def _urllib_transport(url: str, headers: dict[str, str], timeout: float) -> HttpResponse:
    opener = urllib.request.build_opener(_NoRedirect)
    req = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with opener.open(req, timeout=timeout) as r:
            body = r.read(MAX_BYTES + 1)
            return HttpResponse(
                r.status, {k.lower(): v for k, v in r.headers.items()}, body, r.geturl()
            )
    except urllib.error.HTTPError as e:
        body = e.read(MAX_BYTES + 1) if e.fp else b""
        return HttpResponse(e.code, {k.lower(): v for k, v in e.headers.items()}, body, url)
    except TimeoutError as e:
        raise HttpError("SOURCE_TIMEOUT", "request timed out") from e
    except urllib.error.URLError as e:
        if isinstance(e.reason, (TimeoutError, socket.timeout)):
            raise HttpError("SOURCE_TIMEOUT", "request timed out") from e
        raise HttpError("SOURCE_UNAVAILABLE", str(e.reason)[:120]) from e


@dataclass
class SafeHttpClient:
    allowlist: frozenset[str]
    transport: Transport = _urllib_transport
    resolver: Resolver = _default_resolver
    sleep: Callable[[float], None] = time.sleep
    timeout: float = 20.0
    max_retries: int = 3
    max_redirects: int = 2
    max_bytes: int = MAX_BYTES
    min_interval: float = 1.0
    _last_request_at: dict[str, float] = field(default_factory=dict)

    # ---- policy ----
    def validate_url(self, url: str) -> str:
        p = urllib.parse.urlsplit(url)
        if p.scheme != "https":
            raise HttpError("SOURCE_BLOCKED", "only https:// is allowed")
        host = (p.hostname or "").lower()
        if not host or host not in self.allowlist:
            raise HttpError("SOURCE_BLOCKED", f"host not allowlisted: {host or '(none)'}")
        if p.username or p.password:
            raise HttpError("SOURCE_BLOCKED", "credentials in URL are not allowed")
        for addr in self.resolver(host):
            ip = ipaddress.ip_address(addr)
            if not ip.is_global:
                raise HttpError(
                    "SOURCE_BLOCKED", f"host resolves to a non-public address ({ip.version})"
                )
        return host

    # ---- GET with bounded retries and redirects ----
    def get(self, url: str) -> HttpResponse:
        current = url
        for _ in range(self.max_redirects + 1):
            host = self.validate_url(current)
            resp = self._get_with_retries(current, host)
            if resp.status in REDIRECT_CODES:
                loc = resp.headers.get("location")
                if not loc:
                    raise HttpError("INVALID_RESPONSE", "redirect without Location", resp.status)
                current = urllib.parse.urljoin(current, loc)
                continue
            if 200 <= resp.status < 300:
                if len(resp.body) > self.max_bytes:
                    raise HttpError("INVALID_RESPONSE", SIZE_CAP_MESSAGE, resp.status)
                return resp
            raise HttpError(self._classify(resp.status), f"HTTP {resp.status}", resp.status)
        raise HttpError("SOURCE_BLOCKED", "too many redirects")

    def _get_with_retries(self, url: str, host: str) -> HttpResponse:
        headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
        attempt = 0
        while True:
            attempt += 1
            self._politeness(host)
            try:
                resp = self.transport(url, headers, self.timeout)
            except HttpError as e:
                if (
                    e.code in ("SOURCE_TIMEOUT", "SOURCE_UNAVAILABLE")
                    and attempt < self.max_retries
                ):
                    self.sleep(self._backoff(attempt))
                    continue
                raise
            if resp.status == 429 or 500 <= resp.status < 600:
                if attempt >= self.max_retries:
                    raise HttpError(
                        self._classify(resp.status),
                        f"HTTP {resp.status} after {attempt} attempts",
                        resp.status,
                    )
                self.sleep(self._retry_delay(resp, attempt))
                continue
            return resp

    def _politeness(self, host: str) -> None:
        last = self._last_request_at.get(host)
        now = time.monotonic()
        if last is not None and now - last < self.min_interval:
            self.sleep(self.min_interval - (now - last))
        self._last_request_at[host] = time.monotonic()

    @staticmethod
    def _classify(status: int) -> str:
        if status == 429:
            return "RATE_LIMITED"
        if status in (401, 403):
            return "SOURCE_BLOCKED"
        if status == 404:
            return "SOURCE_UNAVAILABLE"
        if status >= 500:
            return "SOURCE_UNAVAILABLE"
        return "INVALID_RESPONSE"

    @staticmethod
    def _backoff(attempt: int) -> float:
        return min(60.0, (2.0**attempt) + random.uniform(0, 1))

    def _retry_delay(self, resp: HttpResponse, attempt: int) -> float:
        ra = resp.headers.get("retry-after")
        if ra:
            try:
                return min(60.0, max(0.0, float(ra)))
            except ValueError:
                pass
        return self._backoff(attempt)
