"""BioImagingMCP PyMOL bridge: headless structure rendering with a fixed script."""
from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any

from mcp.server.mcpserver import Image, MCPServer

from bioimagingmcp.http import create_streamable_http_app
from bioimagingmcp_servers._common import ScienceServer
from bioimagingmcp_servers._common import require_file
from bioimagingmcp_servers._external import find_program, require_program, run_program

_SETTING = "BIOIMAGINGMCP_PYMOL_EXECUTABLE"


def create_server() -> MCPServer:
    mcp = ScienceServer("BioImagingMCP-PyMOL")

    @mcp.tool()
    def pymol_status() -> dict[str, Any]:
        """Report the PyMOL executable."""
        return {"executable": find_program(_SETTING, "pymol")}

    @mcp.tool(structured_output=False)
    def render_structure(path: str, style: str = "cartoon", width: int = 800, height: int = 600) -> Image:
        """Render a PDB or mmCIF file to a PNG image (cartoon, sticks, spheres or surface)."""
        source = require_file(path)
        if source.suffix.lower() not in {".pdb", ".cif", ".mmcif"}:
            raise ValueError("path must be a .pdb, .cif or .mmcif file")
        if style not in {"cartoon", "sticks", "spheres", "surface"}:
            raise ValueError("style must be cartoon, sticks, spheres or surface")
        if not (100 <= width <= 2400 and 100 <= height <= 2400):
            raise ValueError("width and height must be 100..2400")
        binary = require_program(_SETTING, "pymol")
        with tempfile.TemporaryDirectory() as tmp:
            out, script = Path(tmp) / "view.png", Path(tmp) / "render.py"
            script.write_text(
                "from pymol import cmd\n"
                f"cmd.load({str(source)!r}, 'molecule')\n"
                "cmd.hide('everything')\n"
                f"cmd.show({style!r}, 'all')\n"
                "cmd.spectrum('count', 'rainbow')\n"
                "cmd.orient()\n"
                f"cmd.png({str(out)!r}, {width}, {height}, ray=1)\n"
            )
            run_program([binary, "-cqk", "-r", str(script)], timeout=600)
            if not out.is_file():
                raise RuntimeError("PyMOL did not produce an image")
            return Image(data=out.read_bytes(), format="png")

    return mcp


def create_http_app() -> Any:
    return create_streamable_http_app(create_server())


def main() -> None:
    create_server().run()


if __name__ == "__main__":
    main()
