"""Evidence-based CV tailoring (InternPilot 2.0, the P4 engine).

A CV is assembled only from an owner-approved evidence registry: every header line, date, bullet, skills line and
summary is a registry entry that traces to an approved CV. The engine selects and orders entries for a posting, renders
an editable DOCX and a matching PDF on one A4 page, checks both files, and records the template, JD and registry
versions. A package that fails QA is never eligible for notification. Nothing is invented and nothing is submitted.
"""

from internpilot.cv.package import CvPackage, tailor_cv
from internpilot.cv.registry import EvidenceRegistry, RegistryError, load_registry
from internpilot.cv.tailor import CvPlan, JobTarget, build_content, plan_cv

__all__ = ["CvPackage", "CvPlan", "EvidenceRegistry", "JobTarget", "RegistryError", "build_content", "load_registry",
           "plan_cv", "tailor_cv"]
