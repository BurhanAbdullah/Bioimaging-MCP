"""Machine readable BioImagingMCP server registry and contract validation."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator
from urllib.parse import urlparse

_REPO_REGISTRY = Path(__file__).resolve().parents[2] / "bioimagingmcp" / "registry.json"
_PACKAGED_REGISTRY = Path(__file__).with_name("registry.json")
_REGISTRY_SCHEMA = Path(__file__).with_name("registry.schema.json")
REGISTRY_PATH = _REPO_REGISTRY if _REPO_REGISTRY.is_file() else _PACKAGED_REGISTRY

_ALLOWED_STATUS = {"planned", "experimental", "validated", "deprecated"}
_ALLOWED_TRANSPORTS = {"stdio", "streamable-http", "sse"}
_ALLOWED_CAPABILITIES = {
    "model_discovery",
    "chat",
    "responses",
    "streaming",
    "structured_output",
    "tool_calling",
    "mcp_capability_discovery",
    "mcp_tool_execution",
}


def _validate_http_endpoint(name: str, endpoint: Any) -> None:
    """Require a real HTTP(S) URL for registry-declared HTTP transports."""
    if not isinstance(endpoint, str) or not endpoint.strip():
        raise ValueError(f"Server {name} with HTTP transport requires a non-empty endpoint")
    parsed = urlparse(endpoint.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError(f"Server {name} has an invalid HTTP endpoint")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError(f"Server {name} HTTP endpoint must not contain credentials")


def load_registry(path: Path | None = None) -> dict[str, Any]:
    target = path or REGISTRY_PATH
    data = json.loads(target.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("product") != "BioImagingMCP" or not isinstance(data.get("servers"), list):
        raise ValueError("BioImagingMCP registry must contain product=BioImagingMCP and a servers list")
    if not isinstance(data.get("schema_version"), str):
        raise ValueError("BioImagingMCP registry requires a string schema_version")

    names: set[str] = set()
    for entry in data["servers"]:
        if not isinstance(entry, dict):
            raise ValueError("BioImagingMCP registry entries must be objects")
        name = entry.get("name")
        if not isinstance(name, str) or not name.strip():
            raise ValueError("BioImagingMCP registry server entries require a non-empty name")
        if name in names:
            raise ValueError(f"BioImagingMCP registry contains duplicate server name: {name}")
        names.add(name)

        status = entry.get("status")
        if status not in _ALLOWED_STATUS:
            raise ValueError(f"Server {name} has invalid lifecycle status: {status!r}")

        installable = entry.get("installable") is True
        external = entry.get("external") is True
        command = entry.get("command")
        if installable and external:
            raise ValueError(f"Server {name} cannot be both installable and external")
        if installable and (not isinstance(command, str) or not command.strip()):
            raise ValueError(f"Installable server {name} requires a non-empty command")
        if installable and status not in {"experimental", "validated"}:
            raise ValueError(f"Installable server {name} must be experimental or validated")
        if external and status != "validated":
            raise ValueError(f"External server {name} must be validated")
        if status == "planned" and installable:
            raise ValueError(f"Planned server {name} cannot be installable")

        transport = entry.get("transport")
        if installable or external:
            if not isinstance(transport, list) or not transport:
                raise ValueError(f"Server {name} requires a non-empty transport list")
            if not all(isinstance(x, str) and x in _ALLOWED_TRANSPORTS for x in transport):
                raise ValueError(f"Server {name} contains an unsupported transport")
            if "streamable-http" in transport or "sse" in transport:
                _validate_http_endpoint(name, entry.get("endpoint"))

        tools = entry.get("tools", [])
        if not isinstance(tools, list) or not all(isinstance(tool, str) and tool.strip() for tool in tools):
            raise ValueError(f"Server {name} tools must be a list of non-empty strings")

        dependencies = entry.get("dependencies", [])
        if not isinstance(dependencies, list) or not all(isinstance(dep, str) and dep.strip() for dep in dependencies):
            raise ValueError(f"Server {name} dependencies must be a list of import names")

        config = entry.get("config", [])
        if not isinstance(config, list) or not all(isinstance(key, str) and key.strip() for key in config):
            raise ValueError(f"Server {name} config must be a list of environment/config keys")

        providers = entry.get("providers", [])
        if not isinstance(providers, list) or not all(isinstance(provider, str) and provider.strip() for provider in providers):
            raise ValueError(f"Server {name} providers must be a list of names")

        capabilities = entry.get("capabilities", [])
        if not isinstance(capabilities, list) or not all(
            isinstance(capability, str) and capability in _ALLOWED_CAPABILITIES
            for capability in capabilities
        ):
            raise ValueError(f"Server {name} contains unsupported capability metadata")

    schema = json.loads(_REGISTRY_SCHEMA.read_text(encoding="utf-8"))
    errors = sorted(
        Draft202012Validator(schema).iter_errors(data),
        key=lambda error: (list(map(str, error.absolute_path)), error.message),
    )
    if errors:
        error = errors[0]
        location = ".".join(str(part) for part in error.absolute_path) or "$"
        raise ValueError(
            f"BioImagingMCP registry schema validation failed at {location}: {error.message}"
        )

    return data


def get_server(name: str) -> dict[str, Any]:
    for entry in load_registry()["servers"]:
        if entry["name"] == name:
            return entry
    raise ValueError(f"Unknown BioImagingMCP server: {name}")


def installable_servers() -> list[dict[str, Any]]:
    return [entry for entry in load_registry()["servers"] if entry.get("installable") is True]
