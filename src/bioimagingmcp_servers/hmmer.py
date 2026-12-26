"""BioImagingMCP HMMER bridge: profile and sequence homology searches."""
from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any

from mcp.server.mcpserver import MCPServer

from bioimagingmcp.http import create_streamable_http_app
from bioimagingmcp_servers._common import ScienceServer
from bioimagingmcp_servers._common import require_file
from bioimagingmcp_servers._external import find_program, require_program, run_program

def create_server() -> MCPServer:
    mcp = ScienceServer("BioImagingMCP-HMMER")

    @mcp.tool()
    def hmmer_status() -> dict[str, Any]:
        """Report which HMMER programs are available."""
        return {name: find_program("BIOIMAGINGMCP_HMMER_" + name.upper(), name) for name in ("hmmsearch", "phmmer")}

    @mcp.tool()
    def hmmer_search(query_path: str, database_path: str, evalue: float = 10.0,
                     timeout_seconds: int = 600) -> dict[str, Any]:
        """Search a protein FASTA database with a .hmm profile (hmmsearch) or a FASTA query (phmmer)."""
        if not 0 < evalue <= 1000:
            raise ValueError("evalue must be in (0, 1000]")
        query, database = require_file(query_path), require_file(database_path)
        name = "hmmsearch" if query.suffix.lower() == ".hmm" else "phmmer"
        binary = require_program("BIOIMAGINGMCP_HMMER_" + name.upper(), name)
        with tempfile.TemporaryDirectory() as tmp:
            table = Path(tmp) / "hits.tbl"
            run_program([binary, "--tblout", str(table), "-o", str(Path(tmp) / "log.txt"), "-E", str(evalue),
                         str(query), str(database)], timeout=timeout_seconds)
            hits, truncated = [], False
            with table.open(encoding="utf-8", errors="replace") as handle:
                for line in handle:
                    if line.startswith("#"):
                        continue
                    if len(hits) >= 500:
                        truncated = True
                        break
                    f = line.split()
                    hits.append({"target": f[0], "query": f[2], "evalue": float(f[4]), "score": float(f[5])})
        return {"program": name, "hits": hits, "truncated": truncated}

    return mcp


def create_http_app() -> Any:
    return create_streamable_http_app(create_server())


def main() -> None:
    create_server().run()


if __name__ == "__main__":
    main()
