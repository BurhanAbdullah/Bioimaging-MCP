import json

import bioimagingmcp.cli as cli
from bioimagingmcp.cli import main


def test_install_plan_is_read_only_and_registry_driven(monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(cli.Path, "home", staticmethod(lambda: tmp_path))
    monkeypatch.setattr(cli, "_missing_dependencies", lambda entry: ["missing_mod"] if entry["name"] == "bioimage" else [])

    assert main(["install", "--servers", "bioimage", "--clients", "generic,codex", "--plan"]) == 0
    result = json.loads(capsys.readouterr().out)

    assert result["product"] == "BioImagingMCP"
    assert [server["name"] for server in result["servers"]] == ["bioimage"]
    assert result["servers"][0]["status"] == "experimental"
    assert result["servers"][0]["transport"] == "stdio"
    assert result["servers"][0]["distribution"] == "bioimagingmcp"
    assert result["servers"][0]["package_extra"] == "bioimage"
    assert result["servers"][0]["missing_dependencies"] == ["missing_mod"]
    assert [client["name"] for client in result["clients"]] == ["generic", "codex"]
    assert not list(tmp_path.rglob("mcp.json"))
    assert not list(tmp_path.rglob("config.toml"))


def test_install_plan_rejects_non_installable_before_output(monkeypatch):
    monkeypatch.setattr(cli, "get_server", lambda name: {"name": name, "status": "planned", "installable": False})
    try:
        main(["install", "--servers", "pymol", "--plan"])
    except SystemExit as exc:
        assert str(exc) == "pymol is not installable (status: planned)"
    else:
        raise AssertionError("expected SystemExit")


def test_install_plan_preserves_registry_http_configuration(monkeypatch, capsys, tmp_path):
    entry = {
        "name": "http-fixture",
        "status": "experimental",
        "installable": True,
        "transport": ["streamable-http"],
        "endpoint": "https://example.invalid/mcp",
        "distribution": "bioimagingmcp",
        "package_extra": "bioimage",
        "command": "unused-for-http",
        "args": [],
    }
    monkeypatch.setattr(cli.Path, "home", staticmethod(lambda: tmp_path))
    monkeypatch.setattr(cli, "get_server", lambda name: entry if name == "http-fixture" else (_ for _ in ()).throw(ValueError(name)))
    monkeypatch.setattr(cli, "_missing_dependencies", lambda _: [])

    assert main(["install", "--servers", "http-fixture", "--clients", "generic,codex", "--plan"]) == 0
    result = json.loads(capsys.readouterr().out)

    assert result["servers"][0]["transport"] == "streamable-http"
    assert result["servers"][0]["endpoint"] == "https://example.invalid/mcp"
    assert result["configuration"] == {
        "bioimagingmcp_http-fixture": {"url": "https://example.invalid/mcp"}
    }
    assert not list(tmp_path.rglob("mcp.json"))
    assert not list(tmp_path.rglob("config.toml"))
