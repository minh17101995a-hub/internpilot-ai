"""Rendering: the approved builder writes the DOCX, LibreOffice converts it to PDF. Local tools only, bounded time.

The builder is the Node script `packages/cv-builder/build_cv.js` (template `ats-a4-v1`). Content is passed through a
temporary file that is removed afterwards, so no candidate text is left outside the output folder.
"""

from __future__ import annotations

import functools
import hashlib
import json
import os
import shlex
import shutil
import subprocess
import tempfile
import zipfile
from collections.abc import Mapping
from pathlib import Path
from typing import Any

TEMPLATE_ID = "ats-a4-v1"
BUILD_CFG: dict[str, int] = {"line": 240, "roleBefore": 20}
BUILD_TIMEOUT_S = 60
CONVERT_TIMEOUT_S = 180


class RenderError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(f"{code}: {message}")
        self.code = code


def builder_path() -> Path:
    env = os.environ.get("CV_BUILDER_JS")
    p = Path(env) if env else Path(__file__).resolve().parents[4] / "packages" / "cv-builder" / "build_cv.js"
    if not p.is_file():
        raise RenderError("BUILDER_MISSING", "the CV builder script was not found")
    return p


def template_sha256() -> str:
    """Hash of the template: builder source plus its settings. Recorded with every generated CV."""
    h = hashlib.sha256(builder_path().read_bytes())
    h.update(json.dumps(BUILD_CFG, sort_keys=True).encode())
    return h.hexdigest()


def tools_available() -> dict[str, bool]:
    soffice = shlex.split(os.environ.get("SOFFICE_BIN", "soffice"))
    return {"node": shutil.which("node") is not None, "soffice": shutil.which(soffice[0]) is not None}


@functools.lru_cache(maxsize=1)
def tools_ready() -> bool:
    """True when a CV can be built here: node, the pinned `docx` library (after `npm ci`) and LibreOffice."""
    if not all(tools_available().values()):
        return False
    try:
        r = subprocess.run([shutil.which("node") or "node", "-e", "require.resolve('docx')"], cwd=builder_path().parent,
                           capture_output=True, timeout=30, check=False)
    except (OSError, subprocess.SubprocessError, RenderError):
        return False
    return r.returncode == 0


def _strip_directory_entries(docx: Path) -> None:
    """Rewrite the archive without folder entries (some co-editing services refuse a DOCX that has them)."""
    with zipfile.ZipFile(docx) as zin:
        items = [(i, zin.read(i.filename)) for i in zin.infolist() if not i.filename.endswith("/")]
    tmp = docx.with_suffix(".tmp")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
        for info, data in items:
            zout.writestr(info, data)
    tmp.replace(docx)


def build_docx(content: Mapping[str, Any], out_docx: Path) -> None:
    if out_docx.exists():
        raise RenderError("WOULD_OVERWRITE", f"{out_docx.name} already exists; a new version needs a new file name")
    node = shutil.which("node")
    if node is None:
        raise RenderError("TOOL_MISSING", "node is required to build the DOCX")
    out_docx.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="ipcv_") as tmp:
        cpath = Path(tmp) / "content.json"
        cpath.write_text(json.dumps(content, ensure_ascii=False), encoding="utf-8")
        try:
            r = subprocess.run([node, str(builder_path()), str(cpath), json.dumps(BUILD_CFG), str(out_docx)],
                               capture_output=True, text=True, timeout=BUILD_TIMEOUT_S, check=False)
        except subprocess.TimeoutExpired as e:
            raise RenderError("BUILD_TIMEOUT", "the DOCX builder did not finish in time") from e
    if r.returncode != 0 or not out_docx.is_file():
        raise RenderError("BUILD_FAILED", (r.stderr or r.stdout).strip().splitlines()[-1][:200] if (r.stderr or r.stdout).strip() else "no output")
    _strip_directory_entries(out_docx)


def convert_pdf(docx: Path) -> Path:
    pdf = docx.with_suffix(".pdf")
    if pdf.exists():
        raise RenderError("WOULD_OVERWRITE", f"{pdf.name} already exists; a new version needs a new file name")
    cmd = shlex.split(os.environ.get("SOFFICE_BIN", "soffice"))
    if shutil.which(cmd[0]) is None:
        raise RenderError("TOOL_MISSING", "LibreOffice (soffice) is required to produce the PDF")
    try:
        r = subprocess.run([*cmd, "--headless", "--convert-to", "pdf", "--outdir", str(docx.parent), str(docx)],
                           capture_output=True, text=True, timeout=CONVERT_TIMEOUT_S, check=False)
    except subprocess.TimeoutExpired as e:
        raise RenderError("CONVERT_TIMEOUT", "the PDF conversion did not finish in time") from e
    if r.returncode != 0 or not pdf.is_file():
        raise RenderError("CONVERT_FAILED", "LibreOffice did not produce a PDF")
    return pdf


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()
