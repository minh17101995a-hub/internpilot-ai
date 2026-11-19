from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from internpilot.cv.registry import EvidenceRegistry, load_registry
from internpilot.cv.tailor import JobTarget

FIXTURE = Path(__file__).parent / "fixtures" / "registry_synthetic.json"


@pytest.fixture
def raw_registry() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(FIXTURE.read_text(encoding="utf-8"))
    return data


@pytest.fixture(scope="session")
def registry() -> EvidenceRegistry:
    return load_registry(FIXTURE)


TargetFactory = Callable[..., JobTarget]


@pytest.fixture(scope="session")
def target() -> TargetFactory:
    def make(family: str = "product", **terms: float) -> JobTarget:
        return JobTarget(job_key="greenhouse:acme:1", employer="Acme Robotics", title="Product Intern", family=family,
                         terms=terms or {"product": 3, "requirements": 2, "testing": 2, "analytics": 1},
                         jd_snapshot_sha256=hashlib.sha256(b"jd").hexdigest())

    return make
