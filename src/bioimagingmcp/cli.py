"""BioImagingMCP command line interface.

The CLI is registry driven. Installation, launch, diagnostics and client
configuration consume the same machine readable server metadata.
"""
from __future__ import annotations

import argparse
import asyncio
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from . import __version__
from .assess import assess_server
from .catalog import catalog
from .config import apply_saved_config, show as show_config, set_value
from .contracts import validate_server
from .doctor import diagnose
from .lifecycle import snapshot
from .mcp_client import call_tool, discover_tools, discovery_snapshot, json_arguments
from .registry import get_server, installable_servers, load_registry
from .transport import resolve_command, resolve_transport_entry, BASE_ENV

REPOSITORY = "git+https://github.com/BurhanAbdullah/Bioimaging-MCP"
# Inherited by launched servers in addition to their registry-declared variables.


def _client_paths(*, platform: str | None = None, os_name: str | None = None, home: Path | None = None, path_cls=Path) -> dict[str, Path]:
    platform = sys.platform if platform is None else platform
    os_name = os.name if os_name is None else os_name
    home = Path.home() if home is None else home
    if platform == "darwin":
        claude = home / "Library" / "Application Support" / "Claude" / "claude_desktop_config.json"
    elif os_name == "nt":
        appdata = os.environ.get("APPDATA")
        if not appdata:
            raise RuntimeError("APPDATA is required to configure Claude Desktop on Windows")
        claude = path_cls(appdata) / "Claude" / "claude_desktop_config.json"
    else:
        claude = home / ".config" / "Claude" / "claude_desktop_config.json"
    config_root = os.environ.get("XDG_CONFIG_HOME")
    generic_root = path_cls(config_root) if config_root else home / ".config"
    return {
        "generic": generic_root / "bioimagingmcp" / "mcp.json",
        "claude-desktop": claude,
    }


def _server_configs(names: list[str]) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for name in names:
        entry = get_server(name)
        if not entry.get("installable"):
            raise SystemExit(f"{name} is not installable (status: {entry.get('status')})")
        transport = resolve_transport_entry(entry, client="default")
        key = f"bioimagingmcp_{name}"
        if transport == "stdio":
            result[key] = {"command": resolve_command(entry["command"]), "args": list(entry.get("args", []))}
        elif transport == "streamable-http":
            endpoint = entry.get("endpoint")
            if not isinstance(endpoint, str) or not endpoint.strip():
                raise SystemExit(f"{name} declares streamable-http but has no HTTP endpoint")
            result[key] = {"url": endpoint.strip()}
        else:
            raise SystemExit(f"{name} declares unsupported client configuration transport: {transport}")
    return result


def _atomic_write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    mode = (path.stat().st_mode & 0o777) if path.exists() else 0o600
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    tmp = Path(tmp_name)
    try:
        os.fchmod(fd, mode)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            tmp.unlink()
        except FileNotFoundError:
            pass
        raise


def _write_json(path: Path, servers: dict[str, dict[str, Any]]) -> None:
    data: dict[str, Any] = {}
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise RuntimeError(f"Invalid JSON configuration: {path}")
    block = data.setdefault("mcpServers", {})
    if not isinstance(block, dict):
        raise RuntimeError(f"Invalid mcpServers object: {path}")
    block.update(servers)
    _atomic_write_text(path, json.dumps(data, indent=2) + "\n")


def _write_codex(path: Path, servers: dict[str, dict[str, Any]]) -> None:
    existing = path.read_text(encoding="utf-8") if path.exists() else ""
    for name, cfg in servers.items():
        if "url" in cfg:
            block = f'[mcp_servers.{name}]\nurl = {json.dumps(cfg["url"])}\n'
        else:
            args = "[" + ", ".join(json.dumps(x) for x in cfg.get("args", [])) + "]"
            block = f'[mcp_servers.{name}]\ncommand = {json.dumps(cfg["command"])}\nargs = {args}\n'
        pattern = re.compile(rf"(?ms)^\[mcp_servers\.{re.escape(name)}\]\n.*?(?=^\[|\Z)")
        if pattern.search(existing):
            existing = pattern.sub(block, existing, count=1)
        else:
            if existing and not existing.endswith("\n"):
                existing += "\n"
            existing += "\n" + block
    _atomic_write_text(path, existing.rstrip() + "\n")


def _verify_client_config(client: str, path: Path, servers: dict[str, dict[str, Any]]) -> None:
    """Verify that a client config contains the exact registry-derived BioImagingMCP block."""
    if client == "codex":
        text = path.read_text(encoding="utf-8")
        for name, cfg in servers.items():
            section = f"[mcp_servers.{name}]"
            start = text.find(section)
            if start < 0:
                raise RuntimeError(f"Missing {section} in {path}")
            end = text.find("\n[", start + len(section))
            block = text[start:] if end < 0 else text[start:end]
            if "url" in cfg:
                expected = f"url = {json.dumps(cfg['url'])}"
            else:
                args = "[" + ", ".join(json.dumps(x) for x in cfg.get("args", [])) + "]"
                expected = (
                    f"command = {json.dumps(cfg['command'])}\n"
                    f"args = {args}"
                )
            if expected not in block:
                raise RuntimeError(f"Registry-derived configuration mismatch for {name} in {path}")
        return

    data = json.loads(path.read_text(encoding="utf-8"))
    block = data.get("mcpServers")
    if not isinstance(block, dict):
        raise RuntimeError(f"Invalid mcpServers object: {path}")
    for name, cfg in servers.items():
        if block.get(name) != cfg:
            raise RuntimeError(f"Registry-derived configuration mismatch for {name} in {path}")


def _configure_clients(targets: list[tuple[str, Path]], servers: dict[str, dict[str, Any]]) -> None:
    """Write all client configs as one transaction, restoring prior files on failure."""
    snapshots: dict[Path, tuple[bool, bytes, int]] = {}
    for _, path in targets:
        if path in snapshots:
            continue
        if path.exists():
            snapshots[path] = (True, path.read_bytes(), path.stat().st_mode & 0o777)
        else:
            snapshots[path] = (False, b"", 0)
    try:
        for client, path in targets:
            if client == "codex":
                _write_codex(path, servers)
            else:
                _write_json(path, servers)
            _verify_client_config(client, path, servers)
            print(f"configured {path}")
    except BaseException:
        for path, (existed, content, mode) in snapshots.items():
            try:
                if existed:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    _atomic_write_text(path, content.decode("utf-8"))
                    os.chmod(path, mode)
                elif path.exists():
                    path.unlink()
            except OSError:
                pass
        raise


def _missing_dependencies(entry: dict[str, Any]) -> list[str]:
    missing: list[str] = []
    for module in entry.get("dependencies", []):
        if importlib.util.find_spec(module) is None:
            missing.append(module)
    return missing


def _install_extra(entry: dict[str, Any]) -> bool:
    extra = entry.get("package_extra")
    missing = _missing_dependencies(entry)
    if not extra or not missing:
        return False
    distribution = entry.get("distribution", "bioimagingmcp")
    spec = f"{distribution}[{extra}]"
    if distribution == "bioimagingmcp":
        spec = f"{spec} @ {REPOSITORY}"
    print(f"Installing {spec} for missing dependencies: {', '.join(missing)}")
    subprocess.run([sys.executable, "-m", "pip", "install", spec], check=True)
    return True


def _install_selected(names: list[str], *, dry_run: bool = False) -> None:
    for name in names:
        entry = get_server(name)
        if dry_run:
            missing = _missing_dependencies(entry)
            extra = entry.get("package_extra")
            if extra and missing:
                print(f"would install bioimagingmcp[{extra}] for {name}: {', '.join(missing)}")
            continue
        _install_extra(entry)


def _verify_installed(names: list[str]) -> int:
    """Verify each installed server against prerequisites and live MCP discovery."""
    failures = 0
    for name in names:
        result = assess_server(name)
        print(json.dumps(result, indent=2, sort_keys=True))
        if result["status"] != "ready":
            failures += 1
    return failures


def _client_targets(clients: list[str]) -> list[tuple[str, Path]]:
    targets: list[tuple[str, Path]] = []
    paths = _client_paths()
    for client in clients:
        if client == "codex":
            path = Path.home() / ".codex" / "config.toml"
        elif client == "claude-code":
            path = Path.home() / ".claude.json"
        else:
            path = paths.get(client)
        if path is None:
            raise SystemExit(f"Unsupported client: {client}")
        targets.append((client, path))
    return targets


def _server_targets(names: list[str]) -> list[str]:
    """Validate all requested servers before any dependency installation."""
    for name in names:
        try:
            entry = get_server(name)
        except ValueError as exc:
            raise SystemExit(str(exc)) from exc
        if not entry.get("installable"):
            raise SystemExit(f"{name} is not installable (status: {entry.get('status')})")
    return names


def _installation_plan(names: list[str], targets: list[tuple[str, Path]]) -> dict[str, Any]:
    """Build a deterministic, side-effect-free installer plan from registry truth."""
    servers: list[dict[str, Any]] = []
    for name in names:
        entry = get_server(name)
        servers.append({
            "name": name,
            "status": entry["status"],
            "transport": resolve_transport_entry(entry, client="default"),
            "endpoint": entry.get("endpoint"),
            "distribution": entry.get("distribution", "bioimagingmcp"),
            "package_extra": entry.get("package_extra"),
            "missing_dependencies": _missing_dependencies(entry),
            "command": entry["command"],
            "args": list(entry.get("args", [])),
        })
    return {
        "product": load_registry()["product"],
        "servers": servers,
        "clients": [{"name": client, "path": str(path)} for client, path in targets],
        "configuration": _server_configs(names),
    }


def cmd_list(_: argparse.Namespace) -> int:
    print(f"BioImagingMCP {__version__}\n")
    print(f"{'server':16} {'status':12} {'transport':22} description")
    print("-" * 100)
    for entry in load_registry()["servers"]:
        status = "installable" if entry.get("installable") else entry.get("status", "unknown")
        transport = ",".join(entry.get("transport", [])) or "none"
        print(f"{entry['name']:16} {status:12} {transport:22} {entry['description']}")
    return 0


def cmd_catalog(args: argparse.Namespace) -> int:
    try:
        result = catalog(args.server)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


def cmd_tools(args: argparse.Namespace) -> int:
    tools = discover_tools(args.server, transport=args.transport)
    print(json.dumps(tools, indent=2, sort_keys=True))
    return 0


def cmd_discover(args: argparse.Namespace) -> int:
    result = discovery_snapshot(args.server, transport=args.transport)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    result = validate_server(args.server, transport=args.transport)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["ok"] else 1


def cmd_assess(args: argparse.Namespace) -> int:
    if not args.all and not args.server:
        raise SystemExit("assess requires a server id or --all")
    names = [entry["name"] for entry in installable_servers()] if args.all else [args.server]
    if args.all and not names:
        raise SystemExit("No installable BioImagingMCP servers available for assessment")
    results = [assess_server(name) for name in names]
    if args.all:
        print(json.dumps(results, indent=2, sort_keys=True))
        return 0 if all(result["status"] == "ready" for result in results) else 1
    result = results[0]
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["status"] == "ready" else 1


def cmd_lifecycle(args: argparse.Namespace) -> int:
    try:
        result = snapshot(args.server)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


def cmd_call(args: argparse.Namespace) -> int:
    arguments = json_arguments(args.arguments)
    if args.verify:
        readiness = assess_server(args.server)
        print(json.dumps(readiness, indent=2, sort_keys=True))
        if readiness["status"] != "ready":
            return 1
    result = call_tool(args.server, args.tool, arguments, transport=args.transport)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 1 if result.get("is_error") else 0


def _pick_servers() -> list[str]:
    """Interactive wizard: choose servers and record local software paths."""
    entries = installable_servers()
    for number, entry in enumerate(entries, 1):
        print(f"{number:3}. {entry['name']:12} {entry['description']}")
    answer = input("Servers to set up (numbers or names, comma separated; Enter for all): ").strip()
    if not answer:
        names = [entry["name"] for entry in entries]
    else:
        names = []
        for token in (part.strip() for part in answer.split(",") if part.strip()):
            if token.isdigit():
                if not 1 <= int(token) <= len(entries):
                    raise SystemExit(f"No server number {token}")
                token = entries[int(token) - 1]["name"]
            names.append(token)
    for name, key, prompt in (
        ("imagej", "BIOIMAGINGMCP_IMAGEJ_EXECUTABLE", "Path to the ImageJ/Fiji executable"),
        ("blastplus", "BIOIMAGINGMCP_BLAST_BIN", "Folder holding the BLAST+ programs"),
    ):
        if name in names:
            value = input(f"{prompt} (Enter to skip): ").strip().strip('"')
            if value:
                if not Path(value).expanduser().exists():
                    raise SystemExit(f"Path does not exist: {value}")
                set_value("servers", key, str(Path(value).expanduser()))
    return names


def cmd_agent(args: argparse.Namespace) -> int:
    from bioimagingmcp import agent

    apply_saved_config()
    folder = Path(args.folder).expanduser().resolve()
    if not folder.is_dir():
        raise SystemExit(f"Not a folder: {args.folder}")
    # Without an explicit setting, the agent reads only the folder it was pointed at.
    os.environ.setdefault("BIOIMAGINGMCP_ALLOWED_PATHS", str(folder))
    groups = None
    if args.servers:
        from bioimagingmcp_servers import suite

        try:
            groups = suite.select_families(args.servers)
        except ValueError as exc:
            raise SystemExit(str(exc)) from exc
    try:
        provider = agent.make_provider(args.provider, args.base_url)
        if not agent.is_local(provider.config.base_url):
            print(f"Note: questions, file paths and tool results go to {provider.config.base_url}", file=sys.stderr)
        model = args.model or os.getenv("BIOIMAGINGMCP_LLM_MODEL") or agent.pick_model(provider)
    except (RuntimeError, ValueError) as exc:
        hint = "\nFor a free local model, install Ollama from https://ollama.com, then run: ollama pull qwen3"
        raise SystemExit(f"{exc}{hint if args.provider == 'ollama' else ''}") from exc

    def approve(name: str, arguments: dict[str, Any]) -> bool:
        if args.yes:
            return True
        if not sys.stdin.isatty():
            return False
        return input(f"Allow {name} {json.dumps(arguments)}? [y/N] ").strip().lower() == "y"

    def show(step: Any) -> None:
        mark = "failed" if step.failed else "ok"
        print(f"  {step.tool} {json.dumps(step.arguments)} ... {mark}", file=sys.stderr)

    report = Path(args.report).expanduser().resolve() if args.report else None
    runs: list[Any] = []
    history: list[dict[str, Any]] = []

    def ask(question: str) -> None:
        try:
            run = asyncio.run(agent.run_agent(
                question, provider, model, folder=str(folder), groups=groups, approve=approve,
                on_step=show, max_steps=args.max_steps, history=history))
        except (RuntimeError, ValueError) as exc:
            raise SystemExit(str(exc)) from exc
        runs.append(run)
        print(run.answer)
        if report:
            report.write_text(agent.report_markdown(runs), encoding="utf-8")

    print(f"Model: {model}. Folder: {folder}", file=sys.stderr)
    if args.question:
        ask(" ".join(args.question))
        return 0
    print("Ask a question, or press Enter on an empty line to quit.", file=sys.stderr)
    while True:
        try:
            question = input("> ").strip()
        except (EOFError, KeyboardInterrupt):
            return 0
        if not question:
            return 0
        ask(question)


def cmd_demo(args: argparse.Namespace) -> int:
    from bioimagingmcp.demo import write_demo

    try:
        written = write_demo(args.folder)
    except (FileExistsError, OSError) as exc:
        raise SystemExit(str(exc)) from exc
    for path in written:
        print(f"wrote {path}")
    print(f'\nTry: bioimagingmcp agent --folder {args.folder} "What is in this folder, and how many objects are in the image?"')
    return 0


def cmd_skills(args: argparse.Namespace) -> int:
    from bioimagingmcp.skills import install_skills, load_skills

    if args.action == "list":
        for skill in load_skills():
            print(f"{skill.name:24} {skill.description}")
        return 0
    for path in install_skills(args.dir):
        print(f"wrote {path}")
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    from bioimagingmcp_servers import suite

    try:
        suite.select_families(args.servers)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    suite.main(args.transport, args.servers, args.host, args.port)
    return 0


def _install_unified(args: argparse.Namespace) -> int:
    """Write one client entry that runs every tool through `bioimagingmcp serve`."""
    entry: dict[str, Any] = {"command": resolve_command("bioimagingmcp"), "args": ["serve"]}
    if args.servers:
        from bioimagingmcp_servers import suite

        try:
            suite.select_families(args.servers)
        except ValueError as exc:
            raise SystemExit(str(exc)) from exc
        entry["args"] += ["--servers", args.servers]
    clients = [c.strip() for c in args.clients.split(",") if c.strip() and c.strip() != "none"]
    targets = _client_targets(clients)
    servers = {"bioimagingmcp": entry}
    if args.dry_run or args.plan:
        for client, path in targets:
            print(json.dumps({"client": client, "path": str(path), "mcpServers": servers}, indent=2))
        return 0
    _configure_clients(targets, servers)
    return 0


def cmd_install(args: argparse.Namespace) -> int:
    if getattr(args, "unified", False):
        return _install_unified(args)
    interactive = not (args.all or args.servers or args.yes or args.plan or args.dry_run) and sys.stdin.isatty()
    if args.all:
        names = [entry["name"] for entry in installable_servers()]
    elif args.servers:
        names = [s.strip() for s in args.servers.split(",") if s.strip()]
    elif interactive:
        names = _pick_servers()
    else:
        names = [entry["name"] for entry in installable_servers()]
    if not names:
        raise SystemExit("No installable BioImagingMCP servers selected")
    _server_targets(names)
    if interactive and args.clients == "generic":
        args.clients = input("MCP clients (claude-desktop, claude-code, codex, generic, none) [generic]: ").strip() or "generic"
    clients = [c.strip() for c in args.clients.split(",") if c.strip() and c.strip() != "none"]
    targets = _client_targets(clients)
    if getattr(args, "plan", False):
        print(json.dumps(_installation_plan(names, targets), indent=2, sort_keys=True))
        return 0
    _install_selected(names, dry_run=args.dry_run)
    if args.verify and not args.dry_run:
        failures = _verify_installed(names)
        if failures:
            return 1
    servers = _server_configs(names)
    for client, path in targets:
        if args.dry_run:
            print(json.dumps({"client": client, "path": str(path), "mcpServers": servers}, indent=2))
    if not args.dry_run:
        _configure_clients(targets, servers)
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    results = diagnose(args.server)
    failures = 0
    for result in results:
        ok = bool(result["ok"])
        status = "OK" if ok else "MISSING"
        detail = str(result["command"])
        missing = list(result["missing_dependencies"])
        config = list(result["missing_configuration"])
        if missing:
            detail += f" | dependencies: {', '.join(missing)}"
        if config:
            detail += f" | config: {', '.join(config)}"
        print(f"{str(result['name']):18} {status:8} {detail}")
        failures += int(not ok)
    return 1 if failures else 0


def _run_environment(entry: dict[str, Any]) -> dict[str, str]:
    """Expose only registry-declared environment variables to a launched server."""
    configured = entry.get("config", [])
    if not isinstance(configured, list) or not all(isinstance(name, str) for name in configured):
        raise SystemExit(f"{entry.get('name', '<unknown>')} has invalid environment configuration")
    env = {"PATH": os.environ.get("PATH", "")}
    for name in (*BASE_ENV, *configured):
        if name in os.environ:
            env[name] = os.environ[name]
    return env


def cmd_run(args: argparse.Namespace) -> int:
    apply_saved_config()
    entry = get_server(args.server)
    status = entry.get("status")
    if status in {"planned", "deprecated"}:
        raise SystemExit(f"{args.server} is {status} and cannot be launched")
    if not entry.get("installable") and not entry.get("external"):
        raise SystemExit(f"{args.server} is not installable or external (status: {status})")
    if args.verify:
        readiness = assess_server(args.server)
        print(json.dumps(readiness, indent=2, sort_keys=True))
        if readiness["status"] != "ready":
            return 1
    command = entry.get("command")
    if not isinstance(command, str) or not command.strip():
        raise SystemExit(f"{args.server} has no executable command")
    command = resolve_command(command)
    declared_args = entry.get("args", [])
    if not isinstance(declared_args, list) or not all(isinstance(arg, str) for arg in declared_args):
        raise SystemExit(f"{args.server} has invalid command arguments")
    if shutil.which(command) is None:
        raise SystemExit(f"Command not found: {command}. Run `bioimagingmcp doctor --server {args.server}`.")
    return subprocess.run(
        [command, *declared_args, *args.extra],
        check=False,
        env=_run_environment(entry),
    ).returncode


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="bioimagingmcp", description="MCP servers and adapters for scientific software")
    parser.add_argument("--version", action="version", version=f"BioImagingMCP {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("agent", help="ask questions about your files with a free local model")
    p.add_argument("question", nargs="*", help="omit for a chat session")
    p.add_argument("--folder", default=".", help="folder with your data (default: current folder)")
    p.add_argument("--provider", choices=["ollama", "openai-compatible", "vllm"], default="ollama")
    p.add_argument("--model", help="default: the first model the endpoint lists")
    p.add_argument("--base-url")
    p.add_argument("--servers", help="limit the tool groups, for example bioimage,sequence")
    p.add_argument("--report", help="write a Markdown record of every step to this file")
    p.add_argument("--max-steps", type=int, default=12)
    p.add_argument("--yes", action="store_true", help="approve actions that write or run code")
    p.set_defaults(func=cmd_agent)
    p = sub.add_parser("demo", help="write small example files to try")
    p.add_argument("folder", nargs="?", default="bioimaging-demo")
    p.set_defaults(func=cmd_demo)
    p = sub.add_parser("skills", help="workflow guides for AI assistants")
    p.add_argument("action", choices=["list", "install"])
    p.add_argument("--dir", default="~/.claude/skills")
    p.set_defaults(func=cmd_skills)
    p = sub.add_parser("serve", help="run one MCP server that exposes every tool")
    p.add_argument("--servers", help="comma separated server ids to include (default: all)")
    p.add_argument("--transport", choices=["stdio", "streamable-http"], default="stdio")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8000)
    p.set_defaults(func=cmd_serve)
    p = sub.add_parser("list", help="list registered servers, transports and lifecycle state")
    p.set_defaults(func=cmd_list)
    p = sub.add_parser("catalog", help="emit the registry-authoritative server discovery catalog")
    p.add_argument("server", nargs="?", help="registered server id; omit to show the full catalog")
    p.set_defaults(func=cmd_catalog)
    p = sub.add_parser("tools", help="discover MCP tools exposed by a registered server")
    p.add_argument("server")
    p.add_argument("--transport", choices=("stdio", "streamable-http"), default="stdio")
    p.set_defaults(func=cmd_tools)
    p = sub.add_parser("discover", help="discover live MCP tools with registry and transport provenance")
    p.add_argument("server")
    p.add_argument("--transport", choices=("stdio", "streamable-http"), default=None, help="select a transport; default resolves the registry declaration")
    p.set_defaults(func=cmd_discover)
    p = sub.add_parser("validate", help="compare registry-declared tools with live MCP discovery")
    p.add_argument("server")
    p.add_argument("--transport", choices=("stdio", "streamable-http"), default=None, help="require this transport; default resolves the registry declaration")
    p.set_defaults(func=cmd_validate)
    p = sub.add_parser("assess", help="make a read-only readiness decision from registry and live MCP evidence")
    p.add_argument("server", nargs="?", help="registered server id; omit when using --all")
    p.add_argument("--all", action="store_true", help="assess every installable server from the registry")
    p.set_defaults(func=cmd_assess)
    p = sub.add_parser("lifecycle", help="show registry-authoritative server lifecycle state")
    p.add_argument("server", nargs="?", help="registered server id; omit to show the full registry snapshot")
    p.set_defaults(func=cmd_lifecycle)
    p = sub.add_parser("call", help="call a registry-declared MCP tool on a registered server")
    p.add_argument("server")
    p.add_argument("tool")
    p.add_argument("--arguments", default="{}", help="JSON object containing tool arguments")
    p.add_argument("--transport", choices=("stdio", "streamable-http"), default=None, help="select a transport; default resolves the registry declaration")
    p.add_argument("--verify", action="store_true", help="require a live ready assessment before execution")
    p.set_defaults(func=cmd_call)
    p = sub.add_parser("install", help="install selected integration dependencies and configure MCP clients")
    p.add_argument("--servers", help="comma separated server ids; default is all installable servers")
    p.add_argument("--all", action="store_true", help="select every installable server")
    p.add_argument("--clients", default="generic", help="generic, claude-desktop, claude-code, codex, or none")
    p.add_argument("--unified", action="store_true", help="configure one server that exposes every tool")
    p.add_argument("--yes", "-y", action="store_true", help="do not prompt; select every installable server unless --servers is given")
    p.add_argument("--dry-run", action="store_true", help="show dependency and configuration changes without writing")
    p.add_argument("--plan", action="store_true", help="emit a deterministic JSON install plan without changing the system")
    p.add_argument("--verify", action="store_true", help="perform live MCP readiness checks before client configuration")
    p.set_defaults(func=cmd_install)
    p = sub.add_parser("doctor", help="check registered server commands and declared dependencies")
    p.add_argument("--server")
    p.set_defaults(func=cmd_doctor)
    p = sub.add_parser("run", help="launch a registered MCP server over stdio")
    p.add_argument("server")
    p.add_argument("--verify", action="store_true", help="require a live ready assessment before launch")
    p.add_argument("extra", nargs=argparse.REMAINDER)
    p.set_defaults(func=cmd_run)
    p = sub.add_parser("config", help="inspect or edit persistent BioImagingMCP configuration")
    cfg = p.add_subparsers(dest="config_command", required=True)
    q = cfg.add_parser("show")
    q.set_defaults(func=lambda _: print(show_config()) or 0)
    q = cfg.add_parser("set")
    q.add_argument("section_key")
    q.add_argument("value")

    def _set(args: argparse.Namespace) -> int:
        if "." not in args.section_key:
            raise SystemExit("expected section.key")
        section, key = args.section_key.split(".", 1)
        set_value(section, key, args.value)
        return 0

    q.set_defaults(func=_set)
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main(argv=None))
