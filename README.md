<p align="center">
  <img src="docs/assets/banner.svg" alt="BioImagingMCP connects AI agents to imaging, bioinformatics, computational biology, structure and chemistry tools" width="100%">
</p>

<h1 align="center">BioImagingMCP</h1>

<p align="center"><b>Ask your AI assistant about your own microscopy images, sequences, variants, structures and molecules.<br>The scientific software does the computing, on your computer.</b></p>

<p align="center">
  <a href="https://github.com/BurhanAbdullah/Bioimaging-MCP/actions/workflows/ci.yml"><img src="https://github.com/BurhanAbdullah/Bioimaging-MCP/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-yellow.svg" alt="MIT license"></a>
  <a href="https://www.python.org/downloads/"><img src="https://img.shields.io/badge/python-3.10%2B-blue.svg" alt="Python 3.10 or newer"></a>
  <a href="https://modelcontextprotocol.io/"><img src="https://img.shields.io/badge/protocol-MCP-8b173d.svg" alt="Model Context Protocol"></a>
</p>

<p align="center">
  <a href="#quick-start">Quick start</a> ·
  <a href="#free-local-agent">Free agent</a> ·
  <a href="#what-you-can-ask">Examples</a> ·
  <a href="#tools">Tools</a> ·
  <a href="#safety">Safety</a> ·
  <a href="#troubleshooting">Troubleshooting</a>
</p>

BioImagingMCP is an open-source set of [Model Context Protocol](https://modelcontextprotocol.io/) (MCP) servers for biology. It is free and open source. Use the built-in agent with a model on your own computer, or give Claude, Codex or another MCP client 50 tools built on scikit-image, Biopython, RDKit, BLAST+, GROMACS, PyMOL, Nextflow and more.

## Quick start

You need Python 3.10 or newer.

```bash
python -m venv bioimaging && . bioimaging/bin/activate    # Windows: bioimaging\Scripts\activate
pip install "bioimagingmcp[all] @ git+https://github.com/BurhanAbdullah/Bioimaging-MCP"
bioimagingmcp install --unified --clients claude-desktop  # or claude-code, codex
```

Restart your client and ask a question. BioImagingMCP is not on PyPI yet, so install it from GitHub.

<details>
<summary><b>Configure your client by hand</b></summary>

Add this to your client's MCP settings. Use the full path to the command, which `which bioimagingmcp` prints (`where bioimagingmcp` on Windows).

```json
{
  "mcpServers": {
    "bioimagingmcp": {
      "command": "/full/path/to/bioimagingmcp",
      "args": ["serve"],
      "env": { "BIOIMAGINGMCP_ALLOWED_PATHS": "/path/to/your/data" }
    }
  }
}
```

</details>

<details>
<summary><b>Let an AI agent install it</b></summary>

Paste this into Claude Code, Codex or another coding agent.

```text
Install and configure BioImagingMCP (https://github.com/BurhanAbdullah/Bioimaging-MCP) on this computer.
Follow https://raw.githubusercontent.com/BurhanAbdullah/Bioimaging-MCP/main/llms-install.md
Servers I want: <for example bioimage, sequence, chemistry, or "all">
MCP clients to configure: <for example Claude Desktop, Claude Code, Codex>
```

</details>

## Free local agent

No account or API key is needed. Install [Ollama](https://ollama.com), then try the agent on the example files.

```bash
ollama pull qwen3
bioimagingmcp demo
bioimagingmcp agent --folder bioimaging-demo "What is in this folder, and how many objects are in the image?"
```

The agent looks at your folder, picks tools, runs them, reads any error and tries again, then answers. Leave out the question to chat.

- **You stay in charge.** It asks before anything that writes a file, runs code or goes online. The code and network opt-ins in [Safety](#safety) still apply.
- **Your data stays with you.** With Ollama the model runs on your computer. The agent reads only the folder you name, unless you set `BIOIMAGINGMCP_ALLOWED_PATHS`.
- **Every step is on record.** Add `--report record.md` to save each tool call, its inputs, its result and the answer.

`--provider openai-compatible` or `--provider vllm` uses another model service. Small local models choose tools less reliably than large ones, so check the record. The agent is tested with a scripted model, not yet with a real one.

## Workflows

Five step-by-step guides cover image quantification, variant review, sequencing quality, protein structures and single-cell data. The built-in agent picks them up by itself. To give them to Claude Code or another assistant that reads `SKILL.md` files, run:

```bash
bioimagingmcp skills install                    # to ~/.claude/skills
bioimagingmcp skills install --dir some/folder  # or anywhere else
```

## Use it over REST with mcpo

[mcpo](https://github.com/open-webui/mcpo) turns the server into an OpenAPI service, so Open WebUI and other HTTP clients can call the tools.

```bash
pip install mcpo    # best in its own virtual environment
mcpo --port 8000 --api-key "choose-a-long-key" --strict-auth --config mcpo.json
```

```json
{
  "mcpServers": {
    "bioimaging": {
      "command": "/full/path/to/bioimagingmcp",
      "args": ["serve"],
      "env": { "BIOIMAGINGMCP_ALLOWED_PATHS": "/path/to/your/data" }
    }
  }
}
```

The interactive API page is at `http://127.0.0.1:8000/bioimaging/docs`. Keep `--api-key` and `--strict-auth`. mcpo allows requests from any web origin by default, so without a key a web page open in your browser could call your tools. mcpo reports a refused or failed tool as HTTP 500 with the reason in the body.

## What you can ask

| You ask | Tools that answer |
|---|---|
| "Is this TIFF saturated? Show me what it looks like." | `intensity_summary`, `preview_image` |
| "Count the objects in this image and give their sizes." | `measure_objects` |
| "Summarize the variants in sample.vcf." | `variant_summary` |
| "Check read length, GC and Q30 in reads.fastq." | `sequence_stats` |
| "Search these proteins against my local database." | `blast_search` or `hmmer_search` |
| "Draw model.pdb and list its chains." | `render_structure`, `chain_sequences` |
| "Does aspirin pass the Lipinski rules?" | `molecule_descriptors` |
| "How many cells of each type are in cells.h5ad?" | `obs_value_counts` |
| "What is the RMSD of this trajectory?" | `gromacs_rmsd` |

You can also try a tool from the terminal, without an AI client.

```bash
bioimagingmcp call chemistry molecule_descriptors --arguments '{"smiles": "CC(=O)Oc1ccccc1C(=O)O"}'
```

The reply includes the formula `C9H8O4`, a molecular weight of 180.16 and zero Lipinski violations.

## How it works

```mermaid
flowchart LR
    A[AI client] <-->|MCP| B[BioImagingMCP]
    B --> C[Python libraries<br>scikit-image, Biopython, RDKit, AnnData]
    B --> D[Installed programs<br>BLAST+, GROMACS, PyMOL, QuPath]
    C --> E[(Your files)]
    D --> E
```

The assistant picks a tool and its inputs. The library or program computes the answer. BioImagingMCP checks which files may be read and reports why a request failed.

## Tools

Libraries come with a pip extra. Programs are installed separately, and BioImagingMCP finds them on your `PATH`.

| Area | Server id | Needs | Tools |
|---|---|---|---|
| Start here | `workspace` | included in `all` | `scan_folder` |
| Imaging | `bioimage` | included in `all` | `inspect_image`, `intensity_summary`, `threshold_image`, `measure_objects`, `preview_image` |
| | `imagej` | ImageJ or Fiji | `imagej_status`, `run_macro` |
| | `cellpose` | `cellpose` extra | `cellpose_status`, `cellpose_segment` |
| | `cellprofiler` | CellProfiler | `cellprofiler_status`, `cellprofiler_run` |
| | `qupath` | QuPath | `qupath_status`, `qupath_script` |
| | `napari` | `napari` extra, a desktop | `napari_status`, `napari_open` |
| Bioinformatics | `sequence` | included in `all` | `sequence_stats`, `reverse_complement`, `translate_sequence`, `pairwise_align` |
| | `genomics` | included in `all` | `alignment_stats`, `variant_summary`, `feature_summary` |
| | `blastplus` | BLAST+ | `blast_status`, `blast_search` |
| | `hmmer` | HMMER | `hmmer_status`, `hmmer_search` |
| | `databases` | network opt-in | `uniprot_search`, `uniprot_entry`, `pdb_entry`, `ncbi_search`, `ncbi_summary` |
| Single-cell | `singlecell` | included in `all` | `anndata_summary`, `obs_value_counts`, `qc_metrics` |
| Structure | `structure` | included in `all` | `structure_summary`, `chain_sequences`, `atom_distance` |
| | `pymol` | PyMOL | `pymol_status`, `render_structure` |
| | `gromacs` | GROMACS | `gromacs_status`, `gromacs_check`, `gromacs_rmsd` |
| Chemistry | `chemistry` | included in `all` | `molecule_descriptors`, `substructure_match`, `tanimoto_similarity` |
| Workflows | `snakemake` | included in `all` | `snakemake_status`, `snakemake_run` |
| | `nextflow` | Nextflow | `nextflow_status`, `nextflow_run` |

Two more servers run on their own, outside the combined server. `llm` connects model endpoints ([guide](docs/llm-gateway.md)). [`bionuclei`](https://github.com/BurhanAbdullah/BioNuclei-OpenLab) is a separate nuclear segmentation project.

### How far each server is tested

All servers in this repository are **experimental**. None has been validated against reference datasets, so check results before you rely on them.

| Tests use | Servers |
|---|---|
| The real library or program | `workspace`, `bioimage`, `sequence`, `genomics`, `structure`, `chemistry`, `singlecell`, `blastplus`, `hmmer`, `gromacs`, `pymol`, `qupath`, `nextflow`, `snakemake` (dry run) |
| A stand-in, so the real software is untested | `imagej`, `llm`, `cellpose`, `cellprofiler`, `napari`, `databases` |

Testing so far is on Linux. Windows and macOS are untested.

## Safety

- **Files.** Tools read only inside `BIOIMAGINGMCP_ALLOWED_PATHS`, which defaults to your home folder. Point it at your data folder.
- **Code.** `run_macro`, `snakemake_run`, `nextflow_run`, `qupath_script` and `cellprofiler_run` stay off until you set `BIOIMAGINGMCP_ALLOW_CODE_EXECUTION=1`. They run your scripts with your account's permissions, including in a Snakemake dry run.
- **Network.** Database tools stay off until you set `BIOIMAGINGMCP_ALLOW_NETWORK=1`. They send your search terms and accessions to UniProt, RCSB PDB and NCBI.
- **Outputs.** Tools that save results create new files and leave existing ones alone.
- **BLAST.** BLAST alias files can point to other files, so search only databases you trust.

Your AI client sees what the tools return, and may send it to its model provider. Think about this before you use patient or unpublished data.

## Configuration

Set these in the `env` block of your client settings. Program paths can also be saved with `bioimagingmcp config set servers.<KEY> <path>`.

<details>
<summary><b>Program locations and limits</b></summary>

| Setting | Meaning |
|---|---|
| `BIOIMAGINGMCP_IMAGEJ_EXECUTABLE` | ImageJ or Fiji, required for `imagej` |
| `BIOIMAGINGMCP_BLAST_BIN` | Folder holding the BLAST+ programs |
| `BIOIMAGINGMCP_HMMER_HMMSEARCH`, `BIOIMAGINGMCP_HMMER_PHMMER` | HMMER programs |
| `BIOIMAGINGMCP_GROMACS_EXECUTABLE` | GROMACS |
| `BIOIMAGINGMCP_PYMOL_EXECUTABLE` | PyMOL |
| `BIOIMAGINGMCP_QUPATH_EXECUTABLE` | QuPath |
| `BIOIMAGINGMCP_CELLPROFILER_EXECUTABLE` | CellProfiler |
| `BIOIMAGINGMCP_NEXTFLOW_EXECUTABLE` | Nextflow |
| `NCBI_API_KEY` | Optional NCBI key |
| `BIOIMAGINGMCP_MAX_INPUT_BYTES` | Largest input file, 512 MiB |
| `BIOIMAGINGMCP_MAX_DECODED_BYTES` | Largest unpacked data, 512 MiB |
| `BIOIMAGINGMCP_MAX_IMAGE_ELEMENTS` | Largest image, 100 million values |
| `BIOIMAGINGMCP_MAX_RECORDS` | Most records read, 1 million |
| `BIOIMAGINGMCP_MAX_CELLS` | Most single cells read, 1 million |

SAM and BAM files need `pysam`, which the `genomics` extra installs on Linux and macOS. It is not available on Windows. VCF, BED and GFF work everywhere.

</details>

<details>
<summary><b>The combined server, HTTP and command line</b></summary>

`bioimagingmcp serve` offers every tool in one server. Add `--servers bioimage,sequence` to offer only some. It also provides the resource `bioimagingmcp://registry` and the prompts `image_quality_check`, `variant_review`, `sequencing_qc`, `single_cell_overview` and `structure_overview`.

For HTTP, run `bioimagingmcp serve --transport streamable-http --port 8000`. It listens on your own computer only. To listen elsewhere, set `--host` and `BIOIMAGINGMCP_HTTP_ALLOWED_HOSTS`. There is no login, so put an authenticating proxy in front before you expose it.

| Command | What it does |
|---|---|
| `bioimagingmcp install` | Setup wizard. Options include `--unified`, `--servers`, `--all`, `--clients`, `--dry-run`, `--plan`, `--yes` |
| `bioimagingmcp agent` | Ask questions with a local model |
| `bioimagingmcp demo` | Write example files |
| `bioimagingmcp skills list` | Show the workflow guides |
| `bioimagingmcp list` | All servers and their status |
| `bioimagingmcp doctor` | Check libraries, programs and settings |
| `bioimagingmcp run <id>` | Start one server |
| `bioimagingmcp serve` | Start the combined server |
| `bioimagingmcp tools <id>` | List a server's tools |
| `bioimagingmcp call <id> <tool> --arguments '{...}'` | Call one tool |
| `bioimagingmcp config show` | Show saved settings |

</details>

## Troubleshooting

| Problem | Fix |
|---|---|
| The client shows no tools | Restart the client. Check that `command` is a full path |
| "outside configured BioImagingMCP allowed roots" | Add the data folder to `BIOIMAGINGMCP_ALLOWED_PATHS` |
| A program is reported missing | Run `bioimagingmcp doctor`, then set its path from the table above |
| A tool says to set `ALLOW_CODE_EXECUTION` or `ALLOW_NETWORK` | Add the setting to the `env` block if you accept what it allows |

`doctor` checks every server, so ones you do not use may show as missing. For anything else, [open an issue](https://github.com/BurhanAbdullah/Bioimaging-MCP/issues).

## Contributing

```bash
git clone https://github.com/BurhanAbdullah/Bioimaging-MCP.git
cd Bioimaging-MCP
python -m venv .venv && . .venv/bin/activate
pip install -e ".[test]"
pytest
```

To add a server, write `src/bioimagingmcp_servers/<name>.py` with `create_server()` and `main()`, add an extra and a script in `pyproject.toml`, add the entry to the three `registry.json` files, and add a test with a known answer.

## Citing

```bibtex
@software{abdullah_bioimagingmcp_2026,
  author = {Abdullah, Burhan},
  title  = {BioImagingMCP: MCP servers for bioimaging, bioinformatics and computational biology},
  year   = {2026},
  url    = {https://github.com/BurhanAbdullah/Bioimaging-MCP}
}
```

Please also cite the scientific software that did your analysis.

## Moving from BioMCP

This project was previously named BioMCP. The package, command, modules and settings changed from `biomcp` and `BIOMCP_` to `bioimagingmcp` and `BIOIMAGINGMCP_`, and `bioio` is now `bioimagingmcp.bioio`. Run `pip uninstall biomcp`, install again, and remove old `biomcp_*` entries from your client settings. Saved settings move from `~/.biomcp` to `~/.bioimagingmcp`.

## License

MIT. See [LICENSE](LICENSE). Each scientific library and program keeps its own license.
