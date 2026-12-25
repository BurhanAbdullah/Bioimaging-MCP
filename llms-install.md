# Install guide for AI agents

Follow these steps in order. Do not edit other MCP servers in the user's client settings.

1. Check that Python 3.10 or newer is available.
2. Create a dedicated virtual environment and activate it.
3. Install: `pip install "bioimagingmcp[all] @ git+https://github.com/BurhanAbdullah/BioImagingMCP"`. For a few servers only, replace `all` with the extras, for example `bioimage,sequence`.
4. Ask the user which folder holds their data. Tell them to set `BIOIMAGINGMCP_ALLOWED_PATHS` in the client's server settings if it is not their home folder.
5. For ImageJ or BLAST+, ask for the install path. Do not guess it. Save it with `bioimagingmcp config set servers.<KEY> <path>` using `BIOIMAGINGMCP_IMAGEJ_EXECUTABLE` or `BIOIMAGINGMCP_BLAST_BIN`.
6. Preview: `bioimagingmcp install --servers <ids> --clients <clients> --plan`.
7. Apply: run the same command with `--yes` in place of `--plan`. Server ids come from `bioimagingmcp list`. Clients are `claude-desktop`, `claude-code`, `codex`, `generic`.
8. Run `bioimagingmcp doctor` and report anything still missing. Servers the user did not select may show as missing.
9. Tell the user to restart their MCP client.
