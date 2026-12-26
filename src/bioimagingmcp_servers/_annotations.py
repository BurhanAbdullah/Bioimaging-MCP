"""Client safety hints for each tool."""
from __future__ import annotations

_RUNS_CODE = {"run_macro", "snakemake_run", "nextflow_run", "qupath_script", "cellprofiler_run"}
_WRITES = {"cellpose_segment", "napari_open"}
_NETWORK = {"uniprot_search", "uniprot_entry", "pdb_entry", "ncbi_search", "ncbi_summary"}


def annotation_for(name: str) -> dict[str, bool]:
    runs_code = name in _RUNS_CODE
    return {
        "read_only_hint": not runs_code and name not in _WRITES,
        "destructive_hint": runs_code,
        "open_world_hint": runs_code or name in _NETWORK,
    }
