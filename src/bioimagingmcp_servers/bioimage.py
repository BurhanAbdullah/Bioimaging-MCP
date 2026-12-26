"""BioImagingMCP bioimage server: deterministic local-image primitives."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from mcp.server.mcpserver import Image, MCPServer

from bioimagingmcp.http import create_streamable_http_app
from bioimagingmcp_servers._common import ScienceServer
from bioimagingmcp.path_policy import resolve_allowed_file


def _require_path(path: str) -> Path:
    p = resolve_allowed_file(path)
    limit = int(os.getenv("BIOIMAGINGMCP_MAX_INPUT_BYTES", str(512 * 1024**2)))
    if limit <= 0:
        raise ValueError("BIOIMAGINGMCP_MAX_INPUT_BYTES must be positive")
    if p.stat().st_size > limit:
        raise ValueError("Input image exceeds BIOIMAGINGMCP_MAX_INPUT_BYTES")
    return p


def _load_image(path: Path):
    try:
        import numpy as np
        import tifffile
    except ImportError as exc:
        raise RuntimeError('Install with: pip install "bioimagingmcp[bioimage] @ git+https://github.com/BurhanAbdullah/Bioimaging-MCP"') from exc

    max_elements = int(os.getenv("BIOIMAGINGMCP_MAX_IMAGE_ELEMENTS", str(100_000_000)))
    if max_elements <= 0:
        raise ValueError("BIOIMAGINGMCP_MAX_IMAGE_ELEMENTS must be positive")
    max_decoded_bytes = int(
        os.getenv("BIOIMAGINGMCP_MAX_DECODED_BYTES", str(512 * 1024**2))
    )
    if max_decoded_bytes <= 0:
        raise ValueError("BIOIMAGINGMCP_MAX_DECODED_BYTES must be positive")

    with tifffile.TiffFile(path) as tif:
        series = tif.series[0]
        shape = series.shape
        elements = 1
        for dimension in shape:
            elements *= int(dimension)
        if elements > max_elements:
            raise ValueError(
                f"Image contains {elements} elements; exceeds "
                "BIOIMAGINGMCP_MAX_IMAGE_ELEMENTS"
            )
        dtype = np.dtype(series.dtype)
        decoded_bytes = elements * dtype.itemsize
        if decoded_bytes > max_decoded_bytes:
            raise ValueError(
                f"Decoded image requires {decoded_bytes} bytes; exceeds "
                "BIOIMAGINGMCP_MAX_DECODED_BYTES"
            )

    return np.asarray(tifffile.imread(path))


def create_server() -> MCPServer:
    mcp = ScienceServer("BioImagingMCP-BioImage")

    @mcp.tool()
    def inspect_image(path: str) -> dict[str, Any]:
        """Inspect a local TIFF image without modifying it."""
        p = _require_path(path)
        a = _load_image(p)
        return {
            "path": str(p),
            "shape": list(a.shape),
            "dtype": str(a.dtype),
            "ndim": int(a.ndim),
            "min": float(a.min()),
            "max": float(a.max()),
            "mean": float(a.mean()),
            "std": float(a.std()),
        }

    @mcp.tool()
    def intensity_summary(path: str) -> dict[str, Any]:
        """Return robust intensity percentiles for local image QA."""
        p = _require_path(path)
        a = _load_image(p)
        import numpy as np

        values = np.percentile(
            a.astype(np.float64, copy=False).ravel(),
            [1, 5, 25, 50, 75, 95, 99],
        )
        return {
            "path": str(p),
            "percentiles": {
                str(k): float(v)
                for k, v in zip([1, 5, 25, 50, 75, 95, 99], values)
            },
        }

    @mcp.tool()
    def threshold_image(path: str, method: str = "otsu") -> dict[str, Any]:
        """Compute an Otsu threshold summary without persisting data."""
        if method.lower() != "otsu":
            raise ValueError("Only method='otsu' is currently implemented")
        p = _require_path(path)
        a = _load_image(p)
        try:
            from skimage.filters import threshold_otsu
        except ImportError as exc:
            raise RuntimeError('Install with: pip install "bioimagingmcp[bioimage] @ git+https://github.com/BurhanAbdullah/Bioimaging-MCP"') from exc
        import numpy as np

        t = float(threshold_otsu(a))
        mask = np.asarray(a) > t
        return {
            "path": str(p),
            "method": "otsu",
            "threshold": t,
            "foreground_fraction": float(mask.mean()),
            "shape": list(mask.shape),
        }
    @mcp.tool()
    def measure_objects(path: str, min_area: int = 20, max_objects: int = 200) -> dict[str, Any]:
        """Otsu-segment a 2D grayscale TIFF and measure bright connected objects."""
        if min_area < 1 or not 1 <= max_objects <= 5000:
            raise ValueError("min_area must be >= 1 and max_objects 1..5000")
        p = _require_path(path)
        a = _load_image(p)
        if a.ndim != 2:
            raise ValueError("measure_objects needs a single 2D grayscale image")
        try:
            from skimage.filters import threshold_otsu
            from skimage.measure import label, regionprops
        except ImportError as exc:
            raise RuntimeError('Install with: pip install "bioimagingmcp[bioimage] @ git+https://github.com/BurhanAbdullah/Bioimaging-MCP"') from exc

        threshold = float(threshold_otsu(a))
        regions = [r for r in regionprops(label(a > threshold), intensity_image=a) if r.area >= min_area]
        return {
            "path": str(p),
            "threshold": threshold,
            "object_count": len(regions),
            "truncated": len(regions) > max_objects,
            "objects": [
                {
                    "label": int(r.label),
                    "area_pixels": int(r.area),
                    "centroid_yx": [float(v) for v in r.centroid],
                    "mean_intensity": float(r.intensity_mean),
                    "eccentricity": float(r.eccentricity),
                }
                for r in regions[:max_objects]
            ],
        }

    @mcp.tool(structured_output=False)
    def preview_image(path: str, max_size: int = 800) -> Image:
        """Return a contrast-stretched PNG preview of a 2D grayscale or RGB TIFF."""
        if not 64 <= max_size <= 2048:
            raise ValueError("max_size must be 64..2048")
        p = _require_path(path)
        a = _load_image(p)
        if not (a.ndim == 2 or (a.ndim == 3 and a.shape[-1] in (3, 4))):
            raise ValueError("preview_image needs a 2D grayscale or RGB image")
        import io

        try:
            import imageio.v3 as iio
            import numpy as np
        except ImportError as exc:
            hint = 'pip install "bioimagingmcp[bioimage] @ git+https://github.com/BurhanAbdullah/Bioimaging-MCP"'
            raise RuntimeError(f"Install with: {hint}") from exc

        step = max(1, int(np.ceil(max(a.shape[:2]) / max_size)))
        a = a[::step, ::step, ...].astype(np.float64)
        low, high = np.percentile(a, (0.5, 99.5))
        scaled = np.clip((a - low) / (high - low), 0, 1) if high > low else np.zeros_like(a)
        buffer = io.BytesIO()
        iio.imwrite(buffer, (scaled * 255).astype(np.uint8), extension=".png")
        return Image(data=buffer.getvalue(), format="png")

    return mcp


def create_http_app() -> Any:
    """Create the hardened Streamable HTTP app for this server."""
    return create_streamable_http_app(create_server())


def main() -> None:
    create_server().run()


if __name__ == "__main__":
    main()
