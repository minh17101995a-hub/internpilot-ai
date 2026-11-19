"""Fail-closed location check for private files (candidate evidence, history, run state, generated CVs).

Private data may be read from or written to one place only: the repository's own git-ignored `private/` directory.
A directory merely named "private" elsewhere is not enough; symlinks are followed and `..` is resolved first.
"""

from __future__ import annotations

from pathlib import Path


class PrivatePathError(Exception):
    pass


def private_path(arg: str | Path, private_root: Path, *, must_exist: bool = False) -> Path:
    """Return the resolved path, or raise when it is not inside `private_root` (the repository's `private/`)."""
    root = private_root.resolve()
    target = Path(arg).expanduser()
    target = (target if target.is_absolute() else Path.cwd() / target).resolve()
    if target != root and root not in target.parents:
        raise PrivatePathError(f"REFUSED: {Path(arg).name} must be inside the repository's private/ directory (git-ignored)")
    if must_exist and not target.exists():
        raise PrivatePathError(f"REFUSED: {Path(arg).name} was not found under private/")
    return target
