"""BioImagingMCP GROMACS bridge: check structures and trajectories, compute RMSD."""
from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any

from mcp.server.mcpserver import MCPServer

from bioimagingmcp.http import create_streamable_http_app
from bioimagingmcp_servers._common import ScienceServer
from bioimagingmcp_servers._common import require_file
from bioimagingmcp_servers._external import find_program, require_program, run_program

_SETTING = "BIOIMAGINGMCP_GROMACS_EXECUTABLE"


def create_server() -> MCPServer:
    mcp = ScienceServer("BioImagingMCP-GROMACS")

    @mcp.tool()
    def gromacs_status() -> dict[str, Any]:
        """Report the GROMACS executable and version."""
        binary = find_program(_SETTING, "gmx", "gmx_mpi")
        if not binary:
            return {"executable": None, "version": None}
        text = run_program([binary, "--version"], timeout=60)["stdout"]
        version = next((line.split(":", 1)[1].strip() for line in text.splitlines()
                        if line.startswith("GROMACS version")), None)
        return {"executable": binary, "version": version}

    @mcp.tool()
    def gromacs_check(path: str, timeout_seconds: int = 300) -> dict[str, Any]:
        """Run `gmx check` on a trajectory, structure or .tpr file."""
        source = require_file(path)
        flag = "-s1" if source.suffix.lower() == ".tpr" else "-f"
        done = run_program([require_program(_SETTING, "gmx", "gmx_mpi"), "check", flag, str(source)],
                           timeout=timeout_seconds)
        return {"report": (done["stdout"] + done["stderr"])[-6000:]}

    @mcp.tool()
    def gromacs_rmsd(reference_path: str, trajectory_path: str, timeout_seconds: int = 600) -> dict[str, Any]:
        """Least-squares fitted RMSD (nm) of all atoms against a reference structure."""
        reference, trajectory = require_file(reference_path), require_file(trajectory_path)
        binary = require_program(_SETTING, "gmx", "gmx_mpi")
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "rmsd.xvg"
            run_program([binary, "rms", "-s", str(reference), "-f", str(trajectory), "-o", str(out), "-xvg", "none"],
                        stdin="0\n0\n", timeout=timeout_seconds)
            rows = [line.split() for line in out.read_text().splitlines() if line.strip()]
        return {"frames": len(rows), "time": [float(r[0]) for r in rows[:5000]],
                "rmsd_nm": [float(r[1]) for r in rows[:5000]], "truncated": len(rows) > 5000}

    return mcp


def create_http_app() -> Any:
    return create_streamable_http_app(create_server())


def main() -> None:
    create_server().run()


if __name__ == "__main__":
    main()
