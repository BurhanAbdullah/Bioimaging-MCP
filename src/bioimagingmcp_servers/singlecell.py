"""BioImagingMCP single-cell server: AnnData (.h5ad) inspection."""
from __future__ import annotations

from typing import Any

from mcp.server.mcpserver import MCPServer

from bioimagingmcp.http import create_streamable_http_app
from bioimagingmcp_servers._common import ScienceServer
from bioimagingmcp_servers._common import optional, positive_env, require_file


def _open(path: str) -> Any:
    source = require_file(path)
    if source.suffix.lower() != ".h5ad":
        raise ValueError("path must be a .h5ad file")
    return optional("anndata", "singlecell").read_h5ad(source, backed="r")


def create_server() -> MCPServer:
    mcp = ScienceServer("BioImagingMCP-SingleCell")

    @mcp.tool()
    def anndata_summary(path: str) -> dict[str, Any]:
        """Cell and gene counts plus annotation column names."""
        data = _open(path)
        try:
            return {
                "cells": int(data.n_obs),
                "genes": int(data.n_vars),
                "obs_columns": list(map(str, data.obs.columns))[:200],
                "var_columns": list(map(str, data.var.columns))[:200],
                "layers": list(data.layers.keys()),
                "embeddings": list(data.obsm.keys()),
            }
        finally:
            data.file.close()

    @mcp.tool()
    def obs_value_counts(path: str, column: str, limit: int = 50) -> dict[str, Any]:
        """Count cells per value of one annotation column, for example cell type."""
        if not 1 <= limit <= 500:
            raise ValueError("limit must be 1..500")
        data = _open(path)
        try:
            if column not in data.obs.columns:
                raise ValueError(f"Column {column!r} not found")
            counts = data.obs[column].value_counts(dropna=False)
            return {"column": column, "distinct": int(len(counts)),
                    "counts": {str(k): int(v) for k, v in counts.head(limit).items()}}
        finally:
            data.file.close()

    @mcp.tool()
    def qc_metrics(path: str, chunk_size: int = 2000) -> dict[str, Any]:
        """Median genes and total counts per cell, computed from X in chunks."""
        if not 1 <= chunk_size <= 100_000:
            raise ValueError("chunk_size must be 1..100000")
        np = optional("numpy", "singlecell")
        data = _open(path)
        try:
            if data.n_obs == 0:
                raise ValueError("File has no cells")
            if data.n_obs > positive_env("BIOIMAGINGMCP_MAX_CELLS", 1_000_000):
                raise ValueError("File exceeds BIOIMAGINGMCP_MAX_CELLS")
            genes, totals = [], []
            for start in range(0, data.n_obs, chunk_size):
                block = data.X[start:start + chunk_size]
                block = block.toarray() if hasattr(block, "toarray") else np.asarray(block)
                genes.append((block > 0).sum(axis=1))
                totals.append(block.sum(axis=1, dtype=np.float64))
            return {
                "cells": int(data.n_obs),
                "median_genes_per_cell": float(np.median(np.concatenate(genes))),
                "median_total_per_cell": float(np.median(np.concatenate(totals))),
                "note": "Computed from X as stored; values are counts only if X holds raw counts.",
            }
        finally:
            data.file.close()

    return mcp


def create_http_app() -> Any:
    return create_streamable_http_app(create_server())


def main() -> None:
    create_server().run()


if __name__ == "__main__":
    main()
