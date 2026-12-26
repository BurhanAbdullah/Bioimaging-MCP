"""BioImagingMCP Cellpose server: deep-learning cell and nucleus segmentation."""
from __future__ import annotations

import importlib.util
from typing import Any

from mcp.server.mcpserver import MCPServer

from bioimagingmcp.http import create_streamable_http_app
from bioimagingmcp_servers._common import ScienceServer
from bioimagingmcp_servers._common import optional, positive_env, require_file
from bioimagingmcp_servers._external import new_output

def create_server() -> MCPServer:
    mcp = ScienceServer("BioImagingMCP-Cellpose")

    @mcp.tool()
    def cellpose_status() -> dict[str, Any]:
        """Report whether Cellpose is installed."""
        return {"installed": importlib.util.find_spec("cellpose") is not None}

    @mcp.tool()
    def cellpose_segment(image_path: str, mask_path: str, diameter: float = 0.0, gpu: bool = False) -> dict[str, Any]:
        """Segment a 2D TIFF and save a new label mask. The first run downloads model weights."""
        if diameter < 0:
            raise ValueError("diameter must be 0 (automatic) or positive")
        source, target = require_file(image_path), new_output(mask_path)
        if target.suffix.lower() not in {".tif", ".tiff"}:
            raise ValueError("mask_path must end in .tif or .tiff")
        tifffile = optional("tifffile", "bioimage")
        models = optional("cellpose.models", "cellpose")
        np = optional("numpy", "bioimage")
        with tifffile.TiffFile(source) as handle:
            shape = handle.series[0].shape
        limit = positive_env("BIOIMAGINGMCP_MAX_IMAGE_ELEMENTS", 100_000_000)
        if len(shape) not in (2, 3) or int(np.prod(shape)) > limit:
            raise ValueError("Image must be 2D (or 2D with channels) and within the element limit")
        model = models.CellposeModel(gpu=gpu)
        masks = np.asarray(model.eval(tifffile.imread(source), diameter=diameter or None)[0])
        with target.open("xb") as out:
            tifffile.imwrite(out, masks.astype(np.uint32))
        areas = np.bincount(masks.ravel())[1:]
        areas = areas[areas > 0]
        return {"mask_path": str(target), "object_count": int(areas.size),
                "median_area_pixels": float(np.median(areas)) if areas.size else None}

    return mcp


def create_http_app() -> Any:
    return create_streamable_http_app(create_server())


def main() -> None:
    create_server().run()


if __name__ == "__main__":
    main()
