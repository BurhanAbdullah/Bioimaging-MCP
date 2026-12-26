from __future__ import annotations

import copy
import hashlib
import json
import pickle

import pytest

from bioimagingmcp.bioio import ExecutionProvenance, ScientificArtifact, sha256_file


def test_sha256_file_streams_and_returns_size(tmp_path):
    path = tmp_path / "sample.bin"
    payload = b"bioio-contract" * 1000
    path.write_bytes(payload)
    digest, size = sha256_file(path, chunk_size=17)
    assert digest == hashlib.sha256(payload).hexdigest()
    assert size == len(payload)


def test_sha256_file_rejects_symlink_by_default_and_can_opt_in(tmp_path):
    target = tmp_path / "target.bin"
    target.write_bytes(b"linked content")
    link = tmp_path / "link.bin"
    try:
        link.symlink_to(target)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks are not available on this platform")
    with pytest.raises(ValueError, match="symbolic link"):
        sha256_file(link)
    assert sha256_file(link, allow_symlinks=True) == sha256_file(target)


def test_sha256_file_rejects_non_regular_files(tmp_path):
    with pytest.raises((FileNotFoundError, ValueError)):
        sha256_file(tmp_path)


def test_artifact_from_file_and_serialization(tmp_path):
    path = tmp_path / "image.tif"
    path.write_bytes(b"fixture")
    artifact = ScientificArtifact.from_file(
        "image-001", path, "image/tiff",
        metadata={"axes": "YX", "nested": {"labels": ["a", "b"]}, "pixel_size_um": 0.25},
    )
    decoded = json.loads(json.dumps(artifact.to_dict(), sort_keys=True))
    assert decoded["artifact_id"] == "image-001"
    assert decoded["size_bytes"] == 7
    assert decoded["metadata"]["axes"] == "YX"
    assert decoded["metadata"]["nested"]["labels"] == ["a", "b"]
    assert decoded["uri"].startswith("file://")


def test_artifact_metadata_is_recursively_immutable_and_copyable():
    artifact = ScientificArtifact(
        "artifact-1", "image/tiff", "file:///tmp/image.tif", "a" * 64, 1,
        metadata={"nested": {"items": [1, 2]}},
    )
    with pytest.raises(TypeError):
        artifact.metadata["new"] = "value"
    with pytest.raises(TypeError):
        artifact.metadata["nested"]["new"] = "value"
    with pytest.raises(AttributeError):
        artifact.metadata["nested"]["items"].append(3)
    assert copy.deepcopy(artifact.metadata) == artifact.metadata
    assert pickle.loads(pickle.dumps(artifact.metadata)) == artifact.metadata
    exported = artifact.to_dict()
    exported["metadata"]["nested"]["items"].append(3)
    assert artifact.to_dict()["metadata"]["nested"]["items"] == [1, 2]


def test_artifact_from_file_rejects_symlink_unless_opted_in(tmp_path):
    target = tmp_path / "target.bin"
    target.write_bytes(b"linked content")
    link = tmp_path / "link.bin"
    try:
        link.symlink_to(target)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks are not available on this platform")
    with pytest.raises(ValueError, match="symbolic link"):
        ScientificArtifact.from_file("link", link, "application/octet-stream")
    assert ScientificArtifact.from_file(
        "link", link, "application/octet-stream", allow_symlinks=True
    ).size_bytes == len(b"linked content")


@pytest.mark.parametrize("kwargs", [
    {"artifact_id": "../bad"},
    {"media_type": "not-a-media-type"},
    {"sha256": "ABC"},
    {"size_bytes": -1},
    {"metadata": {"not_finite": float("nan")}},
    {"uri": "javascript:alert(1)"},
    {"uri": "https://example.org/\nmalformed"},
])
def test_artifact_rejects_invalid_fields(kwargs):
    values = {
        "artifact_id": "artifact-1", "media_type": "image/tiff",
        "uri": "file:///tmp/image.tif", "sha256": "a" * 64,
        "size_bytes": 1, "metadata": {},
    }
    values.update(kwargs)
    with pytest.raises(ValueError):
        ScientificArtifact(**values)


def test_provenance_serializes_artifact_lineage():
    record = ExecutionProvenance(
        execution_id="run-001", server="bioimage", tool="threshold_image",
        software_version="0.2.0", started_at="2026-11-27T10:00:00Z",
        finished_at="2026-11-27T10:00:02+00:00", status="succeeded",
        input_artifacts=("input-001",), output_artifacts=("mask-001",),
        parameters={"method": "otsu", "nested": {"thresholds": [1, 2]}}, random_seed=42,
    )
    result = record.to_dict()
    assert result["input_artifacts"] == ["input-001"]
    assert result["output_artifacts"] == ["mask-001"]
    assert result["parameters"]["method"] == "otsu"
    assert result["random_seed"] == 42
    with pytest.raises(TypeError):
        record.parameters["nested"]["thresholds"] = [3]


@pytest.mark.parametrize("overrides", [
    {"status": "success"},
    {"status": []},
    {"started_at": "2026-11-27T10:00:00"},
    {"finished_at": "2026-11-27T09:59:59Z"},
    {"random_seed": -1},
    {"parameters": {"bad": object()}},
])
def test_provenance_rejects_invalid_records(overrides):
    values = {
        "execution_id": "run-001", "server": "bioimage", "tool": "inspect_image",
        "software_version": "0.2.0", "started_at": "2026-11-27T10:00:00Z",
        "finished_at": "2026-11-27T10:00:01Z", "status": "succeeded",
    }
    values.update(overrides)
    with pytest.raises(ValueError):
        ExecutionProvenance(**values)
