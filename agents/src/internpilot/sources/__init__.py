from .base import Adapter, JobRecord, SourceConfig, SourceRunResult, validate_job_record
from .fixture import FixtureAdapter
from .greenhouse import GreenhouseAdapter
from .lever import LeverAdapter

REGISTRY: dict[str, Adapter] = {
    "fixture": FixtureAdapter(),
    "greenhouse": GreenhouseAdapter(),
    "lever": LeverAdapter(),
}
LIVE_PROVIDERS = frozenset({"greenhouse", "lever"})

__all__ = [
    "LIVE_PROVIDERS",
    "REGISTRY",
    "Adapter",
    "JobRecord",
    "SourceConfig",
    "SourceRunResult",
    "validate_job_record",
]
