# BioImagingMCP

[![CI](https://github.com/BurhanAbdullah/Bioimaging-MCP/actions/workflows/ci.yml/badge.svg)](https://github.com/BurhanAbdullah/Bioimaging-MCP/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/downloads/)

<p align="center">
  <img src="docs/assets/banner.svg" alt="BioImagingMCP servers for imaging, bioinformatics, computational biology, structure and chemistry" width="100%">
</p>

BioImagingMCP is an open-source collection of [Model Context Protocol](https://modelcontextprotocol.io/) (MCP) servers for biology. It lets AI assistants work with microscopy images, sequences, alignments, variants, protein structures, small molecules, single-cell data and pipelines on your own computer.

The scientific libraries do the computation. BioImagingMCP gives them one install, one registry, one command line and clear limits on what a tool may read.

This project was previously named BioMCP.

## Quick start

```bash
pip install "bioimagingmcp[all] @ git+https://github.com/BurhanAbdullah/Bioimaging-MCP"
bioimagingmcp install        # pick servers and MCP clients
```

`all` installs the Python libraries for the common servers. Add the `cellpose` or `napari` extra if you want those. Programs such as BLAST+, HMMER, GROMACS, PyMOL, ImageJ, QuPath, CellProfiler and Nextflow are installed separately. BioImagingMCP is not published on PyPI yet, so install from GitHub.

Then restart your MCP client and ask, for example, "Summarize the variants in ~/data/sample.vcf".

## Install with an AI agent

Paste this into Claude Code, Codex or another coding agent:

```text
Install and configure BioImagingMCP (https://github.com/BurhanAbdullah/Bioimaging-MCP) on this computer.
Follow https://raw.githubusercontent.com/BurhanAbdullah/Bioimaging-MCP/main/llms-install.md
Servers I want: <for example bioimage, sequence, chemistry, or "all">
MCP clients to configure: <for example Claude Desktop, Claude Code, Codex>
```

## One server with every tool

Most MCP clients work best with a single entry.

```bash
bioimagingmcp install --unified --clients claude-desktop,claude-code,codex
```

This runs `bioimagingmcp serve`, which offers the tools of every server below except `llm` and `bionuclei`. Use `--servers bioimage,sequence` to offer only some of them. The server also gives clients:

- the registry as the resource `bioimagingmcp://registry`
- the prompts `image_quality_check`, `variant_review`, `sequencing_qc`, `single_cell_overview` and `structure_overview`
- read-only and open-world hints on each tool, so a client can ask before a tool writes or runs something

For HTTP, run `bioimagingmcp serve --transport streamable-http --port 8000`. It listens on your own computer only. To listen on another address, set `--host` and `BIOIMAGINGMCP_HTTP_ALLOWED_HOSTS`. There is no login, so put it behind an authenticating proxy before you expose it.

## Servers and tools

### Bioimaging

| Server id | Needs | Status | Tools |
|---|---|---|---|
| `bioimage` | `bioimage` extra | experimental | `inspect_image`, `intensity_summary`, `threshold_image`, `measure_objects`, `preview_image` |
| `imagej` | `imagej` extra and ImageJ or Fiji | experimental | `imagej_status`, `run_macro` |
| `cellpose` | `cellpose` extra | experimental | `cellpose_status`, `cellpose_segment` |
| `cellprofiler` | CellProfiler | experimental | `cellprofiler_status`, `cellprofiler_run` |
| `qupath` | QuPath | experimental | `qupath_status`, `qupath_script` |
| `napari` | `napari` extra and a desktop | experimental | `napari_status`, `napari_open` |
| `bionuclei` | separate package | validated | `inspect_image`, `predict_image`, `evaluate_image`, `compute_instance_metrics`, `read_provenance`, `load_result_summary` |

### Bioinformatics and databases

| Server id | Needs | Status | Tools |
|---|---|---|---|
| `sequence` | `sequence` extra | experimental | `sequence_stats`, `reverse_complement`, `translate_sequence`, `pairwise_align` |
| `genomics` | `genomics` extra | experimental | `alignment_stats`, `variant_summary`, `feature_summary` |
| `blastplus` | BLAST+ | experimental | `blast_status`, `blast_search` |
| `hmmer` | HMMER | experimental | `hmmer_status`, `hmmer_search` |
| `databases` | network access | experimental | `uniprot_search`, `uniprot_entry`, `pdb_entry`, `ncbi_search`, `ncbi_summary` |

### Computational biology, structure and chemistry

| Server id | Needs | Status | Tools |
|---|---|---|---|
| `singlecell` | `singlecell` extra | experimental | `anndata_summary`, `obs_value_counts`, `qc_metrics` |
| `structure` | `structure` extra | experimental | `structure_summary`, `chain_sequences`, `atom_distance` |
| `pymol` | PyMOL | experimental | `pymol_status`, `render_structure` |
| `gromacs` | GROMACS | experimental | `gromacs_status`, `gromacs_check`, `gromacs_rmsd` |
| `chemistry` | `chemistry` extra | experimental | `molecule_descriptors`, `substructure_match`, `tanimoto_similarity` |

### Workflows and model runtime

| Server id | Needs | Status | Tools |
|---|---|---|---|
| `snakemake` | `snakemake` extra | experimental | `snakemake_status`, `snakemake_run` |
| `nextflow` | Nextflow | experimental | `nextflow_status`, `nextflow_run` |
| `llm` | `llm` extra and a model endpoint | experimental | `list_models`, `complete`, `chat`, `chat_with_tools`, `mcp_capabilities`, `mcp_call_tool` |

## What has been tested

`experimental` means the server runs but has not been validated against reference datasets. Check results before you rely on them.

| Level | Servers |
|---|---|
| Tests run the real library or program | `bioimage`, `sequence`, `genomics`, `structure`, `chemistry`, `singlecell`, `blastplus`, `hmmer`, `gromacs`, `pymol`, `qupath`, `nextflow`, `snakemake` (dry run) |
| Tests use a stand-in, so the real software is untested | `imagej`, `llm`, `cellpose`, `cellprofiler`, `napari`, `databases` |

Tests run on Linux. Windows and macOS have not been tested.

## Command line

| Command | What it does |
|---|---|
| `bioimagingmcp install` | Wizard. Also `--servers a,b`, `--all`, `--clients claude-desktop,claude-code,codex,generic,none`, `--unified`, `--dry-run`, `--plan`, `--yes` |
| `bioimagingmcp list` | All servers and their status |
| `bioimagingmcp run <id>` | Start one server over stdio |
| `bioimagingmcp serve [--servers a,b]` | Start one server with every tool |
| `bioimagingmcp doctor [--server <id>]` | Check commands, libraries and settings |
| `bioimagingmcp tools <id>` | List the tools a running server exposes |
| `bioimagingmcp call <id> <tool> --arguments '{...}'` | Call one tool from the terminal |
| `bioimagingmcp config show` / `config set servers.<KEY> <value>` | Saved settings |

## Local software

BioImagingMCP looks for each program on `PATH`. If it is elsewhere, save its location with `bioimagingmcp config set servers.<KEY> <path>`.

| Software | Setting |
|---|---|
| ImageJ / Fiji (required) | `BIOIMAGINGMCP_IMAGEJ_EXECUTABLE` |
| BLAST+ | `BIOIMAGINGMCP_BLAST_BIN` (a folder) |
| HMMER | `BIOIMAGINGMCP_HMMER_HMMSEARCH`, `BIOIMAGINGMCP_HMMER_PHMMER` |
| GROMACS | `BIOIMAGINGMCP_GROMACS_EXECUTABLE` |
| PyMOL | `BIOIMAGINGMCP_PYMOL_EXECUTABLE` |
| QuPath | `BIOIMAGINGMCP_QUPATH_EXECUTABLE` |
| CellProfiler | `BIOIMAGINGMCP_CELLPROFILER_EXECUTABLE` |
| Nextflow | `BIOIMAGINGMCP_NEXTFLOW_EXECUTABLE` |
| pysam (SAM/BAM) | Installed by the `genomics` extra on Linux and macOS. Not available on Windows. VCF, BED and GFF work everywhere |

## Opt-in features

Two kinds of tool are off until you turn them on in the server's environment.

| Setting | Turns on |
|---|---|
| `BIOIMAGINGMCP_ALLOW_CODE_EXECUTION=1` | `snakemake_run`, `nextflow_run`, `qupath_script`, `cellprofiler_run`. These run your scripts and pipelines with your user account's permissions, including in a Snakemake dry run |
| `BIOIMAGINGMCP_ALLOW_NETWORK=1` | The database tools, which send your search terms and accessions to UniProt, RCSB PDB and NCBI. `NCBI_API_KEY` is optional |

## Safety limits

Tools that read files only read inside `BIOIMAGINGMCP_ALLOWED_PATHS` (default: your home folder). Set it to a narrower data folder when you can.

| Variable | Default |
|---|---|
| `BIOIMAGINGMCP_MAX_INPUT_BYTES` | 512 MiB |
| `BIOIMAGINGMCP_MAX_DECODED_BYTES` | 512 MiB |
| `BIOIMAGINGMCP_MAX_IMAGE_ELEMENTS` | 100 million |
| `BIOIMAGINGMCP_MAX_RECORDS` | 1 million |
| `BIOIMAGINGMCP_MAX_CELLS` | 1 million |

Tools that write results create new files and do not overwrite existing ones. The ImageJ server runs the macro you give it, and a macro can do anything your user account can do. BLAST database alias files can point to other files, so only search databases you trust.

## LLM gateway

The optional `llm` server connects OpenAI-compatible, Ollama and vLLM endpoints and can call allowlisted downstream MCP tools. See [docs/llm-gateway.md](docs/llm-gateway.md).

```bash
export BIOIMAGINGMCP_LLM_PROVIDER=openai-compatible
export BIOIMAGINGMCP_LLM_BASE_URL=https://api.openai.com/v1
export BIOIMAGINGMCP_LLM_API_KEY=...
export BIOIMAGINGMCP_LLM_MODEL=...
```

## BioNuclei

[BioNuclei](https://github.com/BurhanAbdullah/BioNuclei-OpenLab) is a separate project with its own MCP server for nuclear segmentation.

```bash
pip install "bionuclei[runtime] @ git+https://github.com/BurhanAbdullah/BioNuclei-OpenLab"
bioimagingmcp discover bionuclei
```

Read its [limitations](https://github.com/BurhanAbdullah/BioNuclei-OpenLab/blob/main/docs/LIMITATIONS.md) first.

## Moving from BioMCP

The package, command, modules and environment variables changed from `biomcp` / `BIOMCP_` to `bioimagingmcp` / `BIOIMAGINGMCP_`. The `bioio` package is now `bioimagingmcp.bioio`. Saved settings move from `~/.biomcp` to `~/.bioimagingmcp`. Run `pip uninstall biomcp`, install again, and remove old `biomcp_*` entries from your MCP client settings.

## Development

```bash
git clone https://github.com/BurhanAbdullah/Bioimaging-MCP.git
cd Bioimaging-MCP
python -m venv .venv && . .venv/bin/activate
pip install -e ".[test]"
pytest
```

To add a server: write `src/bioimagingmcp_servers/<name>.py` with `create_server()` and `main()`, add an extra and a script in `pyproject.toml`, add the entry to the three `registry.json` files, and add a test with a known answer.

## License

MIT. See [LICENSE](LICENSE). Each scientific library keeps its own licence.
