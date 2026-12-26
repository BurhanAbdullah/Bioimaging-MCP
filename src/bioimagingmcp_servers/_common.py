"""Shared input limits and optional-dependency errors for the science servers."""
from __future__ import annotations

import functools
import gzip
import importlib
import io
import os
from pathlib import Path
from typing import Any, TextIO

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from bioimagingmcp.path_policy import resolve_allowed_file

# Errors these tools raise on purpose, with a message the caller can act on.
_EXPECTED = (ValueError, PermissionError, FileNotFoundError, FileExistsError, RuntimeError, TimeoutError)


class ScienceServer(MCPServer):
    """An MCP server that tells the client why a tool refused or failed."""

    def add_tool(self, fn: Any, *args: Any, **kwargs: Any) -> None:
        @functools.wraps(fn)
        def explained(*call_args: Any, **call_kwargs: Any) -> Any:
            try:
                return fn(*call_args, **call_kwargs)
            except _EXPECTED as exc:
                raise ToolError(str(exc)) from exc

        super().add_tool(explained, *args, **kwargs)


def positive_env(name: str, default: int) -> int:
    value = int(os.getenv(name, str(default)))
    if value <= 0:
        raise ValueError(f"{name} must be positive")
    return value


def require_file(path: str) -> Path:
    """Resolve an input inside the allowed roots and enforce the size limit."""
    resolved = resolve_allowed_file(path)
    if resolved.stat().st_size > positive_env("BIOIMAGINGMCP_MAX_INPUT_BYTES", 512 * 1024**2):
        raise ValueError("Input file exceeds BIOIMAGINGMCP_MAX_INPUT_BYTES")
    return resolved


def max_records() -> int:
    return positive_env("BIOIMAGINGMCP_MAX_RECORDS", 1_000_000)


class _LimitedReader(io.RawIOBase):
    """Stop decompression once the decoded size limit is passed."""

    def __init__(self, raw: Any, limit: int) -> None:
        self._raw, self._left = raw, limit

    def readable(self) -> bool:
        return True

    def readinto(self, buffer: Any) -> int:
        chunk = self._raw.read(len(buffer))
        self._left -= len(chunk)
        if self._left < 0:
            raise ValueError("Decoded input exceeds BIOIMAGINGMCP_MAX_DECODED_BYTES")
        buffer[: len(chunk)] = chunk
        return len(chunk)

    def close(self) -> None:
        self._raw.close()
        super().close()


def open_text(path: Path) -> TextIO:
    """Open plain or gzip text with a cap on decoded bytes."""
    raw = gzip.open(path, "rb") if path.suffix.lower() == ".gz" else path.open("rb")
    limit = positive_env("BIOIMAGINGMCP_MAX_DECODED_BYTES", 512 * 1024**2)
    return io.TextIOWrapper(io.BufferedReader(_LimitedReader(raw, limit)), encoding="utf-8")


def optional(module: str, extra: str) -> Any:
    try:
        return importlib.import_module(module)
    except ImportError as exc:
        hint = f'pip install "bioimagingmcp[{extra}] @ git+https://github.com/BurhanAbdullah/Bioimaging-MCP"'
        raise RuntimeError(f"Install with: {hint}") from exc
