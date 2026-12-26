# BioImagingMCP Architecture Audit and PowerMCP-Informed Design

**Audit date:** 2026-12-16  
**Repositories inspected:** [PowerMCP](https://github.com/Power-Agent/PowerMCP) and [BioImagingMCP](https://github.com/BurhanAbdullah/Bioimaging-MCP)  
**BioImagingMCP base commit:** `45191b8453fb026342f7004b403bcef5348b3d91`  
**Scope:** Repository trees, package metadata, core registries, runtime/runner, transports, server factories, MCP broker, selected server integrations, test suites and CI workflows.

## 1. Executive conclusion

BioImagingMCP should adopt selected architectural patterns demonstrated by PowerMCP, but should not copy its repository or packaging layout. PowerMCP is a collection of domain-specific MCP integrations around power-system applications. BioImagingMCP is a scientific interoperability platform spanning image data, scientific workflows, analysis engines, and model-assisted orchestration.

The strongest direction is:

- Keep BioImagingMCP's `src/` package layout and setuptools packaging.
- Keep the registry authoritative for integration identity, lifecycle, installability, dependencies, configuration, transports, capabilities and declared tools.
- Strengthen the registry schema and derive the website catalog, installer and docs from one canonical registry artifact.
- Standardize server factories, lifecycle, health/readiness, capability discovery, provenance and error contracts.
- Treat BioIO as the common scientific data/provenance substrate, not as a BioImagingMCP-specific image parser or a copy of PowerIO.
- Provide safe, lazy adapters for external engines and preserve their upstream ownership.
- Build a test matrix that separates contract tests, mocked integration tests, real-engine tests and dataset-based scientific validation.

## 2. Repository-level observations

### 2.1 PowerMCP

The recursive Git tree for `main` returned 2,494 entries and was not truncated. Its root contains the `powermcp/` manager package and numerous top-level integration directories, including pandapower, PyPSA, ANDES, Egret, OpenDSS, HOPE, GenX, PSCAD, PSS/E, PSLF, PowerWorld, PowerFactory, LTSpice and PLEXOSDB. The repository also has integration-specific data, tests and READMEs.

Important architectural files inspected:

- `pyproject.toml`
- `README.md`
- `powermcp/registry.py`
- `powermcp/runner.py`
- `powermcp/cli.py`
- `powermcp/sandbox.py`
- `.github/workflows/test.yml`
- `OpenDSS/core/server.py`
- `tests/test_powerio_server.py`

PowerMCP uses a typed in-code registry. Its `Tool` and `ConfigKey` records capture CLI identity, display label, integration kind, OS restriction, optional dependency extra, server directory, launch mode, entrypoint/module, dependency probe, external configuration keys, solver notes and guidance.

Its runner explicitly distinguishes:
- script launch with `runpy.run_path`;
- module launch with `runpy.run_module`;
- package launch for a server owned by another installed distribution.

It performs OS and dependency preflight before launch and emits actionable errors. Its OpenDSS server illustrates a grouped factory architecture in which server creation and tool registration are separated from lazy engine initialization. Other integrations use different structures, so PowerMCP is not literally uniform across all server implementations.

Packaging is deliberately specialized: Hatchling force-includes top-level server directories into a single wheel under `powermcp/_servers/`, while preserving source directories for standalone execution. This makes sense for PowerMCP's existing layout, but is not a reason for BioImagingMCP to leave its established `src/` package structure.

PowerMCP's README also provides a capability/install matrix and a practical installer workflow. Its CI runs tests across Python versions 3.11–3.14, executes integration-specific tests, and separately smoke-tests packaged wheel contents for a vendor catalog. Its tests include PowerIO case9 interoperability across server implementations; these tests exercise actual open-source tools, while vendor-specific tests can be gated by installed software/licensing.

PowerMCP's security patterns include a shared path policy delegated to PowerIO, explicit handling of path arguments, and integration-specific restrictions such as PSS/E command metadata. These are useful examples but are not a universal guarantee that every integration has identical containment.

### 2.2 BioImagingMCP

BioImagingMCP's recursive `main` tree returned 113 entries and was not truncated. Its structure is compact:

- `src/bioimagingmcp/`: registry, CLI, installer/config, lifecycle, readiness assessment, transport resolution, MCP client, external MCP broker, LLM gateway support, provenance/evidence and HTTP app support.
- `src/bioimagingmcp_servers/`: server implementations for BioImage, ImageJ/Fiji and LLM gateway.
- `src/bioio/`: BioIO scientific artifact/data foundation.
- `tests/`: CLI, registry, transport, server, HTTP, broker, protocol, security and BioIO coverage.
- `bioimagingmcp/registry.json`: repository/website-side registry copy.
- `src/bioimagingmcp/registry.json`: packaged registry copy.
- `docs/`: website and documentation pages.
- `.github/workflows/ci.yml`: test, quality, package-consumer and website workflows.

Important inspected files:

- `pyproject.toml`
- `README.md`
- `src/bioimagingmcp/registry.py`
- `src/bioimagingmcp/registry.json`
- `src/bioimagingmcp/runner.py`
- `src/bioimagingmcp/transport.py`
- `src/bioimagingmcp/mcp_client.py`
- `src/bioimagingmcp/mcp_broker.py`
- `src/bioimagingmcp/contracts.py`
- `src/bioimagingmcp_servers/bioimage.py`
- `src/bioimagingmcp_servers/imagej.py`
- `.github/workflows/ci.yml`

Current packaging uses setuptools, Python >=3.10, core dependencies `mcp>=2,<3` and `jsonschema`, optional bioimage/ImageJ/LLM/test extras, and console scripts for the manager and individual servers. This is a sensible starting point for independent optional scientific engines.

The registry currently captures server name, display name, category, kind, lifecycle status, installable/external flags, package extra, distribution, command, transport, dependencies, config keys, capabilities/providers, description and declared tools. The loader validates duplicate names, lifecycle combinations, command presence, transports, HTTP endpoint syntax, tools, dependencies, config and capability values.

The transport resolver chooses among declared `stdio`, `streamable-http` and `sse` options. The MCP broker has an explicit executable/tool allowlist, timeout and response-size limits, child environment controls, schema validation and secret redaction. Those are important strengths to preserve.

The BioImage server currently provides TIFF inspection, intensity summary and Otsu threshold summary, with file-size/image-element/decoded-byte limits. The ImageJ server invokes a configured local executable without shell interpolation, applies a filtered child environment and a timeout. Both use server factories and a shared HTTP app adapter.

The current CLI includes list/catalog/tools/discover/validate/assess/lifecycle/call/install/doctor/run/config workflows. The runner currently launches registry-declared console commands for installable integrations. CI tests Python 3.10–3.12, runs unit tests and a live BioImage MCP contract check, validates source/package registry equality, smoke-tests all installable factories, type-checks BioIO, builds a wheel, tests installation from wheel and sdist outside the source tree, and checks website consistency.

## 3. Comparative architecture

| Concern | PowerMCP pattern | BioImagingMCP current state | BioImagingMCP direction |
|---|---|---|---|
| Integration catalogue | Typed registry with dependency, platform and launch metadata | JSON registry with lifecycle, dependencies, config, transports and capabilities | Preserve JSON contract; add typed validated model and schema versioning |
| Server launch | Script/module/package runner with preflight | CLI and registry runner use command entrypoints | Add an explicit launch descriptor only where needed; avoid arbitrary commands |
| Complex server structure | Server factory and grouped tool modules in some integrations | Factory-based BioImage/ImageJ/LLM servers | Standard factory contract plus domain submodules |
| Optional dependencies | Extras per integration and convenience groups | Base package plus extras | Keep optional groups; define compatibility and resource requirements |
| External engines | Vendor paths/config and lazy initialization | ImageJ executable bridge and downstream MCP broker | Standard engine adapter lifecycle and readiness state |
| Common interchange | PowerIO IR and adapters | BioIO artifact/data foundation | Extend BioIO contracts for axes, units, metadata, provenance and artifact references |
| Path security | Shared path policy in PowerIO plus adapter controls | Image checks and constrained broker; ImageJ path handling | A unified BioImagingMCP resource/path policy for all local file operations |
| Tool contract verification | Integration tests; server-specific behavior | Live discovery and declared-vs-live contract validation | Expand contract snapshots and compatibility tests |
| Scientific validation | Real case9/solver interoperability plus gated vendor tests | BioIO and image primitives; some live contract tests | Add known-answer datasets and independent scientific validation |
| CI/package | Python matrix, tests, wheel smoke | Python matrix, test, quality, wheel/sdist consumer, website | Preserve and add integration contract matrix / OS matrix where relevant |
| Documentation | Installer guide and supported-tool matrix | Website, CLI docs, registry-backed server pages | Generate supported integrations and lifecycle docs from canonical registry |

## 4. Recommended target architecture

### 4.1 Layers

1. **BioImagingMCP control plane**
   - Registry and schema validation.
   - CLI and installation planning.
   - Configuration and secrets references.
   - Lifecycle/readiness/doctor.
   - Transport negotiation.
   - MCP client and broker.
   - Permissions, path policy and resource limits.

2. **Scientific data plane**
   - BioIO common scientific artifact representation.
   - Axes/dimensions and calibration.
   - Metadata and units.
   - Stable artifact IDs and content hashes.
   - Provenance records and transformations.
   - Dataset/session references.
   - Reader/writer plugins.

3. **Domain integration layer**
   - Bioimaging and microscopy.
   - ImageJ/Fiji.
   - CellProfiler.
   - BioNuclei.
   - OME ecosystem / OME-Zarr.
   - Sequence analysis and BLAST+.
   - Structural biology and PyMOL.
   - Future omics, spatial biology and workflow tools.

4. **Adapter runtime**
   - One public server identity per integration.
   - Factory-created server.
   - Tool groups separated by concern.
   - Lazy optional dependency/engine initialization.
   - Engine-specific health/readiness.
   - Typed inputs/outputs and error mapping.
   - Resource limits and provenance.

5. **Presentation and agent layer**
   - MCP tool discovery and invocation.
   - Registry-backed catalog.
   - Examples and recipes.
   - Optional LLM gateway remains a separate model-runtime component, not a requirement for deterministic scientific tools.

### 4.2 Suggested package structure

Keep the existing package layout and evolve toward:

```text
src/
  bioimagingmcp/
    registry/
      __init__.py
      models.py
      loader.py
      schema.json
    cli/
    lifecycle/
    transport/
    security/
      paths.py
      subprocess.py
      limits.py
      secrets.py
    provenance/
    adapters/
      base.py
      errors.py
      health.py
    mcp/
      client.py
      broker.py
  bioio/
    core.py
    axes.py
    units.py
    metadata.py
    artifacts.py
    provenance.py
    readers/
    writers/
  bioimagingmcp_servers/
    bioimage/
      server.py
      tools/
        inspect.py
        preprocess.py
        segmentation.py
        measurements.py
        projections.py
      engines/
    imagej/
    cellprofiler/
    bionuclei/
    sequence/
    structural/
    llm/
```

This is a target direction, not a command to move all files immediately. Refactor only when there is a functional benefit and tests can prove no regression.

## 5. Registry evolution

The registry is a core design asset. Expand it carefully without breaking current consumers.

Recommended schema fields (with explicit optionality):

- `id` / current `name`: stable integration ID.
- `display_name`, `category`, `description`.
- `kind`: open-source, commercial, service, runtime, external.
- `status`: planned, experimental, validated, deprecated.
- `installable`, `external`.
- `distribution`, `package_extra`, `version_constraints`.
- `command`, `args`, `entrypoint` (only for trusted package-owned launchers).
- `transports`, `endpoint`.
- `dependencies` as structured distribution/import/version/platform data.
- `platforms`, `python_versions`, `hardware` (CPU/GPU/optional).
- `config` as typed keys with secret/path flags and validation rules.
- `capabilities` and `tools`.
- `resource_limits` and declared input/output formats.
- `healthcheck` and `validation_profile`.
- `docs`, `homepage`, `license`, `upstream`.

Do not make every field mandatory at once. Define a JSON Schema, version migration policy and compatibility tests. Keep unknown future fields either rejected or deliberately preserved; choose and document one policy.

### Single-source-of-truth registry

At present there are two registry JSON copies and CI compares them. Retain consistency protection immediately. As a separate migration, choose one canonical source and generate the packaged copy and website asset during the build. Do not delete either copy until wheel, sdist, website and package-consumer tests prove the generated artifact path works.

## 6. Standard server contract

Every integration should expose a predictable factory and lifecycle contract:

- `create_server(config=None) -> MCPServer`
- `create_http_app(config=None)` only for integrations that support HTTP transport.
- `server_info()` or server metadata with integration/version information.
- `healthcheck()` for process-level health.
- `assess()` / readiness evidence for dependencies and engine availability.
- deterministic tool names and input schemas.
- explicit tool-level validation.
- structured error categories: invalid input, missing dependency, missing engine/config, resource limit, unsupported operation, engine failure, timeout, permission denied.
- provenance including integration ID/version, tool, BioIO artifact IDs, parameters, engine/model version and output references.

Tool servers should not perform heavy imports, open large files or initialize proprietary engines at import time. Initialize them at the first operation that needs them, cache safely where concurrency permits, and provide deterministic shutdown/cleanup.

## 7. BioIO as the scientific interchange foundation

BioIO should play a role analogous to PowerIO's cross-integration substrate, but the data model is fundamentally different.

BioIO should represent scientific artifacts and transformations with:

- stable artifact identity;
- source URI/path reference and checksum;
- axes and dimension order (e.g. X/Y/Z/C/T);
- shape, dtype and storage format;
- spatial calibration and units;
- channel names/labels and metadata;
- time coordinates where available;
- experiment/acquisition metadata;
- segmentation/label images as distinct artifact types;
- tables/measurements;
- provenance graph linking inputs, operations, model/algorithm versions and outputs.

Keep large arrays out of MCP JSON payloads. Tools should return bounded summaries and artifact references, with a documented local resource mechanism or URI contract for the actual data.

Do not claim universal format support unless reader/writer tests demonstrate it. OME-TIFF and OME-Zarr are high-priority candidates for microscopy; format adapters must preserve axis and metadata semantics and explicitly report metadata they cannot preserve.

## 8. Security and operational reliability

Generalize BioImagingMCP's existing secure broker principles:

- Central allowed-root path resolution for every local path argument.
- Symlink-aware containment checks and atomic file outputs.
- No shell=True for external commands.
- Explicit executable allowlists for subprocess/MCP launches.
- Minimal child environments with documented inherited variables.
- No arbitrary environment pass-through.
- Timeouts for every external process and MCP operation.
- Input byte, decoded element, memory estimate and output byte caps.
- Concurrency limits for expensive operations.
- Redaction of configured secrets in logs and tool outputs.
- No secrets in registry URLs or CLI diagnostics.
- Explicit network access policy and opt-in remote data retrieval.
- Avoid logging raw image/sequence content.
- Do not expose arbitrary filesystem browse/read/write tools.

The current BioImage `_require_path` checks file existence and input size, but does not apply a shared allowed-root policy. ImageJ resolves paths and invokes a configured binary with a filtered environment and a timeout, but it should use the same path/security utilities. This is a concrete integration-hardening opportunity.

## 9. Testing and CI target

Retain existing CI jobs and add coverage deliberately.

### Contract tests
- Registry validates against JSON Schema.
- Registry IDs and entrypoints unique.
- Declared tools match live MCP tools.
- Transports are supported and resolvable.
- Server metadata and tool schemas remain compatible.
- Installer and docs catalog match the canonical registry.

### Server tests
- Factory startup without expensive engine initialization.
- Missing dependency/readiness diagnostics.
- Tool input validation and structured errors.
- Resource limits and timeouts.
- Path traversal, symlink escape and atomic output tests.
- MCP stdio and Streamable HTTP protocol smoke tests.

### Scientific tests
- Synthetic known-answer fixtures.
- Public datasets with source and licence metadata.
- Reader/writer round trips and metadata fidelity.
- Quantitative accuracy tests with explicit tolerances.
- Model validation with held-out labels where relevant.
- Keep algorithm correctness separate from biological interpretation.

### Integration tiers
- Tier 1: no-engine unit/contract tests.
- Tier 2: open-source engines installed in CI.
- Tier 3: optional local/vendor integration tests gated by installed software and licences.
- Tier 4: external dataset benchmark/validation workflows.
- Skips must explain the missing dependency or licence; never weaken or delete tests to get green CI.

### Packaging
- Build both wheel and sdist.
- Install artifacts outside the repository checkout.
- Exercise every supported console script and server factory.
- Test optional extras independently.
- Validate runtime registry and docs/website assets in installed context.

### Platform matrix
Keep the existing Python 3.10–3.12 claims honest. Consider adding Python 3.13 after dependency compatibility is demonstrated. Use OS-specific jobs for tools whose dependencies or external engines require macOS/Windows/Linux. Do not advertise unsupported platforms simply because the core package installs.

## 10. Recommended implementation roadmap

### Milestone 1 — Registry and adapter contracts
- Add JSON Schema and typed validated registry model.
- Document lifecycle states and readiness.
- Define standard server factory and error/provenance contract.
- Keep legacy registry compatible.
- Add registry/entrypoint/transport compatibility tests.

### Milestone 2 — Shared security/runtime
- Central path policy.
- Shared process launcher.
- Shared input/output/resource limits.
- Timeouts, minimal environments, redaction and atomic outputs.
- Migrate BioImage and ImageJ to the shared policies with regression tests.

### Milestone 3 — BioIO scientific artifact model
- Axes and calibration.
- Artifact and measurement references.
- Metadata fidelity and provenance graph.
- Format plugins.
- Round-trip fixtures and explicit unsupported-field diagnostics.

### Milestone 4 — Domain adapters
- Refactor BioImage into focused tool groups and engine adapters.
- Integrate ImageJ/Fiji, CellProfiler, BioNuclei and OME-compatible readers through the same contract.
- Add sequence and structural-biology integrations only with runnable implementations and dependencies.
- Use external/upstream server packages when they are canonical rather than forking them.

### Milestone 5 — Developer and user experience
- Registry-driven installer and doctor.
- Generated capability matrix and server pages.
- Examples/recipes.
- Version compatibility reports.
- Integration diagnostics.
- Package-consumer and MCP host testing.

### Milestone 6 — Scientific validation and release quality
- Known-answer image and sequence fixtures.
- Benchmark protocols and dataset provenance.
- Reproducible validation reports.
- CI tiers for open-source and vendor engines.
- Security review and release checklist.

## 11. Immediate engineering priorities

1. **Shared resource/path policy:** close the gap between BioImage and ImageJ file handling and the more constrained broker.
2. **Registry schema:** make the current JSON contract machine-verifiable and add migration/version tests.
3. **Canonical registry generation:** eliminate manual drift between website and packaged registry, but only after packaging tests cover the generated path.
4. **Server contract consistency:** standard factory, lazy initialization, readiness and structured errors across all server modules.
5. **BioIO artifact references:** ensure large data is referenced, not embedded in oversized MCP responses.
6. **Integration validation tiers:** document what is mocked, what is live, and what is validated on known scientific datasets.

## 12. What this audit does and does not claim

This audit inspected the complete recursive file trees for both repositories and read the key manager, registry, runner, package, transport, server, broker and CI files identified above. It also inspected representative PowerMCP server and real PowerIO interoperability tests, plus BioImagingMCP's current BioImage and ImageJ implementations.

It is a repository-level architecture audit, not a claim that every line in every integration, vendored dependency, workflow fixture or binary dataset was manually reviewed. No code was executed in a local Python environment as part of this remote GitHub inspection. Therefore, no local test counts, benchmark results or runtime behavior are asserted here.

PowerMCP is available for inspection but the connected GitHub account has read-only permissions on `Power-Agent/PowerMCP`; BioImagingMCP has write permissions. This branch changes BioImagingMCP documentation only and does not modify PowerMCP.

## 13. Source files inspected

### PowerMCP
- `pyproject.toml`
- `README.md`
- `powermcp/registry.py`
- `powermcp/runner.py`
- `powermcp/cli.py`
- `powermcp/sandbox.py`
- `OpenDSS/core/server.py`
- `PSSE/psse_mcp.py`
- `tests/test_powerio_server.py`
- `.github/workflows/test.yml`

### BioImagingMCP
- `pyproject.toml`
- `README.md`
- `bioimagingmcp/registry.json`
- `src/bioimagingmcp/registry.json`
- `src/bioimagingmcp/registry.py`
- `src/bioimagingmcp/runner.py`
- `src/bioimagingmcp/transport.py`
- `src/bioimagingmcp/mcp_client.py`
- `src/bioimagingmcp/mcp_broker.py`
- `src/bioimagingmcp/contracts.py`
- `src/bioimagingmcp_servers/bioimage.py`
- `src/bioimagingmcp_servers/imagej.py`
- `src/bioio/core.py`
- `.github/workflows/ci.yml`
