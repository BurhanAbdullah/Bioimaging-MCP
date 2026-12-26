"""BioImagingMCP sequence server: FASTA/FASTQ and pairwise alignment (Biopython)."""
from __future__ import annotations

from typing import Any

from mcp.server.mcpserver import MCPServer

from bioimagingmcp.http import create_streamable_http_app
from bioimagingmcp_servers._common import ScienceServer
from bioimagingmcp_servers._common import max_records, open_text, optional, positive_env, require_file

_MAX_SEQUENCE = 1_000_000


def _clean(sequence: str) -> str:
    value = "".join(sequence.split()).upper()
    if not value or not value.isalpha():
        raise ValueError("sequence must contain letters only")
    if len(value) > _MAX_SEQUENCE:
        raise ValueError(f"sequence is longer than {_MAX_SEQUENCE} residues")
    return value


def create_server() -> MCPServer:
    mcp = ScienceServer("BioImagingMCP-Sequence")

    @mcp.tool()
    def sequence_stats(path: str, file_format: str = "fasta") -> dict[str, Any]:
        """Summarize a FASTA or FASTQ file (plain or .gz): counts, lengths, N50, GC."""
        if file_format not in {"fasta", "fastq"}:
            raise ValueError("file_format must be 'fasta' or 'fastq'")
        seqio = optional("Bio.SeqIO", "sequence")
        lengths: list[int] = []
        gc = acgt = q30 = bases_with_quality = 0
        with open_text(require_file(path)) as handle:
            for record in seqio.parse(handle, file_format):
                seq = str(record.seq).upper()
                lengths.append(len(seq))
                g_c = seq.count("G") + seq.count("C")
                gc += g_c
                acgt += g_c + seq.count("A") + seq.count("T") + seq.count("U")
                if file_format == "fastq":
                    qualities = record.letter_annotations["phred_quality"]
                    q30 += sum(q >= 30 for q in qualities)
                    bases_with_quality += len(qualities)
                if len(lengths) > max_records():
                    raise ValueError("File exceeds BIOIMAGINGMCP_MAX_RECORDS")
        if not lengths:
            raise ValueError("No sequence records found")
        total, running, n50 = sum(lengths), 0, 0
        for length in sorted(lengths, reverse=True):
            running += length
            if running * 2 >= total:
                n50 = length
                break
        result: dict[str, Any] = {
            "records": len(lengths),
            "total_length": total,
            "min_length": min(lengths),
            "max_length": max(lengths),
            "n50": n50,
            "gc_fraction": gc / acgt if acgt else None,
        }
        if file_format == "fastq":
            result["q30_fraction"] = q30 / bases_with_quality if bases_with_quality else None
        return result

    @mcp.tool()
    def reverse_complement(sequence: str) -> dict[str, str]:
        """Reverse complement a DNA sequence (IUPAC codes allowed)."""
        value = _clean(sequence)
        if set(value) - set("ACGTRYSWKMBDHVN"):
            raise ValueError("sequence must be DNA")
        seq = optional("Bio.Seq", "sequence")
        return {"reverse_complement": str(seq.Seq(value).reverse_complement())}

    @mcp.tool()
    def translate_sequence(sequence: str, frame: int = 0, table: int = 1) -> dict[str, Any]:
        """Translate DNA or RNA in forward frame 0, 1 or 2 with an NCBI codon table."""
        if frame not in (0, 1, 2):
            raise ValueError("frame must be 0, 1 or 2")
        seq = optional("Bio.Seq", "sequence")
        value = _clean(sequence)[frame:]
        value = value[: len(value) - len(value) % 3]
        if not value:
            raise ValueError("sequence is shorter than one codon")
        return {"protein": str(seq.Seq(value).translate(table=table)), "frame": frame, "table": table}

    @mcp.tool()
    def pairwise_align(query: str, target: str, mode: str = "global") -> dict[str, Any]:
        """Align two sequences (match 2, mismatch -1, gap open -10, extend -0.5)."""
        if mode not in {"global", "local"}:
            raise ValueError("mode must be 'global' or 'local'")
        query, target = _clean(query), _clean(target)
        if len(query) * len(target) > positive_env("BIOIMAGINGMCP_MAX_ALIGNMENT_CELLS", 25_000_000):
            raise ValueError("Sequences are too long to align; use BLAST+ for large searches")
        align = optional("Bio.Align", "sequence")
        aligner = align.PairwiseAligner()
        aligner.mode = mode
        aligner.match_score, aligner.mismatch_score = 2, -1
        aligner.open_gap_score, aligner.extend_gap_score = -10, -0.5
        score = float(aligner.score(target, query))
        if mode == "local" and score <= 0:
            return {"mode": mode, "score": 0.0, "aligned_target": "", "aligned_query": "", "identity": None}
        best = aligner.align(target, query)[0]
        aligned_target, aligned_query = best[0], best[1]
        matches = sum(a == b and a != "-" for a, b in zip(aligned_target, aligned_query))
        return {
            "mode": mode,
            "score": score,
            "aligned_target": aligned_target[:5000],
            "aligned_query": aligned_query[:5000],
            "identity": matches / len(aligned_target) if aligned_target else None,
        }

    return mcp


def create_http_app() -> Any:
    return create_streamable_http_app(create_server())


def main() -> None:
    create_server().run()


if __name__ == "__main__":
    main()
