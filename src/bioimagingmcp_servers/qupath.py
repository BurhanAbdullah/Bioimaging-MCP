"""BioImagingMCP QuPath bridge: run Groovy scripts headless."""
from __future__ import annotations

from typing import Any

from mcp.server.mcpserver import MCPServer

from bioimagingmcp.http import create_streamable_http_app
from bioimagingmcp_servers._common import ScienceServer
from bioimagingmcp_servers._common import require_file
from bioimagingmcp_servers._external import find_program, require_code_execution, require_program, run_program

_SETTING = "BIOIMAGINGMCP_QUPATH_EXECUTABLE"


def create_server() -> MCPServer:
    mcp = ScienceServer("BioImagingMCP-QuPath")

    @mcp.tool()
    def qupath_status() -> dict[str, Any]:
        """Report the QuPath executable."""
        return {"executable": find_program(_SETTING, "QuPath", "qupath")}

    @mcp.tool()
    def qupath_script(script_path: str, image_path: str = "", timeout_seconds: int = 3600) -> dict[str, Any]:
        """Run a .groovy script in headless QuPath, optionally on one image."""
        require_code_execution()
        script = require_file(script_path)
        if script.suffix != ".groovy":
            raise ValueError("script_path must be a .groovy file")
        command = [require_program(_SETTING, "QuPath", "qupath"), "script"]
        if image_path:
            command += ["--image", str(require_file(image_path))]
        return run_program([*command, str(script)], timeout=timeout_seconds, check=False)

    return mcp


def create_http_app() -> Any:
    return create_streamable_http_app(create_server())


def main() -> None:
    create_server().run()


if __name__ == "__main__":
    main()
