from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime
from importlib import resources
from typing import Any, Protocol

import jsonschema

from ..net import SafeHttpClient

_SCHEMA = json.loads(
    resources.files("internpilot.schemas").joinpath("job_record.schema.json").read_text()
)
_VALIDATOR = jsonschema.Draft202012Validator(_SCHEMA, format_checker=jsonschema.FormatChecker())


@dataclass(frozen=True)
class SourceConfig:
    id: str
    provider: str
    site_token: str
    config: dict[str, Any] = field(default_factory=dict)


JobRecord = dict[str, Any]  # exactly the wire format of contracts/job_record.schema.json


def validate_job_record(rec: JobRecord) -> list[str]:
    return [
        f"{'/'.join(str(p) for p in e.path) or '$'}: {e.message}"
        for e in _VALIDATOR.iter_errors(rec)
    ]


@dataclass
class SourceRunResult:
    source_id: str
    provider: str
    attempted_at: datetime
    status: str  # ok | partial | blocked | failed
    items: list[JobRecord] = field(default_factory=list)
    error_code: str | None = None
    error_message: str | None = None
    http_status: int | None = None
    fetched: int = 0
    invalid: list[str] = field(default_factory=list)


class Adapter(Protocol):
    provider: str

    def discover(
        self, source: SourceConfig, client: SafeHttpClient, now: datetime
    ) -> SourceRunResult: ...


def source_block(
    provider: str, source_key: str, status: str, checked_at: datetime, count: int, error: str | None
) -> dict[str, Any]:
    return {
        "provider": provider,
        "source_key": source_key,
        "status": status,
        "checked_at": checked_at.isoformat().replace("+00:00", "Z"),
        "count": count,
        "error": error,
    }
