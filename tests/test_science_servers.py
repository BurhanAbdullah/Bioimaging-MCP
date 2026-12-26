"""Known-answer tests for the science servers, called through the MCP server API."""
import inspect
import shutil
import subprocess

import pytest

from bioimagingmcp_servers import blast, bioimage, chemistry, genomics, sequence, singlecell, structure


def call(module, tool, **arguments):
    """Invoke the registered tool function directly."""
    server = module.create_server()
    return inspect.unwrap(server._tool_manager.get_tool(tool).fn)(**arguments)


@pytest.fixture(autouse=True)
def _allow_tmp(monkeypatch, tmp_path):
    monkeypatch.setenv("BIOIMAGINGMCP_ALLOWED_PATHS", str(tmp_path))


def test_sequence_tools(tmp_path):
    pytest.importorskip("Bio")
    fasta = tmp_path / "a.fasta"
    fasta.write_text(">a\nGGCCGGCC\n>b\nATAT\n")
    stats = call(sequence, "sequence_stats", path=str(fasta))
    assert (stats["records"], stats["total_length"], stats["n50"]) == (2, 12, 8)
    assert stats["gc_fraction"] == pytest.approx(8 / 12)
    assert call(sequence, "reverse_complement", sequence="ATGC")["reverse_complement"] == "GCAT"
    assert call(sequence, "translate_sequence", sequence="ATGGCCTAA")["protein"] == "MA*"
    assert call(sequence, "pairwise_align", query="ACGT", target="ACGT")["identity"] == 1.0


def test_decoded_size_limit_applies_to_gzip(tmp_path, monkeypatch):
    import gzip

    path = tmp_path / "a.vcf.gz"
    with gzip.open(path, "wt") as handle:
        handle.write("#" * 100_000)
    monkeypatch.setenv("BIOIMAGINGMCP_MAX_DECODED_BYTES", "1000")
    with pytest.raises(ValueError, match="DECODED"):
        call(genomics, "variant_summary", path=str(path))


def test_genomics_tools(tmp_path):
    vcf = tmp_path / "a.vcf"
    vcf.write_text("##x\n#CHROM\n1\t10\t.\tA\tG\t50\tPASS\t.\n1\t20\t.\tA\tC,AT\t50\tq10\t.\n")
    summary = call(genomics, "variant_summary", path=str(vcf))
    assert (summary["snv"], summary["indel"], summary["pass"], summary["ts_tv_ratio"]) == (2, 1, 1, 1.0)
    bed = tmp_path / "a.bed"
    bed.write_text("chr1\t0\t10\nchr1\t20\t25\n")
    assert call(genomics, "feature_summary", path=str(bed))["summed_length"] == 15
    pytest.importorskip("pysam")
    sam = tmp_path / "a.sam"
    sam.write_text("@SQ\tSN:c\tLN:100\nr1\t0\tc\t1\t60\t4M\t*\t0\t0\tACGT\t*\nr2\t4\t*\t0\t0\t*\t*\t0\t0\tACGT\t*\n")
    stats = call(genomics, "alignment_stats", path=str(sam))
    assert (stats["records"], stats["mapped"], stats["mean_mapq"]) == (2, 1, 60.0)


def test_structure_tools(tmp_path):
    pytest.importorskip("Bio")
    pdb = tmp_path / "a.pdb"
    pdb.write_text(
        "ATOM      1  CA  ALA A   1       0.000   0.000   0.000  1.00  0.00           C\n"
        "ATOM      2  CA  GLY A   2       3.000   4.000   0.000  1.00  0.00           C\n"
    )
    assert call(structure, "structure_summary", path=str(pdb))["chains"] == [{"chain": "A", "residues": 2}]
    assert call(structure, "chain_sequences", path=str(pdb))["sequences"] == {"A": "AG"}
    distance = call(structure, "atom_distance", path=str(pdb), chain_a="A", residue_a=1, chain_b="A", residue_b=2)
    assert distance["distance_angstrom"] == pytest.approx(5.0)


def test_chemistry_tools():
    pytest.importorskip("rdkit")
    ethanol = call(chemistry, "molecule_descriptors", smiles="CCO")
    assert ethanol["formula"] == "C2H6O"
    assert ethanol["lipinski_violations"] == 0
    assert call(chemistry, "substructure_match", smiles="CCO", smarts="[OX2H]")["matched"]
    assert call(chemistry, "tanimoto_similarity", smiles_a="CCO", smiles_b="CCO")["tanimoto"] == 1.0
    with pytest.raises(ValueError, match="Invalid SMILES"):
        call(chemistry, "molecule_descriptors", smiles="C(")


def test_singlecell_tools(tmp_path):
    anndata = pytest.importorskip("anndata")
    import numpy as np
    import pandas as pd

    path = tmp_path / "a.h5ad"
    obs = pd.DataFrame({"cell_type": ["T", "T", "B"]}, index=["a", "b", "c"])
    anndata.AnnData(X=np.array([[1, 0], [2, 3], [0, 4]], dtype=np.float32), obs=obs).write_h5ad(path)
    assert call(singlecell, "anndata_summary", path=str(path))["cells"] == 3
    assert call(singlecell, "obs_value_counts", path=str(path), column="cell_type")["counts"] == {"T": 2, "B": 1}
    metrics = call(singlecell, "qc_metrics", path=str(path), chunk_size=2)
    assert (metrics["median_genes_per_cell"], metrics["median_total_per_cell"]) == (1.0, 4.0)


def test_measure_objects(tmp_path):
    np = pytest.importorskip("numpy")
    tifffile = pytest.importorskip("tifffile")
    image = np.zeros((64, 64), dtype=np.uint8)
    image[5:15, 5:15] = 200
    image[30:40, 30:50] = 200
    path = tmp_path / "a.tif"
    tifffile.imwrite(path, image)
    result = call(bioimage, "measure_objects", path=str(path))
    assert [o["area_pixels"] for o in result["objects"]] == [100, 200]


@pytest.mark.skipif(not (shutil.which("blastn") and shutil.which("makeblastdb")), reason="BLAST+ not installed")
def test_blast_search(tmp_path):
    sequence_text = "ATGGCGTACGATCGTAGCTAGCTAGGATCGATCGTAGCTAGCATCGATGCATGCTAGCTAGG"
    query = tmp_path / "q.fasta"
    query.write_text(f">q\n{sequence_text}\n")
    subprocess.run(["makeblastdb", "-in", str(query), "-dbtype", "nucl", "-out", str(tmp_path / "db")], check=True,
                   capture_output=True)
    result = call(blast, "blast_search", program="blastn", query_path=str(query), database=str(tmp_path / "db"))
    assert result["hits"][0]["pident"] == 100.0


def test_blast_database_outside_roots_is_rejected(tmp_path):
    with pytest.raises((PermissionError, FileNotFoundError)):
        blast._database("/etc/passwd")
