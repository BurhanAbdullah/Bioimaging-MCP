"""Write small synthetic files so a new user can try the tools in a minute."""
from __future__ import annotations

from pathlib import Path

_VCF = """##fileformat=VCFv4.2
##source=BioImagingMCP synthetic demo
#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO
1\t101\t.\tA\tG\t60\tPASS\t.
1\t250\t.\tC\tT\t55\tPASS\t.
1\t400\t.\tG\tC\t12\tLowQual\t.
2\t90\t.\tAT\tA\t48\tPASS\t.
"""
_FASTQ = "@read1\nACGTGGCCATGCAGTTACGA\n+\nIIIIIIIIIIIIIIIIIIII\n@read2\nGGGCCCATATATGCGCATTA\n+\nIIIIIIIIII!!!!!IIIII\n"
_PDB = (
    "ATOM      1  N   ALA A   1       0.000   0.000   0.000  1.00  0.00           N\n"
    "ATOM      2  CA  ALA A   1       1.458   0.000   0.000  1.00  0.00           C\n"
    "ATOM      3  C   ALA A   1       2.009   1.420   0.000  1.00  0.00           C\n"
    "ATOM      4  N   GLY A   2       3.332   1.536   0.000  1.00  0.00           N\n"
    "ATOM      5  CA  GLY A   2       3.970   2.846   0.000  1.00  0.00           C\n"
    "END\n"
)


def write_demo(folder: str | Path) -> list[Path]:
    root = Path(folder).expanduser()
    root.mkdir(parents=True, exist_ok=True)
    texts = {"variants.vcf": _VCF, "reads.fastq": _FASTQ, "peptide.pdb": _PDB}
    names = [*texts, "nuclei.tif"]
    existing = [name for name in names if (root / name).exists()]
    if existing:
        raise FileExistsError(f"Already there, nothing written: {', '.join(existing)}")
    written = []
    for name, text in texts.items():
        (root / name).write_text(text, encoding="utf-8")
        written.append(root / name)
    try:
        import numpy as np
        import tifffile
    except ImportError:
        print("nuclei.tif skipped: install the bioimage extra to get it")
        return written
    rng = np.random.default_rng(0)
    image = rng.integers(5, 20, size=(256, 256), dtype=np.uint8)
    rows, cols = np.ogrid[:256, :256]
    for y, x, radius in [(40, 50, 14), (60, 180, 18), (120, 100, 16), (150, 210, 12), (200, 60, 20), (210, 160, 15)]:
        image[(rows - y) ** 2 + (cols - x) ** 2 <= radius ** 2] = 200
    tifffile.imwrite(root / "nuclei.tif", image)
    written.append(root / "nuclei.tif")
    return written
