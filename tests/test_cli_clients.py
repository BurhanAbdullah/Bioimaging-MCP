import json
import re
from pathlib import Path

import bioimagingmcp.cli as cli
from bioimagingmcp.cli import main


def test_install_writes_generic_and_claude_configs(monkeypatch, tmp_path):
    monkeypatch.setattr(cli.Path, "home", lambda: tmp_path)
    # The test exercises the documented fallback to $HOME/.config.  CI hosts
    # may define XDG_CONFIG_HOME independently of the patched home directory.
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)

    assert main(
        [
            "install",
            "--servers",
            "bioimage",
            "--clients",
            "generic,claude-desktop",
        ]
    ) == 0

    for relative in [
        Path(".config/bioimagingmcp/mcp.json"),
        Path(".config/Claude/claude_desktop_config.json"),
    ]:
        config = json.loads((tmp_path / relative).read_text(encoding="utf-8"))
        assert config["mcpServers"]["bioimagingmcp_bioimage"]["command"]
        assert config["mcpServers"]["bioimagingmcp_bioimage"]["args"] == []


def test_install_writes_idempotent_codex_config(monkeypatch, tmp_path):
    monkeypatch.setattr(cli.Path, "home", lambda: tmp_path)

    assert main(
        ["install", "--servers", "bioimage", "--clients", "codex"]
    ) == 0
    first = (tmp_path / ".codex/config.toml").read_text(encoding="utf-8")

    assert main(
        ["install", "--servers", "bioimage", "--clients", "codex"]
    ) == 0
    second = (tmp_path / ".codex/config.toml").read_text(encoding="utf-8")

    assert second == first
    assert second.count("[mcp_servers.bioimagingmcp_bioimage]") == 1
    assert re.search(r'command = ".*bioimagingmcp-bioimage(\.exe)?"', second)
    assert "args = []" in second


def test_install_rejects_unknown_client_before_writing(monkeypatch, tmp_path):
    monkeypatch.setattr(cli.Path, "home", lambda: tmp_path)
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)

    try:
        main(["install", "--servers", "bioimage", "--clients", "generic,unknown"])
    except SystemExit as exc:
        assert str(exc) == "Unsupported client: unknown"
    else:
        raise AssertionError("unsupported client must fail before configuration")

    assert not (tmp_path / ".config/bioimagingmcp/mcp.json").exists()


def test_install_rolls_back_prior_client_when_later_write_fails(monkeypatch, tmp_path):
    monkeypatch.setattr(cli.Path, "home", lambda: tmp_path)
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    generic = tmp_path / ".config/bioimagingmcp/mcp.json"
    generic.parent.mkdir(parents=True)
    original = '{"mcpServers": {"existing": {"command": "keep"}}}\n'
    generic.write_text(original, encoding="utf-8")

    real_write_json = cli._write_json
    calls = {"count": 0}

    def fail_second(path, servers):
        calls["count"] += 1
        if calls["count"] == 2:
            raise RuntimeError("simulated client write failure")
        return real_write_json(path, servers)

    monkeypatch.setattr(cli, "_write_json", fail_second)
    try:
        main(["install", "--servers", "bioimage", "--clients", "generic,claude-desktop"])
    except RuntimeError as exc:
        assert str(exc) == "simulated client write failure"
    else:
        raise AssertionError("later client failure must abort installation")

    assert generic.read_text(encoding="utf-8") == original
    assert not (tmp_path / ".config/Claude/claude_desktop_config.json").exists()


def test_install_rejects_unknown_server_before_dependency_install(monkeypatch):
    calls = []
    monkeypatch.setattr(cli, "_install_extra", lambda entry: calls.append(entry["name"]))

    try:
        main(["install", "--servers", "bioimage,unknown", "--clients", "none"])
    except SystemExit as exc:
        assert str(exc) == "Unknown BioImagingMCP server: unknown"
    else:
        raise AssertionError("unknown server must fail before dependency installation")

    assert calls == []


def test_server_configs_use_registry_http_endpoint(monkeypatch):
    entry = {
        "name": "http-fixture",
        "installable": True,
        "status": "experimental",
        "transport": ["streamable-http"],
        "endpoint": "https://example.invalid/mcp",
    }
    monkeypatch.setattr(cli, "get_server", lambda name: entry if name == "http-fixture" else (_ for _ in ()).throw(ValueError(name)))

    assert cli._server_configs(["http-fixture"]) == {
        "bioimagingmcp_http-fixture": {"url": "https://example.invalid/mcp"}
    }


def test_server_configs_reject_http_without_endpoint(monkeypatch):
    entry = {
        "name": "http-fixture",
        "installable": True,
        "status": "experimental",
        "transport": ["streamable-http"],
    }
    monkeypatch.setattr(cli, "get_server", lambda name: entry)

    try:
        cli._server_configs(["http-fixture"])
    except SystemExit as exc:
        assert str(exc) == "http-fixture declares streamable-http but has no HTTP endpoint"
    else:
        raise AssertionError("HTTP configuration requires a registry endpoint")


def test_codex_writes_http_url_config(tmp_path):
    path = tmp_path / "config.toml"
    cli._write_codex(path, {"bioimagingmcp_http-fixture": {"url": "https://example.invalid/mcp"}})

    content = path.read_text(encoding="utf-8")
    assert '[mcp_servers.bioimagingmcp_http-fixture]' in content
    assert 'url = "https://example.invalid/mcp"' in content
    assert "command =" not in content


def test_config_verification_rejects_registry_drift(tmp_path):
    path = tmp_path / "mcp.json"
    servers = {"bioimagingmcp_bioimage": {"command": "bioimagingmcp-bioimage", "args": []}}
    cli._write_json(path, servers)
    cli._verify_client_config("generic", path, servers)

    path.write_text(
        '{"mcpServers": {"bioimagingmcp_bioimage": {"command": "tampered", "args": []}}}\n',
        encoding="utf-8",
    )
    try:
        cli._verify_client_config("generic", path, servers)
    except RuntimeError as exc:
        assert "configuration mismatch" in str(exc)
    else:
        raise AssertionError("tampered client configuration must be rejected")


def test_config_verification_rejects_codex_registry_drift(tmp_path):
    path = tmp_path / "config.toml"
    servers = {"bioimagingmcp_bioimage": {"command": "bioimagingmcp-bioimage", "args": ["--mode", "stdio"]}}
    cli._write_codex(path, servers)
    cli._verify_client_config("codex", path, servers)

    path.write_text(
        '[mcp_servers.bioimagingmcp_bioimage]\ncommand = "tampered"\nargs = ["--mode", "stdio"]\n',
        encoding="utf-8",
    )
    try:
        cli._verify_client_config("codex", path, servers)
    except RuntimeError as exc:
        assert "configuration mismatch" in str(exc)
    else:
        raise AssertionError("tampered Codex configuration must be rejected")
