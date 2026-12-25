# Shared Security Runtime: Filesystem Boundaries

## Scope

Milestone 2 begins with one reusable filesystem boundary for local scientific inputs. The policy is deliberately small and is applied by both the BioImage TIFF tools and the ImageJ/Fiji macro bridge.

## Configuration

Set `BIOIMAGINGMCP_ALLOWED_PATHS` to one or more existing directories, separated by the platform path separator (`:` on POSIX, `;` on Windows). Paths are expanded and canonicalized before use.

If the variable is absent, BioImagingMCP permits inputs only beneath the current user's home directory. An explicitly empty entry, unavailable directory, or non-directory root is rejected rather than silently ignored.

Example (POSIX):

```sh
export BIOIMAGINGMCP_ALLOWED_PATHS="$HOME/data/microscopy:/srv/approved-experiments"
```

## Enforcement

- Input paths must exist and identify regular files.
- Symlinks are resolved before containment checks; a link inside an approved root cannot expose a file outside it.
- BioImage continues to enforce its independent input-byte, decoded-byte, and element-count limits after path authorization.
- ImageJ validates both the image and macro paths before starting the child process.
- The ImageJ child environment remains explicitly allowlisted and execution remains timeout-bounded.
- This policy does not grant write access or authorize data export; future output APIs must define a separate destination policy.

## Trust boundary and limitations

The setting is a process-level allowlist, not an OS sandbox. It does not replace container isolation, least-privilege filesystem mounts, OS permissions, process resource limits, or network egress controls. Deployments handling sensitive experiments should mount only approved datasets into the service container and keep outbound network access disabled unless explicitly required.

The policy applies to BioImage and ImageJ input paths in this milestone. Other server integrations and any future artifact-output paths must be migrated explicitly before claiming platform-wide filesystem isolation.

## Verification

`tests/test_path_policy.py` covers canonical roots, invalid configuration, outside-root paths, and symlink escapes. `tests/test_server_path_policy_integration.py` verifies the BioImage and ImageJ integrations use the shared policy.


## Host-mediated tool approval

The downstream MCP broker can mark a subset of already-allowlisted tools as requiring host approval. Configure `BIOIMAGINGMCP_MCP_APPROVAL_REQUIRED_TOOLS` as a JSON array of tool names; every listed tool must also appear in `BIOIMAGINGMCP_MCP_ALLOWED_TOOLS`. Invalid or inconsistent configuration is rejected at startup.

When a protected tool is called, the broker requires an application-supplied `approval_callback(name, arguments)` and executes only when that callback returns `True`. If no callback is installed, or it declines the request, execution stops with `PermissionError`. The callback is the integration point for a trusted UI or orchestration layer; a model-generated boolean is not an approval mechanism.

This gate supplements, and does not replace, executable/tool allowlists, JSON Schema validation, path restrictions, timeouts, result-size limits, and OS-level isolation. Deployments must connect the callback to an authenticated human approval workflow before exposing approval-required tools to an agent.


## MCP tool argument budgets

The downstream broker rejects serialized tool arguments larger than `BIOIMAGINGMCP_MCP_MAX_ARGUMENT_BYTES` before opening an MCP session or invoking a downstream tool. The default is 1 MiB; accepted configuration is 1 byte through 64 MiB. JSON serialization rejects non-finite numeric values. This bounds request payload size only; deployments still need OS/container CPU, memory, process-count, and network controls.
