"""BioImagingMCP public database lookups: UniProt, RCSB PDB and NCBI (opt-in network)."""
from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from mcp.server.mcpserver import MCPServer

from bioimagingmcp.config import apply_saved_config
from bioimagingmcp.http import create_streamable_http_app
from bioimagingmcp_servers._common import ScienceServer

_HOSTS = ("rest.uniprot.org", "data.rcsb.org", "eutils.ncbi.nlm.nih.gov")
_MAX_BYTES = 8 * 1024**2
_NCBI_DBS = {"pubmed", "gene", "protein", "nuccore", "taxonomy", "clinvar", "sra"}


def _check_url(url: str) -> None:
    parts = urllib.parse.urlsplit(url)
    if parts.scheme != "https" or parts.hostname not in _HOSTS:
        raise ValueError("Only the listed scientific databases may be contacted")


class _SameHostRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> Any:
        _check_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _get_json(url: str) -> Any:
    apply_saved_config()
    if os.getenv("BIOIMAGINGMCP_ALLOW_NETWORK") != "1":
        raise PermissionError("Set BIOIMAGINGMCP_ALLOW_NETWORK=1 to allow database lookups")
    _check_url(url)
    request = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "BioImagingMCP"})
    try:
        with urllib.request.build_opener(_SameHostRedirect).open(request, timeout=30) as response:
            body = response.read(_MAX_BYTES + 1)
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"Database returned HTTP {exc.code}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Database request failed: {exc.reason}") from exc
    if len(body) > _MAX_BYTES:
        raise RuntimeError("Database response is too large")
    return json.loads(body)


def _ncbi(endpoint: str, database: str, **params: Any) -> Any:
    if database not in _NCBI_DBS:
        raise ValueError(f"database must be one of {', '.join(sorted(_NCBI_DBS))}")
    query = {"db": database, "retmode": "json", "tool": "BioImagingMCP", **params}
    if os.getenv("NCBI_API_KEY"):
        query["api_key"] = os.environ["NCBI_API_KEY"]
    url = f"https://eutils.ncbi.nlm.nih.gov/entrez/eutils/{endpoint}.fcgi?" + urllib.parse.urlencode(query)
    return _get_json(url)


def _uniprot_record(item: dict[str, Any]) -> dict[str, Any]:
    description = item.get("proteinDescription", {})
    name = description.get("recommendedName") or (description.get("submissionNames") or [{}])[0]
    return {
        "accession": item.get("primaryAccession"),
        "protein": name.get("fullName", {}).get("value"),
        "genes": [g["geneName"]["value"] for g in item.get("genes", []) if "geneName" in g],
        "organism": item.get("organism", {}).get("scientificName"),
        "length": item.get("sequence", {}).get("length"),
    }


def create_server() -> MCPServer:
    mcp = ScienceServer("BioImagingMCP-Databases")

    @mcp.tool()
    def uniprot_search(query: str, limit: int = 10) -> dict[str, Any]:
        """Search UniProtKB proteins."""
        if not query.strip() or not 1 <= limit <= 50:
            raise ValueError("query is required and limit must be 1..50")
        params = urllib.parse.urlencode({"query": query, "size": limit, "format": "json"})
        data = _get_json(f"https://rest.uniprot.org/uniprotkb/search?{params}")
        return {"results": [_uniprot_record(item) for item in data.get("results", [])]}

    @mcp.tool()
    def uniprot_entry(accession: str) -> dict[str, Any]:
        """One UniProtKB entry with its sequence."""
        if not re.fullmatch(r"[A-Z0-9]{6,10}(-\d+)?", accession):
            raise ValueError("Invalid UniProt accession")
        item = _get_json(f"https://rest.uniprot.org/uniprotkb/{accession}.json")
        return {**_uniprot_record(item), "sequence": item.get("sequence", {}).get("value")}

    @mcp.tool()
    def pdb_entry(pdb_id: str) -> dict[str, Any]:
        """Title, method and resolution of one PDB entry."""
        if not re.fullmatch(r"[0-9][A-Za-z0-9]{3}", pdb_id):
            raise ValueError("Invalid PDB identifier")
        data = _get_json(f"https://data.rcsb.org/rest/v1/core/entry/{pdb_id.upper()}")
        return {
            "pdb_id": pdb_id.upper(),
            "title": data.get("struct", {}).get("title"),
            "methods": [e.get("method") for e in data.get("exptl", [])],
            "resolution_angstrom": data.get("rcsb_entry_info", {}).get("resolution_combined"),
        }

    @mcp.tool()
    def ncbi_search(database: str, term: str, limit: int = 10) -> dict[str, Any]:
        """Find record IDs in PubMed, Gene, Protein, Nucleotide, Taxonomy, ClinVar or SRA."""
        if not term.strip() or not 1 <= limit <= 100:
            raise ValueError("term is required and limit must be 1..100")
        result = _ncbi("esearch", database, term=term, retmax=limit).get("esearchresult", {})
        return {"count": int(result.get("count", 0)), "ids": result.get("idlist", [])}

    @mcp.tool()
    def ncbi_summary(database: str, ids: list[str]) -> dict[str, Any]:
        """Short records for up to 20 NCBI IDs."""
        if not 1 <= len(ids) <= 20 or not all(item.isdigit() for item in ids):
            raise ValueError("ids must be 1..20 numeric identifiers")
        result = _ncbi("esummary", database, id=",".join(ids)).get("result", {})
        return {"records": [result[item] for item in ids if item in result]}

    return mcp


def create_http_app() -> Any:
    return create_streamable_http_app(create_server())


def main() -> None:
    create_server().run()


if __name__ == "__main__":
    main()
