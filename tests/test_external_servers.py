"""External-program servers, the combined server and database parsing."""
import inspect
import asyncio
import json
import os
import shutil
import sys
import types

import pytest

from bioimagingmcp import cli
from bioimagingmcp_servers import (
    bioimage,
    cellpose,
    cellprofiler,
    databases,
    gromacs,
    hmmer,
    napari,
    nextflow,
    pymol,
    qupath,
    snakemake,
)

PDB = "".join(
    f"ATOM  {i:5d}  CA  ALA A{i:4d}    {i * 3.0:8.3f}{(i % 2) * 2.0:8.3f}{0.0:8.3f}  1.00  0.00           C\n"
    for i in range(1, 9)
)


def call(module, tool, **arguments):
    return inspect.unwrap(module.create_server()._tool_manager.get_tool(tool).fn)(**arguments)


@pytest.fixture(autouse=True)
def _environment(monkeypatch, tmp_path):
    monkeypatch.setenv("BIOIMAGINGMCP_ALLOWED_PATHS", str(tmp_path))
    monkeypatch.delenv("BIOIMAGINGMCP_ALLOW_CODE_EXECUTION", raising=False)
    monkeypatch.delenv("BIOIMAGINGMCP_ALLOW_NETWORK", raising=False)


def _write(tmp_path, name, text):
    path = tmp_path / name
    path.write_text(text)
    return str(path)


@pytest.mark.parametrize("module,tool,arguments", [
    (snakemake, "snakemake_run", {"snakefile": "s", "workdir": "."}),
    (nextflow, "nextflow_run", {"script_path": "s.nf", "workdir": "."}),
    (qupath, "qupath_script", {"script_path": "s.groovy"}),
    (cellprofiler, "cellprofiler_run", {"pipeline_path": "p.cppipe", "input_dir": ".", "output_dir": "."}),
])
def test_code_execution_is_opt_in(module, tool, arguments):
    with pytest.raises(PermissionError, match="ALLOW_CODE_EXECUTION"):
        call(module, tool, **arguments)


@pytest.mark.skipif(not shutil.which("phmmer"), reason="HMMER not installed")
def test_hmmer_search(tmp_path):
    fasta = _write(tmp_path, "p.fasta", ">p\nMVLSPADKTNVKAAWGKVGAHAGEYGAEALERMFLSFPTTKTYFPHF\n")
    assert call(hmmer, "hmmer_search", query_path=fasta, database_path=fasta)["hits"][0]["target"] == "p"


@pytest.mark.skipif(not shutil.which("gmx"), reason="GROMACS not installed")
def test_gromacs(tmp_path):
    pdb = _write(tmp_path, "a.pdb", PDB)
    assert call(gromacs, "gromacs_status")["version"]
    assert "atoms" in call(gromacs, "gromacs_check", path=pdb)["report"].lower()
    result = call(gromacs, "gromacs_rmsd", reference_path=pdb, trajectory_path=pdb)
    assert result["rmsd_nm"][0] == pytest.approx(0.0, abs=1e-3)


@pytest.mark.skipif(not shutil.which("pymol"), reason="PyMOL not installed")
def test_pymol_render(tmp_path):
    image = call(pymol, "render_structure", path=_write(tmp_path, "a.pdb", PDB), style="spheres", width=200, height=200)
    assert image.data.startswith(b"\x89PNG")


def test_snakemake_dry_run(tmp_path, monkeypatch):
    pytest.importorskip("snakemake")
    monkeypatch.setenv("BIOIMAGINGMCP_ALLOW_CODE_EXECUTION", "1")
    snakefile = _write(tmp_path, "Snakefile", 'rule all:\n    output: "o.txt"\n    shell: "echo hi > {output}"\n')
    result = call(snakemake, "snakemake_run", snakefile=snakefile, workdir=str(tmp_path))
    assert result["exit_code"] == 0, result
    assert not (tmp_path / "o.txt").exists()


@pytest.mark.skipif(not shutil.which("nextflow"), reason="Nextflow not installed")
def test_nextflow(tmp_path, monkeypatch):
    monkeypatch.setenv("BIOIMAGINGMCP_ALLOW_CODE_EXECUTION", "1")
    script = _write(tmp_path, "t.nf", 'workflow { println "hello-from-nf" }\n')
    result = call(nextflow, "nextflow_run", script_path=script, workdir=str(tmp_path), timeout_seconds=150)
    assert "hello-from-nf" in result["stdout"], result


@pytest.mark.skipif(not shutil.which("QuPath"), reason="QuPath not installed")
def test_qupath(tmp_path, monkeypatch):
    monkeypatch.setenv("BIOIMAGINGMCP_ALLOW_CODE_EXECUTION", "1")
    script = _write(tmp_path, "h.groovy", 'println "hello-from-qupath"\n')
    result = call(qupath, "qupath_script", script_path=script, timeout_seconds=150)
    assert "hello-from-qupath" in result["stdout"], result


def test_cellprofiler_command(tmp_path, monkeypatch):
    """CellProfiler itself is not exercised; this checks the command we build."""
    seen = {}
    monkeypatch.setenv("BIOIMAGINGMCP_ALLOW_CODE_EXECUTION", "1")
    monkeypatch.setattr(cellprofiler, "require_program", lambda *a: "cellprofiler")
    monkeypatch.setattr(cellprofiler, "run_program", lambda command, **k: {"command": command})
    pipeline = _write(tmp_path, "p.cppipe", "x")
    seen = call(cellprofiler, "cellprofiler_run", pipeline_path=pipeline, input_dir=str(tmp_path), output_dir=str(tmp_path))
    assert seen["command"][:3] == ["cellprofiler", "-c", "-r"]


def test_cellpose_saves_new_mask_without_overwriting(tmp_path, monkeypatch):
    """Cellpose is replaced by a stub; this checks file handling and measurements."""
    np = pytest.importorskip("numpy")
    tifffile = pytest.importorskip("tifffile")
    masks = np.zeros((8, 8), dtype=np.int32)
    masks[:2, :2] = 1
    masks[4:, 4:] = 2
    stub = types.ModuleType("cellpose.models")
    stub.CellposeModel = lambda gpu: types.SimpleNamespace(eval=lambda image, diameter: (masks, None, None))
    monkeypatch.setitem(sys.modules, "cellpose", types.ModuleType("cellpose"))
    monkeypatch.setitem(sys.modules, "cellpose.models", stub)
    tifffile.imwrite(tmp_path / "in.tif", np.zeros((8, 8), dtype=np.uint8))
    arguments = {"image_path": str(tmp_path / "in.tif"), "mask_path": str(tmp_path / "out.tif")}
    result = call(cellpose, "cellpose_segment", **arguments)
    assert (result["object_count"], result["median_area_pixels"]) == (2, 10.0)
    with pytest.raises(FileExistsError):
        call(cellpose, "cellpose_segment", **arguments)


def test_napari_reports_missing_install(tmp_path, monkeypatch):
    monkeypatch.setattr(napari.importlib.util, "find_spec", lambda name: None)
    with pytest.raises(RuntimeError, match="not installed"):
        call(napari, "napari_open", path=_write(tmp_path, "a.tif", "x"))


def test_preview_image(tmp_path):
    np = pytest.importorskip("numpy")
    tifffile = pytest.importorskip("tifffile")
    tifffile.imwrite(tmp_path / "a.tif", np.arange(10000, dtype=np.uint16).reshape(100, 100))
    assert call(bioimage, "preview_image", path=str(tmp_path / "a.tif")).data.startswith(b"\x89PNG")


def test_database_network_is_opt_in():
    with pytest.raises(PermissionError, match="ALLOW_NETWORK"):
        call(databases, "uniprot_search", query="insulin")


def test_database_parsing(monkeypatch):
    entry = {"primaryAccession": "P69905", "genes": [{"geneName": {"value": "HBA1"}}],
             "proteinDescription": {"recommendedName": {"fullName": {"value": "Hemoglobin subunit alpha"}}},
             "organism": {"scientificName": "Homo sapiens"}, "sequence": {"value": "MVL", "length": 3}}
    monkeypatch.setattr(databases, "_get_json", lambda url: entry)
    result = call(databases, "uniprot_entry", accession="P69905")
    assert (result["protein"], result["genes"], result["sequence"]) == ("Hemoglobin subunit alpha", ["HBA1"], "MVL")
    monkeypatch.setattr(databases, "_get_json", lambda url: {"esearchresult": {"count": "2", "idlist": ["1", "2"]}})
    assert call(databases, "ncbi_search", database="pubmed", term="x") == {"count": 2, "ids": ["1", "2"]}


def test_database_hosts_are_fixed():
    for url in ("http://rest.uniprot.org/x", "https://example.org/x", "file:///etc/passwd"):
        with pytest.raises(ValueError):
            databases._check_url(url)


def test_suite_over_stdio(tmp_path):
    from mcp.client import Client
    from mcp.client.stdio import StdioServerParameters, stdio_client

    sequence = _write(tmp_path, "a.fa", ">a\nACGT\n")

    async def run():
        params = StdioServerParameters(command=sys.executable, args=["-m", "bioimagingmcp_servers.suite"],
                                       env=dict(os.environ))
        async with Client(stdio_client(params)) as client:
            tools = (await client.list_tools()).tools
            prompts = (await client.list_prompts()).prompts
            resources = (await client.list_resources()).resources
            answer = await client.call_tool("sequence_stats", {"path": sequence})
            return tools, prompts, resources, answer

    tools, prompts, resources, answer = asyncio.run(run())
    by_name = {tool.name: tool for tool in tools}
    assert len(by_name) == len(tools) > 45
    assert by_name["variant_summary"].annotations.read_only_hint is True
    assert by_name["snakemake_run"].annotations.destructive_hint is True
    assert {p.name for p in prompts} >= {"variant_review", "image_quality_check"}
    assert [str(r.uri) for r in resources] == ["bioimagingmcp://registry"]
    assert answer.is_error is False


def test_unified_install_writes_one_entry(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    assert cli.main(["install", "--unified", "--clients", "generic", "--servers", "sequence,genomics"]) == 0
    servers = json.loads((tmp_path / "bioimagingmcp" / "mcp.json").read_text())["mcpServers"]
    assert servers["bioimagingmcp"]["args"] == ["serve", "--servers", "sequence,genomics"]
