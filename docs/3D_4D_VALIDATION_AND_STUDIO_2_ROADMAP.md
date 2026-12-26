# BioImagingMCP 3D/4D validation gate and Studio 2.0 sequencing

This pull request establishes the evidence-first implementation plan before adding new 3D/4D claims or beginning the BioNuclei Studio 2.0 migration.

## Repository audit snapshot
- BioImagingMCP has BioIO artifact/provenance contracts, a registry, MCP client and broker, an LLM gateway, and a basic TIFF bioimage server.
- The current bioimage adapter exposes 2D-oriented inspection, intensity summary and Otsu threshold operations.
- The repository currently has no dedicated 3D/4D volume or temporal analysis adapter suite; the existing test tree includes a live registry contract test but no dedicated validated 3D/4D test matrix.
- The roadmap describes broader microscopy interoperability, but roadmap text is not implementation or validation evidence.

## Work order
1. Establish 3D metadata and axes contracts (X/Y/Z/C/T, physical spacing, units, channel/time metadata, OME metadata).
2. Implement bounded 3D volume read/inspect operations with explicit axis order, physical calibration, memory limits, chunking and clear unsupported-format errors.
3. Implement 3D segmentation/measurement adapters only by invoking validated scientific engines; test against reference masks and physical-unit ground truth.
4. Establish 4D time-series contracts (T plus spatial axes), frame integrity, acquisition timestamps, interval metadata and missing-frame handling.
5. Implement temporal tracking/kinematics only where supported by an actual algorithm; benchmark with annotated synthetic and public reference sequences.
6. Add independent validation reports with Dice/IoU/AJI/boundary metrics for segmentation and object-level detection/tracking metrics for temporal analysis.
7. Exercise actual MCP discovery and invocation using local stdio and authenticated Streamable HTTP, plus package-install consumer tests.
8. Add optional local agent orchestration only after deterministic tools and contracts pass validation.
9. Only then prepare BioNuclei Studio 2.0 as a backward-compatible optional major interface.

## BioNuclei product integration
Keep the products distinct:
- BioImagingMCP stays a standalone scientific interoperability product with its own imaging tool entry point.
- BioNuclei Studio 1.x stays available and unchanged as the stable manual workspace.
- Studio 2.0 will be a separate optional experience launched from the BioNuclei main website, not a replacement for 1.x.
- Studio 2.0 embeds the BioImagingMCP client/orchestration backend and adds local Copilot/agentic workflows; no duplicated scientific engines.

## Required release gates
- No capability may be labelled validated without real reference data, documented protocol, baseline comparison and reproducible CI evidence.
- Preserve axes, calibration, dtype, metadata and source provenance end to end.
- Test 3D/4D resource limits, malformed files, incomplete time series, cancellation, concurrency and failure recovery.
- No paid AI API or mandatory cloud service; local model providers are optional and capability-checked.
- LLMs may plan and route typed tools but cannot invent measurements or biological conclusions.
- Human approval required for any future hardware-affecting acquisition or microscope control.
- Preserve all existing tests and public interfaces; do not weaken security or skip CI checks.

This PR is planning and acceptance criteria only. It does not claim that 3D/4D support is implemented or validated.