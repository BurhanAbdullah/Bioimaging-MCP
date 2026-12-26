"""The agent loop with a scripted model and real tools."""
import asyncio
import json
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from bioimagingmcp import agent, cli
from bioimagingmcp.demo import write_demo
from bioimagingmcp.skills import install_skills, load_skills
from bioimagingmcp_servers import suite


def call(name, arguments, call_id="c1"):
    return {"id": call_id, "type": "function", "function": {"name": name, "arguments": json.dumps(arguments)}}


class Script:
    """A model that replays fixed turns and records what it was sent."""

    def __init__(self, *turns):
        self.turns, self.seen = list(turns), []

    def chat(self, *, model, messages, tools):
        self.seen.append(([dict(m) for m in messages], [t["function"]["name"] for t in tools]))
        turn = self.turns.pop(0)
        message = {"content": turn} if isinstance(turn, str) else {"content": None, "tool_calls": turn}
        return {"choices": [{"message": message}]}


@pytest.fixture
def demo(tmp_path, monkeypatch):
    monkeypatch.setenv("BIOIMAGINGMCP_ALLOWED_PATHS", str(tmp_path))
    write_demo(tmp_path)
    return tmp_path


def run(model, demo, question="Summarize the variants", **options):
    return asyncio.run(agent.run_agent(question, model, "scripted", folder=str(demo), **options))


def test_agent_scans_measures_and_answers(demo):
    model = Script([call("scan_folder", {"path": str(demo)})],
                   [call("variant_summary", {"path": str(demo / "variants.vcf")})], "Four variants.")
    result = run(model, demo)
    assert result.answer == "Four variants."
    assert [step.failed for step in result.steps] == [False, False]
    assert "nuclei.tif" in result.steps[0].result
    messages, tools = model.seen[0]
    assert "variant_summary" in tools and "gromacs_rmsd" not in tools
    assert any("Review a VCF" in m["content"] for m in messages)
    assert "analysis record" in agent.report_markdown([result])


def test_relative_names_mean_files_in_the_chosen_folder(demo, monkeypatch):
    monkeypatch.chdir(demo.parent)
    model = Script([call("scan_folder", {})], [call("variant_summary", {"path": "variants.vcf"})], "ok")
    result = run(model, demo)
    assert [step.failed for step in result.steps] == [False, False], [s.result for s in result.steps]
    assert "nuclei.tif" in result.steps[0].result


def test_demo_image_has_six_objects(demo):
    model = Script([call("measure_objects", {"path": str(demo / "nuclei.tif")})], "done")
    result = run(model, demo, "Count the nuclei in the image")
    assert not result.steps[0].failed, result.steps[0].result
    assert json.loads(result.steps[0].result)["object_count"] == 6


def test_agent_loads_more_tools_and_reads_failure_reasons(demo):
    model = Script([call("load_tools", {"group": "chemistry"})],
                   [call("molecule_descriptors", {"smiles": "CCO"})],
                   [call("variant_summary", {"path": "/etc/hostname"})], "ok")
    result = run(model, demo)
    assert "molecule_descriptors" in model.seen[1][1]
    assert result.steps[1].failed is False
    assert result.steps[2].failed and "allowed roots" in result.steps[2].result


@pytest.mark.parametrize("approved", [False, True])
def test_actions_that_run_code_need_approval(demo, monkeypatch, approved):
    monkeypatch.delenv("BIOIMAGINGMCP_ALLOW_CODE_EXECUTION", raising=False)
    asked = []
    model = Script([call("snakemake_run", {"snakefile": "x", "workdir": str(demo)})], "ok")
    result = run(model, demo, "run snakemake", approve=lambda name, _: asked.append(name) or approved)
    assert asked == ["snakemake_run"]
    # Approval does not replace the server's own opt-in.
    expected = "ALLOW_CODE_EXECUTION" if approved else "did not approve"
    assert result.steps[0].failed and expected in result.steps[0].result


def test_agent_stops_at_the_step_limit(demo):
    model = Script([call("scan_folder", {})], [call("scan_folder", {})])
    assert "Stopped after 2 steps" in run(model, demo, max_steps=2).answer


def test_cli_agent_talks_to_an_openai_compatible_endpoint(demo, monkeypatch, capsys):
    replies = [{"tool_calls": [call("sequence_stats", {"path": str(demo / "reads.fastq"), "file_format": "fastq"})]},
               {"content": "Two reads."}]

    class Handler(BaseHTTPRequestHandler):
        def send(self, body):
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(body).encode())

        def do_GET(self):
            self.send({"data": [{"id": "fake-model"}]})

        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            self.send({"choices": [{"message": replies.pop(0)}]})

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        report = demo / "record.md"
        code = cli.main(["agent", "--folder", str(demo), "--base-url", f"http://127.0.0.1:{server.server_port}/v1",
                         "--report", str(report), "check", "the", "reads"])
    finally:
        server.shutdown()
        server.server_close()
    assert code == 0 and "Two reads." in capsys.readouterr().out
    assert "`sequence_stats` (ok)" in report.read_text()


def test_skills_name_only_real_tools_and_install_once(tmp_path):
    tools = {tool.name for family in suite.FAMILIES for tool in suite.family_tools(family)}
    skills = load_skills()
    assert len(skills) == 5
    for skill in skills:
        assert set(re.findall(r"`([a-z]+(?:_[a-z]+)+)`", skill.body)) <= tools, skill.name
    assert len(install_skills(tmp_path)) == 5
    assert install_skills(tmp_path) == []


def test_agent_asks_before_going_online(demo, monkeypatch):
    monkeypatch.setenv("BIOIMAGINGMCP_ALLOW_NETWORK", "1")
    asked = []
    model = Script([call("load_tools", {"group": "databases"})],
                   [call("uniprot_search", {"query": "secret sample name"})], "ok")
    result = run(model, demo, approve=lambda name, _: asked.append(name) or False)
    assert asked == ["uniprot_search"] and "did not approve" in result.steps[1].result


def test_imagej_macros_need_the_code_opt_in(demo, monkeypatch):
    monkeypatch.delenv("BIOIMAGINGMCP_ALLOW_CODE_EXECUTION", raising=False)
    model = Script([call("load_tools", {"group": "imagej"})],
                   [call("run_macro", {"image_path": "nuclei.tif", "macro_path": "x.ijm"})], "ok")
    monkeypatch.setenv("BIOIMAGINGMCP_IMAGEJ_EXECUTABLE", "/bin/true")
    result = run(model, demo, approve=lambda *_: True)
    assert result.steps[1].failed and "ALLOW_CODE_EXECUTION" in result.steps[1].result
