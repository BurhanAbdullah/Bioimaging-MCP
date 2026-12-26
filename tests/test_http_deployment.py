from __future__ import annotations

import httpx2
import pytest
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from mcp.server.mcpserver import MCPServer

from bioimagingmcp.http import create_streamable_http_app, transport_security_from_environment
from bioimagingmcp_servers.llm import create_http_app as create_llm_http_app


def test_http_security_requires_explicit_host_allowlist(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("BIOIMAGINGMCP_HTTP_ALLOWED_HOSTS", raising=False)
    monkeypatch.delenv("BIOIMAGINGMCP_HTTP_ALLOWED_ORIGINS", raising=False)

    with pytest.raises(ValueError, match="BIOIMAGINGMCP_HTTP_ALLOWED_HOSTS"):
        transport_security_from_environment()


def test_http_security_reads_host_and_origin_allowlists(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BIOIMAGINGMCP_HTTP_ALLOWED_HOSTS", "mcp.example.org,mcp.example.org:*")
    monkeypatch.setenv("BIOIMAGINGMCP_HTTP_ALLOWED_ORIGINS", "https://app.example.org")

    settings = transport_security_from_environment()

    assert settings.enable_dns_rebinding_protection is True
    assert settings.allowed_hosts == ["mcp.example.org", "mcp.example.org:*"]
    assert settings.allowed_origins == ["https://app.example.org"]


def test_http_security_rejects_wildcard_host_allowlist(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BIOIMAGINGMCP_HTTP_ALLOWED_HOSTS", "*")
    monkeypatch.delenv("BIOIMAGINGMCP_HTTP_ALLOWED_ORIGINS", raising=False)

    with pytest.raises(ValueError, match="wildcard"):
        transport_security_from_environment()


def test_http_security_rejects_wildcard_origin_allowlist(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BIOIMAGINGMCP_HTTP_ALLOWED_HOSTS", "mcp.example.org:*")
    monkeypatch.setenv("BIOIMAGINGMCP_HTTP_ALLOWED_ORIGINS", "*")

    with pytest.raises(ValueError, match="wildcard"):
        transport_security_from_environment()


def test_http_security_rejects_blank_allowlist_entries(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BIOIMAGINGMCP_HTTP_ALLOWED_HOSTS", "mcp.example.org,,mcp2.example.org")
    monkeypatch.delenv("BIOIMAGINGMCP_HTTP_ALLOWED_ORIGINS", raising=False)

    with pytest.raises(ValueError, match="empty"):
        transport_security_from_environment()


def test_http_app_rejects_wildcard_direct_host_allowlist() -> None:
    server = MCPServer("BioImagingMCP-Test")

    with pytest.raises(ValueError, match="wildcard"):
        create_streamable_http_app(server, allowed_hosts=["*"])


def test_http_app_rejects_wildcard_direct_origin_allowlist() -> None:
    server = MCPServer("BioImagingMCP-Test")

    with pytest.raises(ValueError, match="wildcard"):
        create_streamable_http_app(
            server,
            allowed_hosts=["mcp.example.org"],
            allowed_origins=["*"],
        )


def test_http_app_rejects_blank_or_non_string_direct_allowlist_entries() -> None:
    server = MCPServer("BioImagingMCP-Test")

    with pytest.raises(ValueError, match="empty or non-string"):
        create_streamable_http_app(
            server,
            allowed_hosts=["mcp.example.org", ""],
        )

    with pytest.raises(ValueError, match="empty or non-string"):
        create_streamable_http_app(
            server,
            allowed_hosts=["mcp.example.org", 42],  # type: ignore[list-item]
        )


def test_streamable_http_app_is_real_asgi_app() -> None:
    server = MCPServer("BioImagingMCP-Test")

    @server.tool()
    def ping() -> str:
        return "pong"

    app = create_streamable_http_app(
        server,
        allowed_hosts=["mcp.example.org", "mcp.example.org:*"]
    )

    assert callable(app)
    assert any(getattr(route, "path", None) == "/mcp" for route in app.routes)
    assert server.session_manager is not None


@pytest.mark.anyio
async def test_streamable_http_supports_modern_and_legacy_clients() -> None:
    server = MCPServer("BioImagingMCP-Transport-Parity")

    @server.tool()
    def ping(value: str) -> dict[str, str]:
        return {"value": value}

    app = create_streamable_http_app(
        server,
        allowed_hosts=["testserver"],
        stateless_http=True,
    )
    url = "http://testserver/mcp"

    async with app.router.lifespan_context(app):
        transport = httpx2.ASGITransport(app=app)
        async with httpx2.AsyncClient(transport=transport, base_url=url) as http_client:
            async with Client(
                streamable_http_client(url, http_client=http_client)
            ) as modern:
                modern_result = await modern.call_tool("ping", {"value": "modern"})
                assert modern.protocol_version == "2026-07-28"
                assert modern_result.structured_content == {"value": "modern"}

            async with Client(
                streamable_http_client(url, http_client=http_client), mode="legacy"
            ) as legacy:
                legacy_result = await legacy.call_tool("ping", {"value": "legacy"})
                assert legacy.protocol_version == "2025-11-25"
                assert legacy_result.structured_content == {"value": "legacy"}


def test_llm_http_factory_builds_asgi_app(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BIOIMAGINGMCP_HTTP_ALLOWED_HOSTS", "mcp.example.org:*")
    monkeypatch.delenv("BIOIMAGINGMCP_LLM_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    app = create_llm_http_app()

    assert callable(app)
    assert any(getattr(route, "path", None) == "/mcp" for route in app.routes)
