"""SafeHttpClient policy (T04, T28): https-only, allowlist, SSRF guard, bounded retries, redirects, size cap, GET-only."""

import pytest

from internpilot.net import HttpError, HttpResponse, SafeHttpClient

ALLOW = frozenset({"boards-api.greenhouse.io", "api.lever.co"})


def make(responses, resolver=None, sleeps=None):
    calls = []

    def transport(url, headers, timeout):
        calls.append(url)
        r = responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r

    sleeps = sleeps if sleeps is not None else []
    c = SafeHttpClient(
        allowlist=ALLOW,
        transport=transport,
        resolver=resolver or (lambda h: ["8.8.8.8"]),
        sleep=sleeps.append,
        min_interval=0,
    )
    return c, calls, sleeps


def ok(body=b"{}", status=200, headers=None, url="https://boards-api.greenhouse.io/x"):
    return HttpResponse(status, headers or {}, body, url)


def test_https_only_and_allowlist():
    c, _, _ = make([])
    with pytest.raises(HttpError, match="only https"):
        c.get("http://boards-api.greenhouse.io/v1/boards/x/jobs")
    with pytest.raises(HttpError, match="not allowlisted"):
        c.get("https://evil.example/jobs")
    with pytest.raises(HttpError, match="credentials"):
        c.get("https://user:pw@api.lever.co/v0/postings/x")


@pytest.mark.parametrize(
    "addr",
    ["127.0.0.1", "10.1.2.3", "192.168.0.5", "169.254.169.254", "::1", "fd00::1", "100.64.0.1"],
)
def test_ssrf_guard_rejects_non_public_resolution(addr):
    c, calls, _ = make([ok()], resolver=lambda h: [addr])
    with pytest.raises(HttpError, match="non-public"):
        c.get("https://api.lever.co/v0/postings/x")
    assert calls == [], "no request is sent when resolution is unsafe"


def test_redirect_only_within_allowlist_and_bounded():
    c, calls, _ = make(
        [
            ok(status=302, headers={"location": "https://api.lever.co/v0/postings/y"}),
            ok(b"[]", url="https://api.lever.co/v0/postings/y"),
        ]
    )
    assert c.get("https://api.lever.co/v0/postings/x").body == b"[]"
    assert len(calls) == 2
    c, calls, _ = make([ok(status=301, headers={"location": "https://evil.example/steal"})])
    with pytest.raises(HttpError, match="not allowlisted"):
        c.get("https://api.lever.co/v0/postings/x")
    c, calls, _ = make(
        [
            ok(status=302, headers={"location": "/a"}),
            ok(status=302, headers={"location": "/b"}),
            ok(status=302, headers={"location": "/c"}),
        ]
    )
    with pytest.raises(HttpError, match="too many redirects"):
        c.get("https://api.lever.co/v0/postings/x")


def test_429_honours_retry_after_then_gives_up_as_rate_limited():
    c, calls, sleeps = make(
        [
            ok(status=429, headers={"retry-after": "2"}),
            ok(status=429, headers={"retry-after": "3"}),
            ok(status=429),
        ]
    )
    with pytest.raises(HttpError) as ei:
        c.get("https://api.lever.co/v0/postings/x")
    assert ei.value.code == "RATE_LIMITED" and ei.value.status == 429
    assert len(calls) == 3 and sleeps[:2] == [2.0, 3.0], "bounded retries with Retry-After honoured"


def test_5xx_retried_then_unavailable_and_429_then_success():
    c, calls, _ = make([ok(status=503), ok(status=502), ok(status=500)])
    with pytest.raises(HttpError) as ei:
        c.get("https://api.lever.co/v0/postings/x")
    assert ei.value.code == "SOURCE_UNAVAILABLE" and len(calls) == 3
    c, calls, _ = make([ok(status=429, headers={"retry-after": "1"}), ok(b"[1]")])
    assert c.get("https://api.lever.co/v0/postings/x").json() == [1]


def test_timeout_retried_then_classified():
    c, calls, _ = make(
        [
            HttpError("SOURCE_TIMEOUT", "t"),
            HttpError("SOURCE_TIMEOUT", "t"),
            HttpError("SOURCE_TIMEOUT", "t"),
        ]
    )
    with pytest.raises(HttpError) as ei:
        c.get("https://api.lever.co/v0/postings/x")
    assert ei.value.code == "SOURCE_TIMEOUT" and len(calls) == 3


def test_403_404_classification_and_size_cap_and_bad_json():
    c, _, _ = make([ok(status=403)])
    with pytest.raises(HttpError) as ei:
        c.get("https://api.lever.co/v0/postings/x")
    assert ei.value.code == "SOURCE_BLOCKED"
    c, _, _ = make([ok(status=404)])
    with pytest.raises(HttpError) as ei:
        c.get("https://api.lever.co/v0/postings/x")
    assert ei.value.code == "SOURCE_UNAVAILABLE"
    c, _, _ = make([ok(b"x" * (5 * 1024 * 1024 + 1))])
    with pytest.raises(HttpError, match="size cap"):
        c.get("https://api.lever.co/v0/postings/x")
    c, _, _ = make([ok(b"<html>")])
    with pytest.raises(HttpError, match="not JSON"):
        c.get("https://api.lever.co/v0/postings/x").json()


def test_client_is_get_only():
    assert not any(hasattr(SafeHttpClient, m) for m in ("post", "put", "delete", "patch"))
