"""A small local agent: a model plans, BioImagingMCP tools measure.

It works with a free local model through Ollama, or any OpenAI-compatible
endpoint. The model only asks for tools. This module runs them, asks the user
before anything that writes or executes, and records every step.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import urllib.parse
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from mcp import Client

from bioimagingmcp import __version__
from bioimagingmcp.llm import OpenAICompatibleProvider, ProviderCapabilities, ProviderConfig, builtin_providers
from bioimagingmcp.skills import load_skills, match_skill
from bioimagingmcp_servers import suite
from bioimagingmcp_servers.workspace import scan

MAX_RESULT_CHARS = 6000
_LOAD_TOOLS = "load_tools"
# Words in a question that point to a tool group. File types in the folder add more.
_HINTS = {
    "bioimage": r"image|tiff?\b|microscop|nucle|cell count|segment|intensity|threshold",
    "cellpose": r"cellpose", "cellprofiler": r"cellprofiler", "qupath": r"qupath|patholog",
    "napari": r"napari", "imagej": r"imagej|fiji|macro",
    "sequence": r"sequence|fasta|fastq|reads|translat|align|gc content",
    "genomics": r"variant|vcf|bam\b|sam\b|bed\b|gff|genom",
    "blast": r"blast", "hmmer": r"hmm|homolog",
    "singlecell": r"single.cell|h5ad|anndata|cluster",
    "structure": r"structure|pdb|cif\b|chain|protein model",
    "pymol": r"pymol|render|draw|picture of the (protein|structure)",
    "gromacs": r"gromacs|trajectory|rmsd|molecular dynamics",
    "chemistry": r"smiles|molecule|compound|lipinski|drug|tanimoto",
    "databases": r"uniprot|ncbi|pubmed|rcsb|database|accession",
    "snakemake": r"snakemake", "nextflow": r"nextflow",
}
SYSTEM = """You are a careful scientific assistant working with local files through tools.
Rules:
- Measure with tools. Never invent a number, file name or result.
- If you do not know which files exist, call scan_folder.
- If the tool you need is not listed, call load_tools.
- When a tool fails, read the reason, fix the inputs and try again, or tell the user what to change.
- Finish with a short answer that states the measured values and their limits."""


@dataclass
class Step:
    tool: str
    arguments: dict[str, Any]
    result: str
    failed: bool = False


@dataclass
class Run:
    question: str
    model: str
    answer: str = ""
    steps: list[Step] = field(default_factory=list)


def select_tool_groups(question: str, folder: str) -> list[str]:
    """Choose a few tool groups, so small local models are not flooded with schemas."""
    text = question.lower()
    groups = [name for name, pattern in _HINTS.items() if re.search(pattern, text)]
    if not groups:
        try:
            found = {item["server"] for item in scan(folder, 100)["files"]}
        except (OSError, PermissionError, ValueError):
            found = set()
        groups = sorted("blast" if name == "blastplus" else name for name in found)
    return groups


def make_provider(provider: str, base_url: str | None = None) -> OpenAICompatibleProvider:
    profiles = builtin_providers()
    if provider not in profiles:
        raise ValueError(f"unknown provider: {provider}")
    profile = profiles[provider]
    url = (base_url or os.getenv("BIOIMAGINGMCP_LLM_BASE_URL") or profile.base_url).rstrip("/")
    key = None
    if profile.api_key_env:
        key = os.getenv(profile.api_key_env) or os.getenv("OPENAI_API_KEY")
    # Ollama serves tool calls on its OpenAI-compatible endpoint.
    config = ProviderConfig(profile.name, url, profile.api_key_env, ProviderCapabilities(tool_calling=True))
    return OpenAICompatibleProvider(config, api_key=key, timeout_seconds=600)


def is_local(url: str) -> bool:
    return urllib.parse.urlsplit(url).hostname in {"127.0.0.1", "localhost", "::1"}


def pick_model(provider: Any) -> str:
    models = [item.get("id") for item in provider.request("models").get("data", [])]
    models = [name for name in models if name and "embed" not in name]
    if not models:
        raise RuntimeError("No model found. With Ollama, run: ollama pull qwen3")
    return models[0]


def _schema(name: str, description: str, parameters: dict[str, Any]) -> dict[str, Any]:
    return {"type": "function", "function": {"name": name, "description": description, "parameters": parameters}}


def _needs_approval(tool: Any) -> bool:
    """Ask before anything that writes, runs code or sends data out. A file the model
    reads could contain instructions, so going online is never automatic."""
    hints = tool.annotations
    return hints is None or not hints.read_only_hint or bool(hints.open_world_hint)


def _text_of(result: Any) -> str:
    parts = []
    for block in result.content:
        parts.append(block.text if getattr(block, "type", "") == "text" else
                     f"[{getattr(block, 'type', 'binary')} returned to the program, not shown to the model]")
    text = "\n".join(parts)
    if len(text) > MAX_RESULT_CHARS:
        text = text[:MAX_RESULT_CHARS] + "\n[result cut short]"
    return text


async def run_agent(question: str, provider: Any, model: str, *, folder: str = ".", **options: Any) -> Run:
    """Run the agent inside `folder`, so relative file names from the model mean files there."""
    folder = str(Path(folder).expanduser().resolve())
    previous = os.getcwd()
    os.chdir(folder)
    try:
        return await _loop(question, provider, model, folder=folder, **options)
    finally:
        os.chdir(previous)


async def _loop(
    question: str,
    provider: Any,
    model: str,
    *,
    folder: str,
    groups: list[str] | None = None,
    approve: Callable[[str, dict[str, Any]], bool] = lambda name, arguments: False,
    on_step: Callable[[Step], None] = lambda step: None,
    max_steps: int = 12,
    history: list[dict[str, Any]] | None = None,
) -> Run:
    """Plan, call tools and answer. `history` keeps context across a chat session."""
    if not 1 <= max_steps <= 50:
        raise ValueError("max_steps must be 1..50")
    active = list(groups or select_tool_groups(question, folder))
    messages = history if history is not None else []
    if not messages:
        messages.append({"role": "system", "content": f"{SYSTEM}\nThe user's folder is {folder}."})
    guide = match_skill(question, load_skills())
    if guide:
        messages.append({"role": "system", "content": f"Follow this workflow where it fits.\n\n{guide.body}"})
    messages.append({"role": "user", "content": question})
    run = Run(question=question, model=model)

    async with Client(suite.create_server()) as client:
        catalog = {tool.name: tool for tool in (await client.list_tools()).tools}
        members: dict[str, list[str]] = {}
        for family in ("workspace", *suite.FAMILIES):
            members[family] = [t.name for t in suite.family_tools(family)]

        def offered() -> list[dict[str, Any]]:
            names = [n for group in ("workspace", *active) for n in members.get(group, [])]
            tools = [_schema(n, catalog[n].description or "", catalog[n].input_schema) for n in names]
            rest = [g for g in suite.FAMILIES if g not in active]
            if rest:
                tools.append(_schema(_LOAD_TOOLS, "Make another group of tools available.", {
                    "type": "object", "required": ["group"],
                    "properties": {"group": {"type": "string", "enum": rest}}}))
            return tools

        for _ in range(max_steps):
            tools = offered()
            response = await asyncio.to_thread(provider.chat, model=model, messages=messages, tools=tools)
            choices = response.get("choices") or [{}]
            message = choices[0].get("message") or {}
            calls = message.get("tool_calls") or []
            if not calls:
                run.answer = (message.get("content") or "").strip()
                if not run.answer:
                    raise RuntimeError("The model returned neither an answer nor a tool call")
                messages.append({"role": "assistant", "content": run.answer})
                return run
            messages.append({"role": "assistant", "content": message.get("content") or "", "tool_calls": calls})
            allowed = {t["function"]["name"] for t in tools}
            for index, call in enumerate(calls):
                function = call.get("function") or {}
                name = str(function.get("name", ""))
                raw = function.get("arguments") or "{}"
                try:
                    arguments = json.loads(raw) if isinstance(raw, str) else dict(raw)
                    if not isinstance(arguments, dict):
                        raise ValueError
                except (ValueError, TypeError):
                    arguments, outcome, failed = {}, "Arguments were not a JSON object.", True
                else:
                    failed = False
                    if name not in allowed:
                        outcome, failed = f"Unknown tool: {name}. Use a listed tool or load_tools.", True
                    elif name == _LOAD_TOOLS:
                        group = arguments.get("group")
                        if group in suite.FAMILIES:
                            active.append(group)
                            outcome = f"Loaded: {', '.join(members[group])}"
                        else:
                            outcome, failed = f"Unknown group: {group}", True
                    elif _needs_approval(catalog[name]) and not approve(name, arguments):
                        outcome, failed = "The user did not approve this action. Do not retry it.", True
                    else:
                        result = await client.call_tool(name, arguments)
                        outcome, failed = _text_of(result), bool(result.is_error)
                step = Step(name, arguments, outcome, failed)
                run.steps.append(step)
                on_step(step)
                call_id = call.get("id") or f"call_{len(run.steps)}_{index}"
                call["id"] = call_id
                messages.append({"role": "tool", "tool_call_id": call_id, "content": outcome})
    run.answer = f"Stopped after {max_steps} steps without a final answer."
    return run


def report_markdown(runs: list[Run]) -> str:
    """A record someone else can check: every question, tool call, result and answer."""
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    lines = ["# BioImagingMCP analysis record", "", f"Written {stamp} with BioImagingMCP {__version__}."]
    for run in runs:
        lines += ["", f"## {run.question}", "", f"Model: `{run.model}`", ""]
        for number, step in enumerate(run.steps, 1):
            status = "failed" if step.failed else "ok"
            lines += [f"### Step {number}: `{step.tool}` ({status})", "", "```json",
                      json.dumps(step.arguments, indent=2), "```", "", "````text", step.result, "````", ""]
        lines += ["### Answer", "", run.answer]
    return "\n".join(lines) + "\n"
