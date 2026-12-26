"""Typed, immutable views over the validated BioImagingMCP registry.

The JSON registry remains the compatibility boundary. These models provide
stable typed access for new platform code without breaking callers that use
the existing dictionary-returning load_registry() API.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any, Mapping

from .registry import load_registry


@dataclass(frozen=True, slots=True)
class ServerSpec:
    name: str
    display_name: str
    category: str
    kind: str
    status: str
    installable: bool
    external: bool
    command: str | None
    transport: tuple[str, ...]
    dependencies: tuple[str, ...]
    tools: tuple[str, ...]
    capabilities: tuple[str, ...]
    metadata: Mapping[str, Any]

    @classmethod
    def from_mapping(cls, entry: Mapping[str, Any]) -> "ServerSpec":
        known = {
            "name", "display_name", "category", "kind", "status", "installable",
            "external", "command", "transport", "dependencies", "tools", "capabilities",
        }
        return cls(
            name=str(entry["name"]),
            display_name=str(entry["display_name"]),
            category=str(entry["category"]),
            kind=str(entry["kind"]),
            status=str(entry["status"]),
            installable=bool(entry["installable"]),
            external=bool(entry.get("external", False)),
            command=entry.get("command"),
            transport=tuple(entry.get("transport", ())),
            dependencies=tuple(entry.get("dependencies", ())),
            tools=tuple(entry.get("tools", ())),
            capabilities=tuple(entry.get("capabilities", ())),
            metadata=MappingProxyType({key: value for key, value in entry.items() if key not in known}),
        )


@dataclass(frozen=True, slots=True)
class RegistrySpec:
    schema_version: str
    product: str
    distribution: str | None
    servers: tuple[ServerSpec, ...]

    def get_server(self, name: str) -> ServerSpec:
        for server in self.servers:
            if server.name == name:
                return server
        raise KeyError(f"Unknown BioImagingMCP server: {name}")


def load_registry_model(path: Path | None = None) -> RegistrySpec:
    """Load the registry as a typed model after JSON and semantic validation."""
    data = load_registry(path)
    return RegistrySpec(
        schema_version=data["schema_version"],
        product=data["product"],
        distribution=data.get("distribution"),
        servers=tuple(ServerSpec.from_mapping(entry) for entry in data["servers"]),
    )
