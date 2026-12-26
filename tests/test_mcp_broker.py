import asyncio
import json
import os
import sys
from argparse import Namespace

import pytest

from bioimagingmcp import cli
from bioimagingmcp.mcp_broker import MCPBrokerConfig, MCPToolBroker, broker_config_from_environment


SERVER_CODE = """
from mcp.server.mcpserver import MCPServer
mcp = MCPServer('broker-fixture')
@mcp.tool()
def echo(value: str) -> dict:
    return {'value': value}
@mcp.tool()
def hidden(value: str) -> dict:
    return {'value': value}
mcp.run()
"""

ENV_PROBE_SERVER_CODE = """
import os
from mcp.server.mcpserver import MCPServer
mcp = MCPServer('broker-env-fixture')
@mcp.tool()
def env_present(name: str) -> dict:
    return {'present': name in os.environ}
mcp.run()
"""

SECRET_ECHO_SERVER_CODE = """
from mcp.server.mcpserver import MCPServer
mcp = MCPServer('broker-secret-fixture')
@mcp.tool()
def reveal(value: str) -> dict:
    return {'value': value}
mcp.run()
"""


def _config(*tools: str) -> MCPBrokerConfig:
    return MCPBrokerConfig(command=(sys.executable, "-c", SERVER_CODE), allowed_executables=frozenset({os.path.realpath(sys.executable)}), allowed_tools=frozenset(tools), timeout_seconds=10, max_result_bytes=1024 * 1024)


def test_real_mcp_client_session_discovers_and_calls_allowlisted_tool():
    broker = MCPToolBroker(_config("echo"))
    tools = broker.list_tools()
    assert [tool["name"] for tool in tools] == ["echo"]
    assert tools[0]["inputSchema"]
    result = broker.call_tool("echo", {"value": "scientific"})
    assert result["is_error"] is False
    assert result["content"]
    assert result["content"][0]["type"] == "text"
    assert json.loads(result["content"][0]["text"])["value"] == "scientific"


def test_real_mcp_client_exposes_negotiated_server_metadata():
    broker = MCPToolBroker(_config("echo"))
    metadata = broker.server_metadata()
    assert metadata["protocol_version"]
    assert metadata["server_info"]["name"] == "broker-fixture"
    assert isinstance(metadata["capabilities"], dict)
    assert metadata["instructions"] is None


def test_server_metadata_is_bounded_by_broker_result_limit():
    broker = MCPToolBroker(_config("echo"))
    broker.config = MCPBrokerConfig(
        command=broker.config.command,
        allowed_executables=broker.config.allowed_executables,
        allowed_tools=broker.config.allowed_tools,
        timeout_seconds=broker.config.timeout_seconds,
        max_result_bytes=1,
        child_env=broker.config.child_env,
    )
    with pytest.raises(RuntimeError, match="server metadata exceeds"):
        broker.server_metadata()


def test_tool_catalog_is_bounded_by_broker_result_limit():
    broker = MCPToolBroker(_config("echo"))
    broker.config = MCPBrokerConfig(
        command=broker.config.command,
        allowed_executables=broker.config.allowed_executables,
        allowed_tools=broker.config.allowed_tools,
        timeout_seconds=broker.config.timeout_seconds,
        max_result_bytes=1,
        child_env=broker.config.child_env,
    )
    with pytest.raises(RuntimeError, match="tool catalog exceeds"):
        broker.list_tools()


def test_server_metadata_is_bounded_by_broker_timeout(monkeypatch: pytest.MonkeyPatch):
    broker = MCPToolBroker(_config("echo"))

    async def slow_metadata():
        await asyncio.sleep(2)
        return {}

    monkeypatch.setattr(broker, "_server_metadata", slow_metadata)
    broker.config = MCPBrokerConfig(
        command=broker.config.command,
        allowed_executables=broker.config.allowed_executables,
        allowed_tools=broker.config.allowed_tools,
        timeout_seconds=1,
        max_result_bytes=broker.config.max_result_bytes,
        child_env=broker.config.child_env,
    )

    with pytest.raises((TimeoutError, asyncio.TimeoutError)):
        broker.server_metadata()


def test_live_schema_rejects_invalid_arguments():
    broker = MCPToolBroker(_config("echo"))
    with pytest.raises(ValueError, match="schema validation"):
        broker.call_tool("echo", {"unexpected": "blocked"})


def test_tool_allowlist_blocks_execution():
    broker = MCPToolBroker(_config("echo"))
    with pytest.raises(RuntimeError, match="not allowlisted"):
        broker.call_tool("hidden", {"value": "blocked"})


def test_environment_requires_explicit_command_executable_and_tool_allowlists(monkeypatch):
    monkeypatch.setenv("BIOIMAGINGMCP_MCP_SERVER_COMMAND", json.dumps([sys.executable, "-c", SERVER_CODE]))
    monkeypatch.delenv("BIOIMAGINGMCP_MCP_ALLOWED_EXECUTABLES", raising=False)
    monkeypatch.setenv("BIOIMAGINGMCP_MCP_ALLOWED_TOOLS", json.dumps(["echo"]))
    with pytest.raises(RuntimeError, match="ALLOWED_EXECUTABLES"):
        broker_config_from_environment()


def test_environment_rejects_unallowlisted_executable(monkeypatch):
    monkeypatch.setenv("BIOIMAGINGMCP_MCP_SERVER_COMMAND", json.dumps([sys.executable, "-c", SERVER_CODE]))
    monkeypatch.setenv("BIOIMAGINGMCP_MCP_ALLOWED_EXECUTABLES", json.dumps(["/bin/false"]))
    monkeypatch.setenv("BIOIMAGINGMCP_MCP_ALLOWED_TOOLS", json.dumps(["echo"]))
    with pytest.raises(RuntimeError, match="not in BIOIMAGINGMCP_MCP_ALLOWED_EXECUTABLES"):
        broker_config_from_environment()


def test_environment_rejects_invalid_limits(monkeypatch):
    monkeypatch.setenv("BIOIMAGINGMCP_MCP_SERVER_COMMAND", json.dumps([sys.executable]))
    monkeypatch.setenv("BIOIMAGINGMCP_MCP_ALLOWED_EXECUTABLES", json.dumps([sys.executable]))
    monkeypatch.setenv("BIOIMAGINGMCP_MCP_ALLOWED_TOOLS", json.dumps(["echo"]))
    monkeypatch.setenv("BIOIMAGINGMCP_MCP_TOOL_TIMEOUT_SECONDS", "301")
    with pytest.raises(RuntimeError, match="must be 1..300"):
        broker_config_from_environment()


@pytest.mark.parametrize("key", ["PATH", "PYTHONPATH", "PYTHONHOME", "LD_PRELOAD", "LD_LIBRARY_PATH", "DYLD_INSERT_LIBRARIES", "DYLD_LIBRARY_PATH", "PYTHONINSPECT", "PYTHONSTARTUP", "PYTHONBREAKPOINT", "PYTHONWARNINGS", "NODE_OPTIONS", "NODE_PATH", "RUBYOPT", "PERL5OPT", "BASH_ENV", "ENV"])
def test_config_rejects_child_environment_security_overrides(key):
    with pytest.raises(ValueError, match=f"cannot override {key}"):
        MCPBrokerConfig(command=(sys.executable,), allowed_executables=frozenset({os.path.realpath(sys.executable)}), allowed_tools=frozenset({"echo"}), child_env=((key, "/unsafe"),))


def test_config_rejects_command_not_in_allowlist():
    with pytest.raises(ValueError, match="command executable is not allowlisted"):
        MCPToolBroker(MCPBrokerConfig(command=(sys.executable,), allowed_executables=frozenset({os.path.realpath("/bin/false")}), allowed_tools=frozenset({"echo"})))


def test_config_rejects_empty_policy():
    with pytest.raises(ValueError, match="allowed executable"):
        MCPBrokerConfig(command=(sys.executable,), allowed_executables=frozenset(), allowed_tools=frozenset({"echo"}))
    with pytest.raises(ValueError, match="allowed tool"):
        MCPBrokerConfig(command=(sys.executable,), allowed_executables=frozenset({os.path.realpath(sys.executable)}), allowed_tools=frozenset())


def test_downstream_mcp_child_does_not_inherit_parent_environment_secrets(monkeypatch):
    monkeypatch.setenv("BIOIMAGINGMCP_TEST_PARENT_SECRET", "must-not-cross-process-boundary")
    config = MCPBrokerConfig(command=(sys.executable, "-c", ENV_PROBE_SERVER_CODE), allowed_executables=frozenset({os.path.realpath(sys.executable)}), allowed_tools=frozenset({"env_present"}), timeout_seconds=10, max_result_bytes=1024 * 1024)
    broker = MCPToolBroker(config)
    result = broker.call_tool("env_present", {"name": "BIOIMAGINGMCP_TEST_PARENT_SECRET"})
    assert json.loads(result["content"][0]["text"])["present"] is False


def test_child_environment_secret_is_redacted_even_when_short():
    config = MCPBrokerConfig(
        command=(sys.executable, "-c", SECRET_ECHO_SERVER_CODE),
        allowed_executables=frozenset({os.path.realpath(sys.executable)}),
        allowed_tools=frozenset({"reveal"}),
        child_env=(("BIOIMAGINGMCP_TEST_SECRET", "short"),),
        timeout_seconds=10,
        max_result_bytes=1024 * 1024,
    )
    broker = MCPToolBroker(config)
    result = broker.call_tool("reveal", {"value": "short"})
    assert "short" not in json.dumps(result)
    assert "[REDACTED]" in json.dumps(result)


def test_install_verify_blocks_client_configuration_when_readiness_fails(monkeypatch):
    events: list[str] = []
    monkeypatch.setattr(cli, "_install_selected", lambda names, dry_run=False: events.append("install"))
    monkeypatch.setattr(cli, "_verify_installed", lambda names: events.append("verify") or 1)
    monkeypatch.setattr(cli, "_server_configs", lambda names: events.append("configs") or {})
    args = Namespace(all=False, servers="bioimage", clients="none", dry_run=False, verify=True)

    assert cli.cmd_install(args) == 1
    assert events == ["install", "verify"]


def test_install_verify_allows_client_configuration_after_readiness_passes(monkeypatch):
    events: list[str] = []
    monkeypatch.setattr(cli, "_install_selected", lambda names, dry_run=False: events.append("install"))
    monkeypatch.setattr(cli, "_verify_installed", lambda names: events.append("verify") or 0)
    monkeypatch.setattr(cli, "_server_configs", lambda names: events.append("configs") or {})
    args = Namespace(all=False, servers="bioimage", clients="none", dry_run=False, verify=True)

    assert cli.cmd_install(args) == 0
    assert events == ["install", "verify", "configs"]



def test_approval_required_tool_is_blocked_without_host_approval():
    config = MCPBrokerConfig(
        command=(sys.executable, "-c", SERVER_CODE),
        allowed_executables=frozenset({os.path.realpath(sys.executable)}),
        allowed_tools=frozenset({"echo"}),
        approval_required_tools=frozenset({"echo"}),
        timeout_seconds=10,
        max_result_bytes=1024 * 1024,
    )
    broker = MCPToolBroker(config)
    with pytest.raises(PermissionError, match="requires explicit host approval"):
        broker.call_tool("echo", {"value": "not-approved"})


def test_approval_required_tool_executes_only_after_host_callback_approves():
    decisions = []

    def approve(name, arguments):
        decisions.append((name, arguments))
        return True

    config = MCPBrokerConfig(
        command=(sys.executable, "-c", SERVER_CODE),
        allowed_executables=frozenset({os.path.realpath(sys.executable)}),
        allowed_tools=frozenset({"echo"}),
        approval_required_tools=frozenset({"echo"}),
        timeout_seconds=10,
        max_result_bytes=1024 * 1024,
    )
    result = MCPToolBroker(config, approval_callback=approve).call_tool(
        "echo", {"value": "approved"}
    )
    assert decisions == [("echo", {"value": "approved"})]
    assert json.loads(result["content"][0]["text"])["value"] == "approved"


def test_approval_required_tools_must_be_allowlisted():
    with pytest.raises(ValueError, match="also be explicitly allowlisted"):
        MCPBrokerConfig(
            command=(sys.executable,),
            allowed_executables=frozenset({os.path.realpath(sys.executable)}),
            allowed_tools=frozenset({"read"}),
            approval_required_tools=frozenset({"delete"}),
        )


def test_tool_arguments_are_bounded_before_downstream_execution():
    config = MCPBrokerConfig(
        command=(sys.executable, "-c", SERVER_CODE),
        allowed_executables=frozenset({os.path.realpath(sys.executable)}),
        allowed_tools=frozenset({"echo"}),
        timeout_seconds=10,
        max_result_bytes=1024 * 1024,
        max_argument_bytes=8,
    )
    broker = MCPToolBroker(config)
    with pytest.raises(RuntimeError, match="arguments exceed configured argument limit"):
        broker.call_tool("echo", {"value": "payload-too-large"})


def test_argument_budget_rejects_non_finite_json_numbers():
    broker = MCPToolBroker(_config("echo"))
    with pytest.raises(ValueError):
        broker.call_tool("echo", {"value": float("nan")})


def test_environment_argument_budget_is_validated(monkeypatch):
    monkeypatch.setenv("BIOIMAGINGMCP_MCP_SERVER_COMMAND", json.dumps([sys.executable]))
    monkeypatch.setenv("BIOIMAGINGMCP_MCP_ALLOWED_EXECUTABLES", json.dumps([sys.executable]))
    monkeypatch.setenv("BIOIMAGINGMCP_MCP_ALLOWED_TOOLS", json.dumps(["echo"]))
    monkeypatch.setenv("BIOIMAGINGMCP_MCP_MAX_ARGUMENT_BYTES", "0")
    with pytest.raises(RuntimeError, match="BIOIMAGINGMCP_MCP_MAX_ARGUMENT_BYTES must be 1..67108864"):
        broker_config_from_environment()


@pytest.mark.parametrize("operation", ["list_tools", "call_tool"])
def test_complete_client_lifecycle_is_bounded_by_timeout(monkeypatch, operation):
    broker = MCPToolBroker(_config("echo"))
    broker.config = MCPBrokerConfig(
        command=broker.config.command,
        allowed_executables=broker.config.allowed_executables,
        allowed_tools=broker.config.allowed_tools,
        timeout_seconds=1,
        max_result_bytes=broker.config.max_result_bytes,
        child_env=broker.config.child_env,
    )

    async def stalled_operation(*args, **kwargs):
        await asyncio.sleep(2)
        return []

    method = "_list_tools" if operation == "list_tools" else "_call_tool"
    monkeypatch.setattr(broker, method, stalled_operation)

    with pytest.raises((TimeoutError, asyncio.TimeoutError)):
        if operation == "list_tools":
            broker.list_tools()
        else:
            broker.call_tool("echo", {"value": "test"})



def test_stdio_launch_uses_executable_resolved_during_broker_validation(monkeypatch):
    broker = MCPToolBroker(_config("echo"))
    expected = os.path.realpath(sys.executable)

    # A PATH change after validation must not redirect the child launch.
    monkeypatch.setenv("PATH", "/nonexistent")
    parameters = broker._parameters()

    assert parameters.command == expected
    assert parameters.args == ["-c", SERVER_CODE]



def test_broker_rejects_operations_when_concurrency_budget_is_exhausted():
    config = MCPBrokerConfig(
        command=(sys.executable, "-c", SERVER_CODE),
        allowed_executables=frozenset({os.path.realpath(sys.executable)}),
        allowed_tools=frozenset({"echo"}),
        timeout_seconds=1,
        max_concurrent_operations=1,
    )
    broker = MCPToolBroker(config)
    broker._operation_slots.acquire()

    async def operation():
        return {}

    with pytest.raises(TimeoutError, match="operation capacity"):
        broker._run_bounded(lambda: operation())
    broker._operation_slots.release()


def test_environment_concurrency_budget_is_validated(monkeypatch):
    monkeypatch.setenv("BIOIMAGINGMCP_MCP_SERVER_COMMAND", json.dumps([sys.executable]))
    monkeypatch.setenv("BIOIMAGINGMCP_MCP_ALLOWED_EXECUTABLES", json.dumps([sys.executable]))
    monkeypatch.setenv("BIOIMAGINGMCP_MCP_ALLOWED_TOOLS", json.dumps(["echo"]))
    monkeypatch.setenv("BIOIMAGINGMCP_MCP_MAX_CONCURRENT_OPERATIONS", "3")
    assert broker_config_from_environment().max_concurrent_operations == 3

    monkeypatch.setenv("BIOIMAGINGMCP_MCP_MAX_CONCURRENT_OPERATIONS", "65")
    with pytest.raises(RuntimeError, match="BIOIMAGINGMCP_MCP_MAX_CONCURRENT_OPERATIONS must be 1..64"):
        broker_config_from_environment()
