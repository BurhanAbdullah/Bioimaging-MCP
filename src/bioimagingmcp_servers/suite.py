"""One MCP server exposing every BioImagingMCP tool, with resources and prompts.

The LLM gateway is left out because it needs its own credentials.
"""
from __future__ import annotations

import importlib
import json
import os

from mcp.server.mcpserver import MCPServer
from bioimagingmcp_servers._common import ScienceServer
from mcp.types import ToolAnnotations

from bioimagingmcp.config import apply_saved_config
from bioimagingmcp.registry import load_registry
from bioimagingmcp_servers._annotations import annotation_for

FAMILIES = (
    "bioimage", "imagej", "cellpose", "cellprofiler", "qupath", "napari",
    "sequence", "genomics", "blast", "hmmer", "singlecell",
    "structure", "pymol", "gromacs", "chemistry", "databases", "snakemake", "nextflow",
)
_IMAGE_TOOLS = {"preview_image", "render_structure"}


def select_families(selected: str | None = None) -> list[str]:
    if not selected:
        return list(FAMILIES)
    names = [name.strip() for name in selected.split(",") if name.strip()]
    names = ["blast" if name == "blastplus" else name for name in names]
    unknown = sorted(set(names) - set(FAMILIES))
    if unknown or not names:
        raise ValueError(f"Unknown server families: {', '.join(unknown) or selected}")
    return names


def family_tools(family: str) -> list:
    """The tools one server registers."""
    module = importlib.import_module(f"bioimagingmcp_servers.{family}")
    return module.create_server()._tool_manager.list_tools()


def create_server(families: str | None = None) -> MCPServer:
    mcp = ScienceServer("BioImagingMCP", instructions=(
        "Local tools for bioimaging, bioinformatics, structural biology and chemistry. "
        "File paths are on the server's computer. Report measured values as returned."
    ))
    seen: set[str] = set()
    for family in ("workspace", *select_families(families)):
        for tool in family_tools(family):
            if tool.name in seen:
                raise RuntimeError(f"Duplicate tool name: {tool.name}")
            seen.add(tool.name)
            mcp.add_tool(tool.fn, name=tool.name, description=tool.description,
                         annotations=ToolAnnotations(**annotation_for(tool.name)),
                         structured_output=False if tool.name in _IMAGE_TOOLS else None)

    @mcp.resource("bioimagingmcp://registry", mime_type="application/json")
    def registry() -> str:
        """Every BioImagingMCP server, its status and its tools."""
        return json.dumps(load_registry(), indent=2)

    @mcp.prompt()
    def image_quality_check(path: str) -> str:
        """Inspect a microscopy image before analysis."""
        return (f"Check the image at {path}. Use inspect_image, intensity_summary and preview_image. "
                "Report shape, bit depth, saturation and anything that would bias measurement.")

    @mcp.prompt()
    def variant_review(path: str) -> str:
        """Summarize a VCF file."""
        return (f"Use variant_summary on {path}. Report counts, PASS fraction and Ts/Tv, "
                "and say which of these look unusual and why.")

    @mcp.prompt()
    def sequencing_qc(path: str) -> str:
        """Quality check a FASTQ file."""
        return f"Use sequence_stats on {path} with file_format fastq and judge read length, GC and Q30."

    @mcp.prompt()
    def single_cell_overview(path: str) -> str:
        """Describe an AnnData file."""
        return (f"Use anndata_summary and qc_metrics on {path}. Then count the most informative "
                "annotation columns with obs_value_counts.")

    @mcp.prompt()
    def structure_overview(path: str) -> str:
        """Describe a protein structure."""
        return f"Use structure_summary, chain_sequences and render_structure on {path} and describe it."

    return mcp


def main(transport: str = "stdio", families: str | None = None, host: str = "127.0.0.1", port: int = 8000) -> None:
    apply_saved_config()
    server = create_server(families)
    if transport == "stdio":
        server.run()
        return
    import uvicorn

    from bioimagingmcp.http import create_streamable_http_app

    local = host in {"127.0.0.1", "localhost", "::1"}
    configured = os.getenv("BIOIMAGINGMCP_HTTP_ALLOWED_HOSTS")
    if not local and not configured:
        raise SystemExit("Set BIOIMAGINGMCP_HTTP_ALLOWED_HOSTS before listening on a non-local address")
    allowed = None if configured else [f"127.0.0.1:{port}", f"localhost:{port}", f"[::1]:{port}"]
    uvicorn.run(create_streamable_http_app(server, allowed_hosts=allowed), host=host, port=port)


if __name__ == "__main__":
    main()
