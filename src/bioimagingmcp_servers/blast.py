"""BioImagingMCP BLAST+ bridge: local searches against local databases."""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from mcp.server.mcpserver import MCPServer

from bioimagingmcp.config import apply_saved_config
from bioimagingmcp.http import create_streamable_http_app
from bioimagingmcp_servers._common import ScienceServer
from bioimagingmcp.path_policy import allowed_roots, resolve_allowed_file
from bioimagingmcp_servers._common import require_file

_PROGRAMS = ("blastn", "blastp", "blastx", "tblastn", "tblastx")
_COLUMNS = ("qseqid", "sseqid", "pident", "length", "evalue", "bitscore", "qstart", "qend", "sstart", "send")


def _binary(program: str) -> str | None:
    folder = os.getenv("BIOIMAGINGMCP_BLAST_BIN")
    return shutil.which(program, path=folder) if folder else shutil.which(program)


def _database(prefix: str) -> str:
    """A database is a file prefix; require real database files inside allowed roots."""
    path = Path(prefix).expanduser()
    if any(char.isspace() for char in str(path)):
        raise ValueError("BLAST database paths must not contain spaces")
    parent = path.parent.resolve(strict=True)
    if not any(parent == root or root in parent.parents for root in allowed_roots()):
        raise PermissionError("Database is outside configured BioImagingMCP allowed roots")
    suffixes = ("nin", "pin", "nal", "pal")
    found = [parent / f"{path.name}.{suffix}" for suffix in suffixes if (parent / f"{path.name}.{suffix}").is_file()]
    if not found:
        raise FileNotFoundError(f"No BLAST database found at prefix: {prefix}")
    for item in found:
        resolve_allowed_file(str(item))
    return str(parent / path.name)


def create_server() -> MCPServer:
    mcp = ScienceServer("BioImagingMCP-BLAST")

    @mcp.tool()
    def blast_status() -> dict[str, Any]:
        """Report which BLAST+ programs are available."""
        return {"programs": {name: _binary(name) for name in _PROGRAMS}}

    @mcp.tool()
    def blast_search(program: str, query_path: str, database: str, evalue: float = 10.0,
                     max_hits: int = 25, timeout_seconds: int = 300) -> dict[str, Any]:
        """Search a local BLAST database with a FASTA query. No network access."""
        if program not in _PROGRAMS:
            raise ValueError(f"program must be one of {', '.join(_PROGRAMS)}")
        if not (0 < evalue <= 1000 and 1 <= max_hits <= 500 and 1 <= timeout_seconds <= 3600):
            raise ValueError("evalue 0..1000, max_hits 1..500, timeout_seconds 1..3600")
        binary = _binary(program)
        if not binary:
            raise RuntimeError("BLAST+ not found. Install it or set BIOIMAGINGMCP_BLAST_BIN")
        query, db = require_file(query_path), _database(database)
        env = {key: os.environ[key] for key in ("PATH", "HOME", "TMPDIR", "TEMP", "TMP", "SYSTEMROOT") if key in os.environ}
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "hits.tsv"
            command = [binary, "-query", str(query), "-db", db, "-evalue", str(evalue),
                       "-max_target_seqs", str(max_hits), "-outfmt", "6 " + " ".join(_COLUMNS), "-out", str(out)]
            try:
                done = subprocess.run(command, capture_output=True, text=True, timeout=timeout_seconds,
                                      check=False, env=env, cwd=tmp)
            except subprocess.TimeoutExpired as exc:
                raise RuntimeError(f"{program} timed out after {timeout_seconds} seconds") from exc
            if done.returncode != 0:
                raise RuntimeError(f"{program} failed: {done.stderr[-2000:]}")
            hits, truncated = [], False
            with out.open(encoding="utf-8") as handle:
                for line in handle:
                    if len(hits) >= 1000:
                        truncated = True
                        break
                    row: dict[str, Any] = dict(zip(_COLUMNS, line.rstrip("\n").split("\t")))
                    for key in ("pident", "evalue", "bitscore"):
                        row[key] = float(row[key])
                    for key in ("length", "qstart", "qend", "sstart", "send"):
                        row[key] = int(row[key])
                    hits.append(row)
        return {"program": program, "database": db, "hits": hits, "truncated": truncated}

    return mcp


def create_http_app() -> Any:
    return create_streamable_http_app(create_server())


def main() -> None:
    apply_saved_config()
    create_server().run()


if __name__ == "__main__":
    main()
