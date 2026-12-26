"""Run installed scientific programs with fixed arguments, limits and a clean environment."""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from bioimagingmcp.config import apply_saved_config
from bioimagingmcp.path_policy import allowed_roots

_TAIL = 8000
_KEEP_ENV = ("PATH", "HOME", "USERPROFILE", "SYSTEMROOT", "TMPDIR", "TEMP", "TMP", "LANG",
             "JAVA_HOME", "JAVA_TOOL_OPTIONS", "DISPLAY", "NXF_HOME", "NXF_OFFLINE")


def find_program(setting: str, *names: str) -> str | None:
    """The configured executable wins; otherwise search PATH."""
    apply_saved_config()
    configured = os.getenv(setting)
    if configured:
        return shutil.which(configured)
    for name in names:
        found = shutil.which(name)
        if found:
            return found
    return None


def require_program(setting: str, *names: str) -> str:
    found = find_program(setting, *names)
    if not found:
        raise RuntimeError(f"{names[0]} was not found. Install it or set {setting}")
    return found


def require_code_execution() -> None:
    """Workflow and script files run arbitrary code, so the user must opt in."""
    apply_saved_config()
    if os.getenv("BIOIMAGINGMCP_ALLOW_CODE_EXECUTION") != "1":
        raise PermissionError(
            "This tool runs code from a script or workflow file. "
            "Set BIOIMAGINGMCP_ALLOW_CODE_EXECUTION=1 to allow it."
        )


def require_directory(path: str) -> Path:
    resolved = Path(path).expanduser().resolve(strict=True)
    if not resolved.is_dir():
        raise ValueError(f"Not a directory: {path}")
    if not any(resolved == root or root in resolved.parents for root in allowed_roots()):
        raise PermissionError("Directory is outside configured BioImagingMCP allowed roots")
    return resolved


def new_output(path: str) -> Path:
    """An output file must be new and inside the allowed roots; nothing is overwritten."""
    target = Path(path).expanduser()
    resolved = require_directory(str(target.parent)) / target.name
    if resolved.exists() or resolved.is_symlink():
        raise FileExistsError(f"Refusing to overwrite: {path}")
    return resolved


def run_program(command: list[str], *, timeout: int, cwd: Path | None = None,
                stdin: str | None = None, check: bool = True) -> dict[str, Any]:
    if not 1 <= timeout <= 86_400:
        raise ValueError("timeout_seconds must be 1..86400")
    env = {key: os.environ[key] for key in _KEEP_ENV if key in os.environ}
    with tempfile.TemporaryDirectory() as scratch, tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        try:
            done = subprocess.run(command, input=None if stdin is None else stdin.encode(), stdout=out,
                                  stderr=err, cwd=cwd or scratch, env=env, timeout=timeout, check=False,
                                  **({"stdin": subprocess.DEVNULL} if stdin is None else {}))
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError(f"{Path(command[0]).name} timed out after {timeout} seconds") from exc
        texts = []
        for handle in (out, err):
            handle.seek(max(0, handle.seek(0, os.SEEK_END) - _TAIL))
            texts.append(handle.read().decode(errors="replace"))
    result = {"exit_code": done.returncode, "stdout": texts[0], "stderr": texts[1]}
    if check and done.returncode != 0:
        raise RuntimeError(f"{Path(command[0]).name} failed ({done.returncode}): {(texts[1] or texts[0])[-2000:]}")
    return result
