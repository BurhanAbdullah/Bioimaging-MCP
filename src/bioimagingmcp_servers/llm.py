"""BioImagingMCP model runtime MCP server.

The MCP surface exposes model discovery, generation, and an explicitly
allowlisted downstream MCP tool broker. Provider transport and capability
metadata remain in ``bioimagingmcp.llm`` while downstream scientific engines stay
independent from the gateway.
"""
from __future__ import annotations

import os
from typing import Any

from mcp.server.mcpserver import MCPServer

from bioimagingmcp.http import create_streamable_http_app
from bioimagingmcp.llm import OpenAICompatibleProvider, chat_with_mcp_tools
from bioimagingmcp.llm_limits import LLMContextLimits, limits_from_environment, validate_context, validate_input
from bioimagingmcp.mcp_broker import MCPToolBroker, broker_config_from_environment


def _mcp_discovery_payload(broker: MCPToolBroker) -> dict[str, Any]:
    """Return negotiated server metadata alongside the allowlisted tool catalog."""
    return {
        "server": broker.server_metadata(),
        "tools": broker.list_tools(),
    }


class _BoundedProvider:
    """Delegate provider calls while revalidating accumulated tool-loop context."""

    def __init__(self, provider: OpenAICompatibleProvider, limits: LLMContextLimits) -> None:
        self._provider = provider
        self._limits = limits

    def chat(self, **kwargs: Any) -> Any:
        messages = kwargs.get("messages")
        if not isinstance(messages, list):
            raise ValueError("LLM conversation messages must be a list")
        bounded = validate_context(messages, self._limits)
        return self._provider.chat(**{**kwargs, "messages": bounded})


def create_server() -> MCPServer:
    mcp = MCPServer("BioImagingMCP-LLM")
    provider_name = os.getenv("BIOIMAGINGMCP_LLM_PROVIDER", "openai-compatible")
    provider = OpenAICompatibleProvider.from_environment(provider_name)
    default_model = os.getenv("BIOIMAGINGMCP_LLM_MODEL")
    limits = limits_from_environment(os.environ)

    @mcp.tool()
    def list_models() -> dict[str, Any]:
        """List models exposed by the configured provider endpoint."""
        return provider.list_models()

    @mcp.tool()
    def complete(prompt: str, model: str | None = None, system: str = "You are a careful scientific assistant.", temperature: float | None = None, max_output_tokens: int | None = None, response_format: dict[str, Any] | None = None, tools: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        """Generate through the configured Responses endpoint; returned tool calls are not executed automatically."""
        chosen = model or default_model
        if not chosen:
            raise ValueError("Provide model or set BIOIMAGINGMCP_LLM_MODEL")
        bounded_input = validate_input(
            [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
            limits,
        )
        return provider.complete(model=chosen, input=bounded_input, response_format=response_format, tools=tools, temperature=temperature, max_output_tokens=max_output_tokens)

    @mcp.tool()
    def chat(prompt: str, model: str | None = None, system: str = "You are a careful scientific assistant.", temperature: float | None = None, max_tokens: int | None = None, response_format: dict[str, Any] | None = None, tools: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        """Generate through the OpenAI-compatible Chat Completions endpoint; returned tool calls are not executed automatically."""
        chosen = model or default_model
        if not chosen:
            raise ValueError("Provide model or set BIOIMAGINGMCP_LLM_MODEL")
        messages = validate_context(
            [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
            limits,
        )
        return provider.chat(
            model=chosen,
            messages=messages,
            response_format=response_format,
            tools=tools,
            temperature=temperature,
            max_tokens=max_tokens,
        )

    @mcp.tool()
    def chat_with_tools(prompt: str, model: str | None = None, system: str = "You are a careful scientific assistant.", tool_names: list[str] | None = None, max_tool_rounds: int = 3) -> dict[str, Any]:
        """Run a bounded LLM-to-authorized-MCP-tool continuation loop.

        Only tools discovered through the broker and explicitly selected by
        ``tool_names`` are exposed to the model; every execution is revalidated
        by the downstream MCP broker. Conversation growth is bounded by the
        configured message and serialized-context limits on every provider turn.
        """
        chosen = model or default_model
        if not chosen:
            raise ValueError("Provide model or set BIOIMAGINGMCP_LLM_MODEL")
        messages = validate_context(
            [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
            limits,
        )
        broker = MCPToolBroker(broker_config_from_environment())
        bounded_provider = _BoundedProvider(provider, limits)
        return chat_with_mcp_tools(
            bounded_provider,
            broker,
            model=chosen,
            messages=messages,
            tool_names=tool_names,
            max_tool_rounds=max_tool_rounds,
        )

    @mcp.tool()
    def provider_capabilities() -> dict[str, Any]:
        """Return the configured provider identity and advertised capabilities."""
        capabilities = provider.config.capabilities
        return {
            "provider": provider.config.name,
            "base_url": provider.config.base_url,
            "capabilities": {
                "model_discovery": capabilities.model_discovery,
                "chat": capabilities.chat,
                "responses": capabilities.responses,
                "streaming": capabilities.streaming,
                "structured_output": capabilities.structured_output,
                "tool_calling": capabilities.tool_calling,
            },
        }

    @mcp.tool()
    def mcp_capabilities() -> dict[str, Any]:
        """Discover the downstream MCP server and explicitly allowlisted tools."""
        return _mcp_discovery_payload(MCPToolBroker(broker_config_from_environment()))

    @mcp.tool()
    def mcp_call_tool(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        """Invoke one explicitly allowlisted downstream MCP tool."""
        broker = MCPToolBroker(broker_config_from_environment())
        return broker.call_tool(name, arguments)

    return mcp


def create_http_app() -> Any:
    """Create the LLM MCP ASGI app for horizontally scaled deployment.

    Configure ``BIOIMAGINGMCP_HTTP_ALLOWED_HOSTS`` before starting the app and use
    an ASGI process manager such as Uvicorn to provide multiple workers.
    """
    return create_streamable_http_app(create_server())


def main() -> None:
    create_server().run()


if __name__ == "__main__":
    main()
