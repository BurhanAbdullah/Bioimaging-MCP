# BioImagingMCP

[![CI](https://github.com/BurhanAbdullah/BioImagingMCP/actions/workflows/ci.yml/badge.svg)](https://github.com/BurhanAbdullah/BioImagingMCP/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/downloads/)

<p align="center">
  <img src="docs/assets/banner.svg" alt="BioImagingMCP servers for imaging, bioinformatics, computational biology, structure and chemistry" width="100%">
</p>

BioImagingMCP is an open-source collection of [Model Context Protocol](https://modelcontextprotocol.io/) (MCP) servers for biology. It lets AI assistants work with microscopy images, sequences, alignments, variants, protein structures, small molecules and single-cell data on your own computer.

The scientific libraries do the computation. BioImagingMCP gives them one install, one registry, one command line and clear limits on what a tool may read.

This project was previously named BioMCP.

## Quick start

```bash
pip install "bioimagingmcp[all] @ git+https://github.com/BurhanAbdullah/BioImagingMCP"
bioimagingmcp install        # pick servers and MCP clients
```

`all` leaves out nothing except BLAST+ itself, which you install separately. BioImagingMCP is not published on PyPI yet, so install from GitHub.

Then restart your MCP client and ask, for example, "Summarize the variants in ~/data/sample.vcf".

## Install with an AI agent

Paste this into Claude Code, Codex or another coding agent:

```text
Install and configure BioImagingMCP (https://github.com/BurhanAbdullah/BioImagingMCP) on this computer.
Follow https://raw.githubusercontent.com/BurhanAbdullah/BioImagingMCP/main/llms-install.md
Servers I want: <for example bioimage, sequence, chemistry, or "all">
MCP clients to configure: <for example Claude Desktop, Claude Code, Codex>
```

## Servers and tools

### Bioimaging

| Server id | pip extra | Status | Tools |
|---|---|---|---|
| `bioimage` | `bioimage` | experimental | `inspect_image`, `intensity_summary`, `threshold_image`, `measure_objects` |
| `imagej` | `imagej` | experimental | `imagej_status`, `run_macro` |
| `bionuclei` | separate package | validated | `inspect_image`, `predict_image`, `evaluate_image`, `compute_instance_metrics`, `read_provenance`, `load_result_summary` |

### Bioinformatics

| Server id | pip extra | Status | Tools |
|---|---|---|---|
| `sequence` | `sequence` | experimental | `sequence_stats`, `reverse_complement`, `translate_sequence`, `pairwise_align` |
| `genomics` | `genomics` | experimental | `alignment_stats`, `variant_summary`, `feature_summary` |
| `blastplus` | `blastplus` | experimental | `blast_status`, `blast_search` |

### Computational biology, structure and chemistry

| Server id | pip extra | Status | Tools |
|---|---|---|---|
| `singlecell` | `singlecell` | experimental | `anndata_summary`, `obs_value_counts`, `qc_metrics` |
| `structure` | `structure` | experimental | `structure_summary`, `chain_sequences`, `atom_distance` |
| `chemistry` | `chemistry` | experimental | `molecule_descriptors`, `substructure_match`, `tanimoto_similarity` |

### Model runtime

| Server id | pip extra | Status | Tools |
|---|---|---|---|
| `llm` | `llm` | experimental | `list_models`, `complete`, `chat`, `chat_with_tools`, `mcp_capabilities`, `mcp_call_tool` |

`experimental` means the server runs and has tests with small known-answer inputs. It has not been validated against reference datasets. Check results before you rely on them.

Planned and not yet implemented: PyMOL, CellProfiler, napari, QuPath, Cellpose, GROMACS, HMMER, Nextflow / Snakemake.

## Command line

| Command | What it does |
|---|---|
| `bioimagingmcp install` | Wizard. Also `--servers a,b`, `--all`, `--clients claude-desktop,claude-code,codex,generic,none`, `--dry-run`, `--plan`, `--yes` |
| `bioimagingmcp list` | All servers and their status |
| `bioimagingmcp run <id>` | Start one server over stdio |
| `bioimagingmcp doctor [--server <id>]` | Check commands, libraries and settings |
| `bioimagingmcp tools <id>` | List the tools a running server exposes |
| `bioimagingmcp call <id> <tool> --arguments '{...}'` | Call one tool from the terminal |
| `bioimagingmcp config show` / `config set servers.<KEY> <value>` | Saved settings |

## Local software

| Software | Setting |
|---|---|
| ImageJ / Fiji | `bioimagingmcp config set servers.BIOIMAGINGMCP_IMAGEJ_EXECUTABLE /path/to/ImageJ` |
| BLAST+ | On `PATH`, or `bioimagingmcp config set servers.BIOIMAGINGMCP_BLAST_BIN /path/to/blast/bin` |
| pysam (SAM/BAM) | Installed by the `genomics` extra on Linux and macOS. Not available on Windows. VCF, BED and GFF work everywhere |

## Safety limits

Tools that read files only read inside `BIOIMAGINGMCP_ALLOWED_PATHS` (default: your home folder). Set it to a narrower data folder when you can.

| Variable | Default |
|---|---|
| `BIOIMAGINGMCP_MAX_INPUT_BYTES` | 512 MiB |
| `BIOIMAGINGMCP_MAX_DECODED_BYTES` | 512 MiB |
| `BIOIMAGINGMCP_MAX_IMAGE_ELEMENTS` | 100 million |
| `BIOIMAGINGMCP_MAX_RECORDS` | 1 million |
| `BIOIMAGINGMCP_MAX_CELLS` | 1 million |

The ImageJ server runs the macro you give it, and a macro can do anything your user account can do. BLAST database alias files can point to other files, so only search databases you trust.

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
git clone https://github.com/BurhanAbdullah/BioImagingMCP.git
cd BioImagingMCP
python -m venv .venv && . .venv/bin/activate
pip install -e ".[test]"
pytest
```

To add a server: write `src/bioimagingmcp_servers/<name>.py` with `create_server()` and `main()`, add an extra and a script in `pyproject.toml`, add the entry to the three `registry.json` files, and add a test with a known answer.

## License

MIT. See [LICENSE](LICENSE). Each scientific library keeps its own licence.
