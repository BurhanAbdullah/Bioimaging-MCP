"""Shared filesystem boundary policy for scientific server inputs."""
from __future__ import annotations

import os
from pathlib import Path

_ALLOWED_PATHS_ENV = "BIOIMAGINGMCP_ALLOWED_PATHS"


def allowed_roots() -> tuple[Path, ...]:
    """Return canonical readable roots; default to the user's home directory.

    Multiple roots are separated with the platform path separator. Roots must
    already exist so a typo cannot silently widen or relocate the boundary.
    """
    raw = os.getenv(_ALLOWED_PATHS_ENV)
    if raw is None:
        values = [str(Path.home())]
    else:
        values = [item.strip() for item in raw.split(os.pathsep)]
        if not values or any(not item for item in values):
            raise ValueError(f"{_ALLOWED_PATHS_ENV} must contain non-empty directory paths")

    roots: list[Path] = []
    for value in values:
        try:
            root = Path(value).expanduser().resolve(strict=True)
        except (OSError, RuntimeError) as exc:
            raise ValueError(f"Configured allowed path root is unavailable: {value}") from exc
        if not root.is_dir():
            raise ValueError(f"Configured allowed path root is not a directory: {value}")
        if root not in roots:
            roots.append(root)
    return tuple(roots)


def resolve_allowed_file(value: str | os.PathLike[str]) -> Path:
    """Resolve an existing file and reject paths escaping all approved roots.

    Resolution follows symlinks before containment is checked, preventing a
    symlink inside an approved directory from exposing an external file.
    """
    try:
        candidate = Path(value).expanduser().resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise FileNotFoundError(f"Input file is unavailable: {value}") from exc
    if not candidate.is_file():
        raise FileNotFoundError(f"Input file not found: {candidate}")

    roots = allowed_roots()
    if not any(candidate == root or root in candidate.parents for root in roots):
        raise PermissionError(
            f"Input path is outside configured BioImagingMCP allowed roots: {candidate}"
        )
    return candidate


__all__ = ["allowed_roots", "resolve_allowed_file"]
