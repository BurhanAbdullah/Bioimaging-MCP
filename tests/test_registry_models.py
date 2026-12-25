from dataclasses import FrozenInstanceError
import json
from pathlib import Path

import pytest

from bioimagingmcp.registry import load_registry
from bioimagingmcp.registry_models import RegistrySpec, load_registry_model


def test_registry_schema_file_is_packaged_and_loadable():
    schema_path = Path("src/bioimagingmcp/registry.schema.json")
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    assert schema["$schema"].endswith("2020-12/schema")
    assert schema["$defs"]["server"]["required"]


def test_registry_rejects_schema_invalid_server_name(tmp_path):
    payload = load_registry()
    payload["servers"][0]["name"] = "Not A Valid ID"
    path = tmp_path / "registry.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="schema validation failed"):
        load_registry(path)


def test_registry_rejects_duplicate_transport_values(tmp_path):
    payload = load_registry()
    payload["servers"][0]["transport"] = ["stdio", "stdio"]
    path = tmp_path / "registry.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="schema validation failed"):
        load_registry(path)


def test_registry_model_is_typed_and_preserves_extension_metadata():
    registry = load_registry_model()
    assert isinstance(registry, RegistrySpec)
    assert registry.product == "BioImagingMCP"
    bioimage = registry.get_server("bioimage")
    assert bioimage.name == "bioimage"
    assert bioimage.transport == ("stdio",)
    assert "description" in bioimage.metadata
    with pytest.raises(FrozenInstanceError):
        bioimage.status = "validated"


def test_registry_model_unknown_server_is_explicit():
    with pytest.raises(KeyError, match="Unknown BioImagingMCP server"):
        load_registry_model().get_server("does-not-exist")
