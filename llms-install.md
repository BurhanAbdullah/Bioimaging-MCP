# Install guide for AI agents

Follow these steps in order. Do not edit other MCP servers in the user's client settings.

1. Check that Python 3.10 or newer is available.
2. Create a dedicated virtual environment and activate it.
3. Install: `pip install "bioimagingmcp[all] @ git+https://github.com/BurhanAbdullah/Bioimaging-MCP"`. For a few servers only, replace `all` with the extras, for example `bioimage,sequence`. Add `cellpose` or `napari` only if the user wants them.
4. Ask the user which folder holds their data. Tell them to set `BIOIMAGINGMCP_ALLOWED_PATHS` in the client's server settings if it is not their home folder.
5. For external programs that are not on `PATH` (ImageJ, BLAST+, HMMER, GROMACS, PyMOL, QuPath, CellProfiler, Nextflow), ask for the install path. Do not guess it. The setting names are in the Local software table of `README.md`. Do not set `BIOIMAGINGMCP_ALLOW_CODE_EXECUTION` or `BIOIMAGINGMCP_ALLOW_NETWORK` unless the user asks for it after you explain what it allows.
6. For one client entry with every tool, run `bioimagingmcp install --unified --clients <clients> --dry-run`, then run it without `--dry-run`, and skip to step 8. Otherwise preview: `bioimagingmcp install --servers <ids> --clients <clients> --plan`.
7. Apply: run the same command with `--yes` in place of `--plan`. Server ids come from `bioimagingmcp list`. Clients are `claude-desktop`, `claude-code`, `codex`, `generic`.
8. Run `bioimagingmcp doctor` and report anything still missing. Servers the user did not select may show as missing.
9. If the user has no MCP client, offer the free local agent: install Ollama with their approval, run `ollama pull qwen3`, then `bioimagingmcp demo` and `bioimagingmcp agent --folder bioimaging-demo`.
10. Tell the user to restart their MCP client.
