"""Controlled downstream MCP tool discovery and execution."""
from __future__ import annotations

import asyncio
import json
import os
import shutil
import threading
import time
from dataclasses import dataclass
from typing import Any, Callable

from jsonschema import Draft202012Validator, SchemaError
from mcp import Client, StdioServerParameters


_BLOCKED_CHILD_ENV_KEYS = frozenset(
    {
        "PATH",
        "PYTHONPATH",
        "PYTHONHOME",
        "LD_PRELOAD",
        "LD_LIBRARY_PATH",
        "DYLD_INSERT_LIBRARIES",
        "DYLD_LIBRARY_PATH",
        "PYTHONINSPECT",
        "PYTHONSTARTUP",
        "PYTHONBREAKPOINT",
        "PYTHONWARNINGS",
        "NODE_OPTIONS",
        "NODE_PATH",
        "RUBYOPT",
        "PERL5OPT",
        "BASH_ENV",
        "ENV",
    }
)


@dataclass(frozen=True)
class MCPBrokerConfig:
    command: tuple[str, ...]
    allowed_executables: frozenset[str]
    allowed_tools: frozenset[str]
    timeout_seconds: float = 30.0
    max_result_bytes: int = 2 * 1024 * 1024
    child_env: tuple[tuple[str, str], ...] = ()
    approval_required_tools: frozenset[str] = frozenset()
    max_argument_bytes: int = 1024 * 1024
    max_concurrent_operations: int = 4

    def __post_init__(self) -> None:
        if not self.command or not all(isinstance(item, str) and item for item in self.command):
            raise ValueError("MCP broker command must be a non-empty string tuple")
        if not self.allowed_executables:
            raise ValueError("MCP broker requires at least one allowed executable")
        if not self.allowed_tools:
            raise ValueError("MCP broker requires at least one allowed tool")
        if not self.approval_required_tools <= self.allowed_tools:
            raise ValueError("approval-required tools must also be explicitly allowlisted")
        if not 1 <= self.timeout_seconds <= 300:
            raise ValueError("MCP broker timeout_seconds must be 1..300")
        if not 1 <= self.max_result_bytes <= 64 * 1024 * 1024:
            raise ValueError("MCP broker max_result_bytes must be 1..67108864")
        if not 1 <= self.max_argument_bytes <= 64 * 1024 * 1024:
            raise ValueError("MCP broker max_argument_bytes must be 1..67108864")
        if not 1 <= self.max_concurrent_operations <= 64:
            raise ValueError("MCP broker max_concurrent_operations must be 1..64")
        seen_env_keys: set[str] = set()
        blocked_env_keys = {key.casefold(): key for key in _BLOCKED_CHILD_ENV_KEYS}
        for key, value in self.child_env:
            if not isinstance(key, str) or not isinstance(value, str) or not key:
                raise ValueError("MCP broker child_env must contain string key/value pairs")
            normalized_key = key.casefold()
            if normalized_key in blocked_env_keys:
                raise ValueError(
                    f"MCP broker child_env cannot override {blocked_env_keys[normalized_key]}"
                )
            if normalized_key in seen_env_keys:
                raise ValueError(
                    "MCP broker child_env cannot contain duplicate names ignoring case"
                )
            seen_env_keys.add(normalized_key)


def _json_list(name: str) -> list[Any]:
    raw = os.getenv(name)
    if not raw:
        raise RuntimeError(f"Set {name} to enable controlled MCP execution")
    try:
        value = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"{name} must contain a JSON array") from exc
    if not isinstance(value, list):
        raise RuntimeError(f"{name} must contain a JSON array")
    return value


def broker_config_from_environment() -> MCPBrokerConfig:
    command = _json_list("BIOIMAGINGMCP_MCP_SERVER_COMMAND")
    if not command or not all(isinstance(item, str) and item for item in command):
        raise RuntimeError("BIOIMAGINGMCP_MCP_SERVER_COMMAND must be a non-empty JSON string array")
    allowed = _json_list("BIOIMAGINGMCP_MCP_ALLOWED_EXECUTABLES")
    if not allowed or not all(isinstance(item, str) and item for item in allowed):
        raise RuntimeError("BIOIMAGINGMCP_MCP_ALLOWED_EXECUTABLES must be a non-empty JSON string array")
    tools = _json_list("BIOIMAGINGMCP_MCP_ALLOWED_TOOLS")
    if not tools or not all(isinstance(item, str) and item for item in tools):
        raise RuntimeError("BIOIMAGINGMCP_MCP_ALLOWED_TOOLS must be a non-empty JSON string array")
    try:
        timeout = float(os.getenv("BIOIMAGINGMCP_MCP_TOOL_TIMEOUT_SECONDS", "30"))
        max_bytes = int(os.getenv("BIOIMAGINGMCP_MCP_MAX_RESULT_BYTES", str(2 * 1024 * 1024)))
    except ValueError as exc:
        raise RuntimeError("MCP broker limits must be numeric") from exc
    if not 1 <= timeout <= 300:
        raise RuntimeError("BIOIMAGINGMCP_MCP_TOOL_TIMEOUT_SECONDS must be 1..300")
    if not 1 <= max_bytes <= 64 * 1024 * 1024:
        raise RuntimeError("BIOIMAGINGMCP_MCP_MAX_RESULT_BYTES must be 1..67108864")
    try:
        max_argument_bytes = int(os.getenv("BIOIMAGINGMCP_MCP_MAX_ARGUMENT_BYTES", str(1024 * 1024)))
    except ValueError as exc:
        raise RuntimeError("BIOIMAGINGMCP_MCP_MAX_ARGUMENT_BYTES must be an integer") from exc
    if not 1 <= max_argument_bytes <= 64 * 1024 * 1024:
        raise RuntimeError("BIOIMAGINGMCP_MCP_MAX_ARGUMENT_BYTES must be 1..67108864")
    try:
        max_concurrent_operations = int(os.getenv("BIOIMAGINGMCP_MCP_MAX_CONCURRENT_OPERATIONS", "4"))
    except ValueError as exc:
        raise RuntimeError("BIOIMAGINGMCP_MCP_MAX_CONCURRENT_OPERATIONS must be an integer") from exc
    if not 1 <= max_concurrent_operations <= 64:
        raise RuntimeError("BIOIMAGINGMCP_MCP_MAX_CONCURRENT_OPERATIONS must be 1..64")
    child_env: tuple[tuple[str, str], ...] = ()
    raw_env = os.getenv("BIOIMAGINGMCP_MCP_SERVER_ENV_JSON")
    if raw_env:
        try:
            value = json.loads(raw_env)
        except json.JSONDecodeError as exc:
            raise RuntimeError("BIOIMAGINGMCP_MCP_SERVER_ENV_JSON must contain a JSON object") from exc
        if not isinstance(value, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in value.items()):
            raise RuntimeError("BIOIMAGINGMCP_MCP_SERVER_ENV_JSON must contain a string-to-string JSON object")
        child_env = tuple(sorted(value.items()))
    approval_required: frozenset[str] = frozenset()
    raw_approval = os.getenv("BIOIMAGINGMCP_MCP_APPROVAL_REQUIRED_TOOLS")
    if raw_approval:
        try:
            approval_value = json.loads(raw_approval)
        except json.JSONDecodeError as exc:
            raise RuntimeError("BIOIMAGINGMCP_MCP_APPROVAL_REQUIRED_TOOLS must contain a JSON array") from exc
        if not isinstance(approval_value, list) or not all(isinstance(item, str) and item for item in approval_value):
            raise RuntimeError("BIOIMAGINGMCP_MCP_APPROVAL_REQUIRED_TOOLS must contain a JSON string array")
        approval_required = frozenset(approval_value)
    if not approval_required <= frozenset(tools):
        raise RuntimeError("approval-required tools must be included in BIOIMAGINGMCP_MCP_ALLOWED_TOOLS")
    executable = shutil.which(command[0])
    if executable is None:
        raise RuntimeError("configured MCP server executable was not found on PATH")
    resolved = os.path.realpath(executable)
    allowed_resolved = {os.path.realpath(path) for path in allowed}
    if resolved not in allowed_resolved:
        raise RuntimeError("configured MCP server executable is not in BIOIMAGINGMCP_MCP_ALLOWED_EXECUTABLES")
    return MCPBrokerConfig(tuple(command), frozenset(allowed_resolved), frozenset(tools), timeout, max_bytes, child_env, approval_required, max_argument_bytes, max_concurrent_operations)


def _run(coro):
    return asyncio.run(coro)


def _run_with_timeout(coro, timeout_seconds: float):
    """Bound the complete async client lifecycle, including session setup/teardown."""
    return asyncio.run(asyncio.wait_for(coro, timeout=timeout_seconds))


def _model_field(value: Any, *names: str) -> Any:
    for name in names:
        if hasattr(value, name):
            return getattr(value, name)
    return None


def _json_safe(value: Any) -> Any:
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")
    return value


def _bounded_json(value: Any, limit: int, label: str) -> Any:
    """Validate that a discovery payload stays within the broker result budget."""
    encoded = json.dumps(value, ensure_ascii=False, default=str).encode("utf-8")
    if len(encoded) > limit:
        raise RuntimeError(f"MCP {label} exceeds configured result limit")
    return value


def _redact_child_secrets(value: Any, secrets: frozenset[str]) -> Any:
    """Recursively remove configured child-environment secret values from results."""
    if not secrets:
        return value
    if isinstance(value, str):
        redacted = value
        for secret in secrets:
            if secret:
                redacted = redacted.replace(secret, "[REDACTED]")
        return redacted
    if isinstance(value, list):
        return [_redact_child_secrets(item, secrets) for item in value]
    if isinstance(value, tuple):
        return tuple(_redact_child_secrets(item, secrets) for item in value)
    if isinstance(value, dict):
        return {key: _redact_child_secrets(item, secrets) for key, item in value.items()}
    return value


class MCPToolBroker:
    """Discover and invoke an explicitly allowlisted downstream MCP server."""
    def __init__(self, config: MCPBrokerConfig, approval_callback: Callable[[str, dict[str, Any]], bool] | None = None):
        self.config = config
        self.approval_callback = approval_callback
        self._operation_slots = threading.BoundedSemaphore(config.max_concurrent_operations)
        executable = shutil.which(config.command[0])
        if executable is None:
            raise ValueError("MCP broker command executable could not be resolved")
        self._resolved_executable = os.path.realpath(executable)
        allowed = {os.path.realpath(path) for path in config.allowed_executables}
        if self._resolved_executable not in allowed:
            raise ValueError("MCP broker command executable is not allowlisted")

    def _parameters(self) -> StdioServerParameters:
        env = {"PATH": os.environ.get("PATH", "")}
        env.update(dict(self.config.child_env))
        # Pin the executable validated at construction; never resolve it again
        # through a mutable PATH at process-launch time.
        return StdioServerParameters(command=self._resolved_executable, args=list(self.config.command[1:]), env=env)

    @staticmethod
    def _schema(tool: Any) -> dict[str, Any]:
        schema = _model_field(tool, "input_schema", "inputSchema")
        schema = _json_safe(schema)
        if not isinstance(schema, dict):
            raise RuntimeError("MCP server returned an invalid input schema")
        try:
            Draft202012Validator.check_schema(schema)
        except SchemaError as exc:
            raise RuntimeError("MCP server returned an invalid input schema") from exc
        return schema

    async def _server_metadata(self) -> dict[str, Any]:
        async with Client(self._parameters()) as client:
            payload = {
                "protocol_version": client.protocol_version,
                "capabilities": _json_safe(client.server_capabilities),
                "server_info": _json_safe(client.server_info),
                "instructions": client.instructions,
            }
        return _bounded_json(payload, self.config.max_result_bytes, "server metadata")

    async def _list_tools(self) -> list[dict[str, Any]]:
        async with Client(self._parameters()) as client:
            result = await asyncio.wait_for(client.session.list_tools(), timeout=self.config.timeout_seconds)
            tools = []
            for tool in result.tools:
                if tool.name in self.config.allowed_tools:
                    tools.append({
                        "name": tool.name,
                        "description": tool.description,
                        "inputSchema": self._schema(tool),
                    })
        return _bounded_json(tools, self.config.max_result_bytes, "tool catalog")

    async def _call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if name not in self.config.allowed_tools:
            raise RuntimeError("MCP tool is not allowlisted")
        if not isinstance(arguments, dict):
            raise ValueError("arguments must be an object")
        encoded_arguments = json.dumps(arguments, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")
        if len(encoded_arguments) > self.config.max_argument_bytes:
            raise RuntimeError("MCP tool arguments exceed configured argument limit")

        validation_error: Exception | None = None
        payload: dict[str, Any] | None = None
        async with Client(self._parameters()) as client:
            result = await asyncio.wait_for(client.session.list_tools(), timeout=self.config.timeout_seconds)
            advertised = next((tool for tool in result.tools if tool.name == name), None)
            if advertised is None:
                validation_error = RuntimeError("MCP tool is not advertised by the downstream server")
            else:
                schema = self._schema(advertised)
                validator = Draft202012Validator(schema)
                errors = sorted(validator.iter_errors(arguments), key=lambda error: list(error.path))
                if errors:
                    detail = "; ".join(error.message for error in errors[:3])
                    validation_error = ValueError(f"MCP tool arguments failed schema validation: {detail}")
                else:
                    result = await asyncio.wait_for(client.session.call_tool(name, arguments), timeout=self.config.timeout_seconds)
                    structured = _model_field(result, "structured_content", "structuredContent")
                    structured = _json_safe(structured)
                    content = [_json_safe(item) for item in result.content]
                    secrets = frozenset(value for _, value in self.config.child_env if value)
                    structured = _redact_child_secrets(structured, secrets)
                    content = _redact_child_secrets(content, secrets)
                    payload = {
                        "is_error": bool(result.is_error),
                        "content": content,
                        "structured_content": structured,
                    }
                    encoded = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
                    if len(encoded) > self.config.max_result_bytes:
                        validation_error = RuntimeError("MCP tool result exceeds configured result limit")

        if validation_error is not None:
            raise validation_error
        assert payload is not None
        return payload

    def _run_bounded(self, operation: Callable[[], Any]) -> Any:
        """Run one downstream operation within the shared concurrency and time budgets."""
        started = time.monotonic()
        if not self._operation_slots.acquire(timeout=self.config.timeout_seconds):
            raise TimeoutError("MCP broker operation capacity was unavailable within the timeout budget")
        try:
            remaining = self.config.timeout_seconds - (time.monotonic() - started)
            if remaining <= 0:
                raise TimeoutError("MCP broker operation capacity consumed the timeout budget")
            return _run_with_timeout(operation(), remaining)
        finally:
            self._operation_slots.release()

    def server_metadata(self) -> dict[str, Any]:
        return self._run_bounded(self._server_metadata)

    def list_tools(self) -> list[dict[str, Any]]:
        return self._run_bounded(self._list_tools)

    def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if name in self.config.approval_required_tools:
            if self.approval_callback is None or not self.approval_callback(name, arguments):
                raise PermissionError(f"MCP tool {name!r} requires explicit host approval")
        return self._run_bounded(lambda: self._call_tool(name, arguments))
