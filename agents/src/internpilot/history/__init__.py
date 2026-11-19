"""Application history for InternPilot 2.0: the private manifest of earlier work, duplicate matching and import.

The manifest is private data (git-ignored `private/` tree). A CV file never implies a submission: a record is
`SUBMITTED_USER_CONFIRMED` only when it carries the owner's own confirmation, and the importer never sets that status.
"""

from internpilot.history.manifest import (
    HistoryError,
    HistoryIndex,
    HistoryManifest,
    HistoryMatch,
    HistoryRecord,
    import_plan,
    load_manifest,
    verify_files,
)

__all__ = ["HistoryError", "HistoryIndex", "HistoryManifest", "HistoryMatch", "HistoryRecord", "import_plan",
           "load_manifest", "verify_files"]
