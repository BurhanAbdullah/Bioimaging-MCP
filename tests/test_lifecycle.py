import pytest

from bioimagingmcp.lifecycle import snapshot


def test_snapshot_preserves_registry_lifecycle_truth():
    result = snapshot()

    assert result["product"] == "BioImagingMCP"
    assert result["schema_version"] == "1.3"
    assert result["server_count"] == 21
    assert result["states"] == {
        "planned": 0,
        "experimental": 20,
        "validated": 1,
        "deprecated": 0,
    }
    assert result["installable_servers"] == sorted(
        ["workspace", "bioimage", "imagej", "llm", "sequence", "genomics", "structure", "chemistry", "singlecell", "blastplus", "cellpose", "cellprofiler", "qupath", "napari", "hmmer", "pymol", "gromacs", "databases", "snakemake", "nextflow"]
    )
    assert result["external_servers"] == ["bionuclei"]


def test_snapshot_can_scope_to_one_registered_server():
    assert snapshot("imagej")["servers"] == [
        {"name": "imagej", "status": "experimental", "installable": True, "external": False}
    ]


def test_snapshot_rejects_unknown_server():
    with pytest.raises(ValueError, match="Unknown BioImagingMCP server: missing"):
        snapshot("missing")
