"""BioImagingMCP napari bridge: open an image in the napari viewer."""
from __future__ import annotations

import importlib.util
import subprocess
import sys
from typing import Any

from mcp.server.mcpserver import MCPServer

from bioimagingmcp.http import create_streamable_http_app
from bioimagingmcp_servers._common import ScienceServer
from bioimagingmcp_servers._common import require_file

def create_server() -> MCPServer:
    mcp = ScienceServer("BioImagingMCP-napari")

    @mcp.tool()
    def napari_status() -> dict[str, Any]:
        """Report whether napari is installed."""
        return {"installed": importlib.util.find_spec("napari") is not None}

    @mcp.tool()
    def napari_open(path: str) -> dict[str, Any]:
        """Open an image file in a new napari window on this computer (needs a desktop)."""
        source = require_file(path)
        if source.suffix.lower() not in {".tif", ".tiff", ".png", ".jpg", ".jpeg"}:
            raise ValueError("path must be a TIFF, PNG or JPEG image")
        if importlib.util.find_spec("napari") is None:
            raise RuntimeError("napari is not installed. Install the napari extra")
        process = subprocess.Popen([sys.executable, "-m", "napari", str(source)], stdin=subprocess.DEVNULL,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return {"opened": str(source), "process_id": process.pid}

    return mcp


def create_http_app() -> Any:
    return create_streamable_http_app(create_server())


def main() -> None:
    create_server().run()


if __name__ == "__main__":
    main()
