"""BioImagingMCP Nextflow bridge: run local workflows."""
from __future__ import annotations

from typing import Any

from mcp.server.mcpserver import MCPServer

from bioimagingmcp.http import create_streamable_http_app
from bioimagingmcp_servers._common import ScienceServer
from bioimagingmcp_servers._common import require_file
from bioimagingmcp_servers._external import find_program, require_code_execution, require_directory, require_program, run_program

_SETTING = "BIOIMAGINGMCP_NEXTFLOW_EXECUTABLE"


def create_server() -> MCPServer:
    mcp = ScienceServer("BioImagingMCP-Nextflow")

    @mcp.tool()
    def nextflow_status() -> dict[str, Any]:
        """Report the Nextflow executable."""
        return {"executable": find_program(_SETTING, "nextflow")}

    @mcp.tool()
    def nextflow_run(script_path: str, workdir: str, timeout_seconds: int = 3600) -> dict[str, Any]:
        """Run a local .nf script; task files are written under workdir."""
        require_code_execution()
        script, directory = require_file(script_path), require_directory(workdir)
        if script.suffix != ".nf":
            raise ValueError("script_path must be a .nf file")
        return run_program([require_program(_SETTING, "nextflow"), "run", str(script), "-ansi-log", "false"],
                           cwd=directory, timeout=timeout_seconds, check=False)

    return mcp


def create_http_app() -> Any:
    return create_streamable_http_app(create_server())


def main() -> None:
    create_server().run()


if __name__ == "__main__":
    main()
