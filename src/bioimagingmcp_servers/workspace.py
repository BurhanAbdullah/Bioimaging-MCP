"""Find the scientific files in a folder and say which tools can read them."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from mcp.server.mcpserver import MCPServer

from bioimagingmcp.http import create_streamable_http_app
from bioimagingmcp.path_policy import allowed_roots
from bioimagingmcp_servers._common import ScienceServer

# suffix: (kind, server id, first tools to try)
FILE_KINDS: dict[str, tuple[str, str, list[str]]] = {
    ".tif": ("image", "bioimage", ["inspect_image", "preview_image"]),
    ".tiff": ("image", "bioimage", ["inspect_image", "preview_image"]),
    ".fasta": ("sequences", "sequence", ["sequence_stats"]),
    ".fa": ("sequences", "sequence", ["sequence_stats"]),
    ".faa": ("protein sequences", "sequence", ["sequence_stats"]),
    ".fastq": ("sequencing reads", "sequence", ["sequence_stats"]),
    ".fq": ("sequencing reads", "sequence", ["sequence_stats"]),
    ".sam": ("alignments", "genomics", ["alignment_stats"]),
    ".bam": ("alignments", "genomics", ["alignment_stats"]),
    ".vcf": ("variants", "genomics", ["variant_summary"]),
    ".bed": ("genomic features", "genomics", ["feature_summary"]),
    ".gff": ("genomic features", "genomics", ["feature_summary"]),
    ".gff3": ("genomic features", "genomics", ["feature_summary"]),
    ".gtf": ("genomic features", "genomics", ["feature_summary"]),
    ".pdb": ("structure", "structure", ["structure_summary"]),
    ".cif": ("structure", "structure", ["structure_summary"]),
    ".h5ad": ("single-cell data", "singlecell", ["anndata_summary"]),
    ".xtc": ("trajectory", "gromacs", ["gromacs_check"]),
    ".trr": ("trajectory", "gromacs", ["gromacs_check"]),
    ".hmm": ("profile", "hmmer", ["hmmer_search"]),
    ".cppipe": ("CellProfiler pipeline", "cellprofiler", ["cellprofiler_run"]),
    ".groovy": ("QuPath script", "qupath", ["qupath_script"]),
    ".nf": ("Nextflow pipeline", "nextflow", ["nextflow_run"]),
    ".smk": ("Snakemake workflow", "snakemake", ["snakemake_run"]),
}


def classify(path: Path) -> tuple[str, str, list[str]] | None:
    name = path.name.lower()
    if name == "snakefile":
        return FILE_KINDS[".smk"]
    if name.endswith(".gz"):
        name = name[:-3]
    return FILE_KINDS.get(Path(name).suffix)


def _inside_roots(path: Path) -> bool:
    return any(path == root or root in path.parents for root in allowed_roots())


def scan(path: str, max_files: int = 200) -> dict[str, Any]:
    if not 1 <= max_files <= 2000:
        raise ValueError("max_files must be 1..2000")
    folder = Path(path).expanduser().resolve()
    if not folder.is_dir():
        raise FileNotFoundError(f"Not a folder: {path}")
    if not _inside_roots(folder):
        raise PermissionError(f"Folder is outside configured BioImagingMCP allowed roots: {folder}")
    files: list[dict[str, Any]] = []
    visited, truncated = 0, False
    for current, dirs, names in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        for name in sorted(names):
            visited += 1
            if visited > 20_000 or len(files) >= max_files:
                truncated = True
                break
            found = Path(current) / name
            kind = classify(found)
            if name.startswith(".") or kind is None or found.is_symlink():
                continue
            files.append({"path": str(found), "kind": kind[0], "server": kind[1],
                          "tools": kind[2], "bytes": found.stat().st_size})
        if truncated:
            break
    counts: dict[str, int] = {}
    for item in files:
        counts[item["kind"]] = counts.get(item["kind"], 0) + 1
    return {"folder": str(folder), "counts": counts, "files": files, "truncated": truncated}


def create_server() -> MCPServer:
    mcp = ScienceServer("BioImagingMCP-Workspace")

    @mcp.tool()
    def scan_folder(path: str = ".", max_files: int = 200) -> dict[str, Any]:
        """List the scientific files in a folder and the tools that read them. Start here."""
        return scan(path, max_files)

    return mcp


def create_http_app() -> Any:
    return create_streamable_http_app(create_server())


def main() -> None:
    create_server().run()


if __name__ == "__main__":
    main()
