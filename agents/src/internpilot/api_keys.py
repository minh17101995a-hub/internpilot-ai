"""The staging project's Supabase API URL and keys, checked offline (P4.4 G-E, docs/v2/25 and 26).

Only the current key formats are accepted (the owner's rule of 23 Nov 2026): a publishable key starts `sb_publishable_`
and a secret key `sb_secret_`. A legacy JWT key is refused, whichever project it names, and so is a swapped pair. No
function here returns, prints or logs a key: callers get its kind, never its value.
"""

from __future__ import annotations

import re
import urllib.parse
from typing import Any

KEY_FORMS = {"publishable": re.compile(r"sb_publishable_[A-Za-z0-9_-]{8,256}"),
             "secret": re.compile(r"sb_secret_[A-Za-z0-9_-]{8,256}")}
DESCRIBE = {
    "publishable": "a publishable key (sb_publishable_...)",
    "secret": "a secret key (sb_secret_...)",
    "legacy": "a legacy JWT key, which is not accepted",
    "unknown": "not a Supabase API key in the sb_publishable_ or sb_secret_ format",
}


def key_kind(key: str) -> str:
    """'publishable', 'secret', 'legacy' (a JWT-shaped key) or 'unknown'."""
    for kind, form in KEY_FORMS.items():
        if form.fullmatch(key):
            return kind
    if key.startswith("eyJ") and key.count(".") == 2:
        return "legacy"
    return "unknown"


def pair_problems(publishable: str, secret: str) -> list[str]:
    """Why this pair cannot be used, in words that never contain either value. Empty when it can."""
    out = []
    pk, sk = key_kind(publishable), key_kind(secret)
    if pk != "publishable":
        out.append("the value for STAGING_PUBLISHABLE_KEY is " + DESCRIBE[pk]
                   + ("; it would reach the browser, so it is refused" if pk == "secret" else ""))
    if sk != "secret":
        out.append("the value for STAGING_SECRET_KEY is " + DESCRIBE[sk])
    if publishable and publishable == secret:
        out.append("the two values are identical")
    return out


def api_url_check(target: Any) -> tuple[str, bool, str]:
    """The API URL is https://<this project>.supabase.co and nothing else."""
    parts = urllib.parse.urlsplit(target.api_url or "")
    ok = (parts.scheme == "https" and parts.hostname == f"{target.project_ref}.supabase.co" and parts.path in ("", "/")
          and not parts.query and not parts.port)
    return ("the API URL is https://<this project>.supabase.co, nothing else", ok,
            (parts.hostname or "?").replace(target.project_ref, target.project_ref[:4] + "…"))


def api_key_checks(target: Any) -> list[tuple[str, bool, str]]:
    """Each key is the kind its name says. A swapped pair fails both checks, so the secret key can never reach the
    browser through the publishable slot. The detail is the kind only."""
    pk, sk = key_kind(target.publishable_key or ""), key_kind(target.secret_key or "")
    return [("STAGING_PUBLISHABLE_KEY is a publishable key (sb_publishable_...; legacy JWT keys refused)", pk == "publishable", pk),
            ("STAGING_SECRET_KEY is a secret key (sb_secret_...; legacy JWT keys refused)", sk == "secret", sk)]
