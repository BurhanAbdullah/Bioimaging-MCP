"""BioImagingMCP Snakemake bridge: dry-run and run workflows."""
from __future__ import annotations

import importlib.util
import sys
from typing import Any

from mcp.server.mcpserver import MCPServer

from bioimagingmcp.http import create_streamable_http_app
from bioimagingmcp_servers._common import ScienceServer
from bioimagingmcp_servers._common import require_file
from bioimagingmcp_servers._external import require_code_execution, require_directory, run_program

def create_server() -> MCPServer:
    mcp = ScienceServer("BioImagingMCP-Snakemake")

    @mcp.tool()
    def snakemake_status() -> dict[str, Any]:
        """Report whether Snakemake is installed."""
        return {"installed": importlib.util.find_spec("snakemake") is not None}

    @mcp.tool()
    def snakemake_run(snakefile: str, workdir: str, dry_run: bool = True, cores: int = 1,
                      timeout_seconds: int = 3600) -> dict[str, Any]:
        """Dry-run (default) or run a Snakefile. Snakefiles execute code even in a dry run."""
        require_code_execution()
        if not 1 <= cores <= 256:
            raise ValueError("cores must be 1..256")
        if importlib.util.find_spec("snakemake") is None:
            raise RuntimeError("Snakemake is not installed. Install the snakemake extra")
        command = [sys.executable, "-m", "snakemake", "--snakefile", str(require_file(snakefile)),
                   "--directory", str(require_directory(workdir)), "--cores", str(cores), "--nocolor"]
        if dry_run:
            command.append("--dry-run")
        return run_program(command, timeout=timeout_seconds, check=False)

    return mcp


def create_http_app() -> Any:
    return create_streamable_http_app(create_server())


def main() -> None:
    create_server().run()


if __name__ == "__main__":
    main()
