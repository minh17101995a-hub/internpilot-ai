"""P3-B Eligibility Scoring — a pure, deterministic, explainable evaluation library (LOCAL ONLY).

Owner design decisions (2026-10-28): eight hard gates grouped into legal/academic eligibility, timing, posting
applicability, posting availability and owner exclusions (owner exclusions are never presented as legal ineligibility);
strict evidence for work authorisation and school eligibility (attestation alone never establishes job-specific legal or
academic eligibility); an unknown gate can never become a pass by inference; soft-fit weights skills 35 / track 25 /
experience 20 / preferences 15 / completeness 5 (provisional, configurable); score capped at 60 and labelled title-only
when the job description is missing; evidence confidence reported separately from the score; posting freshness window
30 days, freshness alone never proves liveness; CV drafts and import-time history never imply a submission.

No database access, no network, no model calls: callers pass plain data (see `types.py`) and receive a JSON-serialisable
evaluation that validates against `internpilot/schemas/job_evaluation.schema.json` (contract_version 1.3: graduation-cohort
conditions reported in G9 and never used as dates; excluded-track phrase matches reported as possible_match for owner
confirmation; skill level 'example'; experience credit only from grounded skills/roles; no claim text, notes or imported
profile text in any output).
"""

from internpilot.eligibility.evaluate import evaluate
from internpilot.eligibility.types import (
    DEFAULT_WEIGHTS,
    ChecklistItem,
    Fact,
    Job,
    PriorHistoryFlag,
    ProfileSnapshot,
    Weights,
)

__all__ = ["DEFAULT_WEIGHTS", "ChecklistItem", "Fact", "Job", "PriorHistoryFlag", "ProfileSnapshot", "Weights", "evaluate"]
