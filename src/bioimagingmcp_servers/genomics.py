"""BioImagingMCP genomics server: SAM/BAM, VCF and BED/GFF summaries."""
from __future__ import annotations

from collections import Counter
from typing import Any

from mcp.server.mcpserver import MCPServer

from bioimagingmcp.http import create_streamable_http_app
from bioimagingmcp_servers._common import ScienceServer
from bioimagingmcp_servers._common import max_records, open_text, optional, require_file


def create_server() -> MCPServer:
    mcp = ScienceServer("BioImagingMCP-Genomics")

    @mcp.tool()
    def alignment_stats(path: str) -> dict[str, Any]:
        """Flag counts and mean mapping quality for a SAM or BAM file (needs pysam)."""
        source = require_file(path)
        if source.suffix.lower() not in {".sam", ".bam"}:
            raise ValueError("path must be a .sam or .bam file")
        pysam = optional("pysam", "genomics")
        counts: Counter[str] = Counter()
        mapq_total = 0
        mode = "rb" if source.suffix.lower() == ".bam" else "r"
        with pysam.AlignmentFile(str(source), mode, check_sq=False) as handle:
            for read in handle.fetch(until_eof=True):
                counts["records"] += 1
                if counts["records"] > max_records():
                    raise ValueError("File exceeds BIOIMAGINGMCP_MAX_RECORDS")
                if read.is_secondary:
                    counts["secondary"] += 1
                elif read.is_supplementary:
                    counts["supplementary"] += 1
                else:
                    counts["primary"] += 1
                    counts["duplicates"] += read.is_duplicate
                    counts["paired"] += read.is_paired
                    if not read.is_unmapped:
                        counts["mapped"] += 1
                        mapq_total += read.mapping_quality
        keys = ("records", "primary", "secondary", "supplementary", "mapped", "paired", "duplicates")
        result: dict[str, Any] = {key: int(counts[key]) for key in keys}
        result["mean_mapq"] = mapq_total / counts["mapped"] if counts["mapped"] else None
        return result

    @mcp.tool()
    def variant_summary(path: str) -> dict[str, Any]:
        """Count variant types, PASS records and Ts/Tv in a VCF file (plain or .gz)."""
        counts: Counter[str] = Counter()
        chromosomes: Counter[str] = Counter()
        transitions = {("A", "G"), ("G", "A"), ("C", "T"), ("T", "C")}
        with open_text(require_file(path)) as handle:
            for line in handle:
                if line.startswith("#") or not line.strip():
                    continue
                fields = line.rstrip("\r\n").split("\t")
                if len(fields) < 8:
                    raise ValueError("Malformed VCF record: fewer than 8 columns")
                counts["records"] += 1
                if counts["records"] > max_records():
                    raise ValueError("File exceeds BIOIMAGINGMCP_MAX_RECORDS")
                chromosomes[fields[0]] += 1
                counts["pass"] += fields[6] == "PASS"
                ref = fields[3].upper()
                for alt in fields[4].upper().split(","):
                    if alt in {".", "*"}:
                        continue
                    if alt.startswith("<") or "[" in alt or "]" in alt:
                        counts["symbolic"] += 1
                    elif len(ref) == len(alt) == 1:
                        counts["snv"] += 1
                        counts["ts" if (ref, alt) in transitions else "tv"] += 1
                    elif len(ref) == len(alt):
                        counts["mnv"] += 1
                    else:
                        counts["indel"] += 1
        keys = ("records", "pass", "snv", "mnv", "indel", "symbolic")
        result: dict[str, Any] = {key: int(counts[key]) for key in keys}
        result["ts_tv_ratio"] = counts["ts"] / counts["tv"] if counts["tv"] else None
        result["records_per_chromosome"] = dict(chromosomes.most_common(100))
        return result

    @mcp.tool()
    def feature_summary(path: str) -> dict[str, Any]:
        """Count features and total span in a BED or GFF/GTF file (plain or .gz)."""
        source = require_file(path)
        name = source.name.lower().removesuffix(".gz")
        if name.endswith(".bed"):
            is_bed = True
        elif name.endswith((".gff", ".gff3", ".gtf")):
            is_bed = False
        else:
            raise ValueError("path must be a .bed, .gff, .gff3 or .gtf file")
        types: Counter[str] = Counter()
        total = span = 0
        with open_text(source) as handle:
            for line in handle:
                if line.startswith("##FASTA"):
                    break
                if not line.strip() or line.startswith(("#", "track", "browser")):
                    continue
                fields = line.rstrip("\r\n").split("\t")
                if len(fields) < (3 if is_bed else 9):
                    raise ValueError("Malformed feature line: too few columns")
                if is_bed:
                    start, end, kind = int(fields[1]), int(fields[2]), "interval"
                else:
                    start, end, kind = int(fields[3]) - 1, int(fields[4]), fields[2]
                if start < 0 or end < start:
                    raise ValueError("Malformed feature line: invalid coordinates")
                total += 1
                if total > max_records():
                    raise ValueError("File exceeds BIOIMAGINGMCP_MAX_RECORDS")
                span += end - start
                types[kind] += 1
        return {"features": total, "summed_length": span, "types": dict(types.most_common(50))}

    return mcp


def create_http_app() -> Any:
    return create_streamable_http_app(create_server())


def main() -> None:
    create_server().run()


if __name__ == "__main__":
    main()
