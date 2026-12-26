"""BioImagingMCP CellProfiler bridge: run saved pipelines headless."""
from __future__ import annotations

from typing import Any

from mcp.server.mcpserver import MCPServer

from bioimagingmcp.http import create_streamable_http_app
from bioimagingmcp_servers._common import ScienceServer
from bioimagingmcp_servers._common import require_file
from bioimagingmcp_servers._external import find_program, require_code_execution, require_directory, require_program, run_program

_SETTING = "BIOIMAGINGMCP_CELLPROFILER_EXECUTABLE"


def create_server() -> MCPServer:
    mcp = ScienceServer("BioImagingMCP-CellProfiler")

    @mcp.tool()
    def cellprofiler_status() -> dict[str, Any]:
        """Report the CellProfiler executable."""
        return {"executable": find_program(_SETTING, "cellprofiler", "CellProfiler")}

    @mcp.tool()
    def cellprofiler_run(pipeline_path: str, input_dir: str, output_dir: str,
                         timeout_seconds: int = 3600) -> dict[str, Any]:
        """Run a .cppipe or .cpproj pipeline over a folder of images."""
        require_code_execution()
        pipeline = require_file(pipeline_path)
        if pipeline.suffix.lower() not in {".cppipe", ".cpproj"}:
            raise ValueError("pipeline_path must be a .cppipe or .cpproj file")
        source, target = require_directory(input_dir), require_directory(output_dir)
        return run_program([require_program(_SETTING, "cellprofiler", "CellProfiler"), "-c", "-r",
                            "-p", str(pipeline), "-i", str(source), "-o", str(target)],
                           timeout=timeout_seconds, check=False)

    return mcp


def create_http_app() -> Any:
    return create_streamable_http_app(create_server())


def main() -> None:
    create_server().run()


if __name__ == "__main__":
    main()
