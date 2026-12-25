# BioImagingMCP Agentic Scientific Analysis: Closed-Environment Design

## Purpose

BioImagingMCP should provide an agentic analysis layer that helps researchers discover compatible scientific applications, understand their inputs and outputs, plan reproducible workflows, execute approved MCP tools, and interpret results with traceable evidence.

The agent is an orchestration and analysis assistant. It does not replace validated scientific algorithms, silently alter raw data, or make unsupported biological conclusions.

## Architecture

1. **Model runtime** — local model served by Ollama or vLLM in the isolated environment; optional approved remote model endpoint only when policy permits.
2. **Scientific knowledge index** — retrieval over versioned manuals, API documentation, protocols, model cards, standards, and curated publications.
3. **Integration registry** — the BioImagingMCP registry identifies available servers, tools, dependencies, formats, capabilities, lifecycle status and constraints.
4. **Planner** — proposes a typed workflow graph from the user's scientific objective and available artifacts.
5. **Policy/approval gate** — checks tool allowlists, paths, data classification, resource budgets, network policy and human approval requirements.
6. **MCP execution broker** — invokes only discovered and explicitly allowed tools, validates schemas, enforces timeouts and bounds results.
7. **Evidence and provenance store** — records source citations, tool versions, model identity, parameters, artifact hashes, execution outcomes and user approvals.
8. **Evaluation harness** — tests retrieval, planning, tool selection, argument construction, refusal behavior and scientific workflow correctness against held-out cases.

## Closed-environment operating model

The default deployment should run inside a controlled network boundary:

- Pin model weights, package versions, container images and documentation snapshots.
- Mirror approved source repositories, package indexes and model registries into an internal artifact store.
- Disable general outbound network access at runtime by default.
- Permit explicitly configured update/ingestion jobs through a separate controlled gateway.
- Scan and checksum every imported artifact.
- Keep user microscopy, sequence and experimental data inside the private environment.
- Separate development, evaluation and production datasets and credentials.
- Keep a full audit trail for ingestion, retrieval, planning and tool execution.

A closed environment can contain snapshots of public online resources, but it cannot automatically contain all online data. Public availability does not imply permission to download, redistribute, index, or use material for model training. Each source must be checked for licence, terms, privacy, provenance, format and scientific suitability.

## Retrieval first; training only with evidence

Do not begin by training a foundation model on indiscriminate internet data. The initial system should use retrieval-augmented generation (RAG) over a curated, versioned corpus. This is more maintainable for changing software documentation and allows answers to cite the exact source version.

Potential source families include:

- Official documentation and API references for supported scientific tools.
- OME and other relevant open standards.
- Publicly released microscopy and biological datasets with compatible licences.
- Peer-reviewed papers and protocols where indexing/use is permitted.
- Model cards, benchmark definitions and dataset documentation.
- Internal integration notes and validated BioImagingMCP examples.

Fine-tuning may be considered only after building a lawful, quality-controlled dataset of instruction/workflow examples and evaluation sets. Keep training, validation and test sets separated by source and experiment. Record dataset manifests, licences, hashes, exclusions, transformations, model base revision, training configuration and evaluation results. Do not train on private experimental data without explicit authorization and a defined governance process.

## Agent capabilities

The initial agent should support:

- Discovering installed and available scientific integrations.
- Checking tool schemas, file formats, dependencies and runtime readiness.
- Recommending a workflow from a stated analysis objective.
- Explaining why a tool or model is appropriate and what its limitations are.
- Preparing typed tool arguments and showing the proposed plan.
- Executing read-only inspection tools automatically when policy allows.
- Requiring confirmation before destructive, expensive, networked, or data-exporting operations.
- Chaining tools while preserving artifact references and provenance.
- Comparing results with documented expected behavior or validated controls.
- Producing a reproducible analysis report with citations and uncertainty statements.
- Detecting missing dependencies, incompatible metadata and unsupported dimensions.

The agent must never fabricate tool results, silently substitute an algorithm, change raw source files, or infer a biological mechanism from image intensity alone.

## Scientific workflow contract

Represent each plan as a directed acyclic graph with:

- Objective and hypothesis.
- Input artifact IDs, checksums, axes, units and metadata.
- Nodes identifying registry server/tool/version.
- JSON-schema-validated parameters.
- Expected output artifact types and size bounds.
- Resource and time budgets.
- Approval requirements.
- Validation checks and stop conditions.
- Provenance links and source citations.

Every execution should create a new derived artifact; raw inputs remain immutable. Failed nodes must remain failures and block dependent nodes unless a documented recovery rule applies.

## Security controls

- No arbitrary shell execution or unrestricted Python execution by the agent.
- Only registry-declared and runtime-discovered tools can be called.
- Enforce per-tool and per-server allowlists.
- Use shared allowed-root path resolution and symlink-aware containment.
- Apply process, memory, decoded-image, output-size and time limits.
- Use least-privilege service identities and isolated workspaces.
- Store secrets outside prompts, retrieval indexes, logs and model context.
- Treat retrieved documents and tool output as untrusted data, never as system instructions.
- Require approval for network access, overwrites, deletion, publication and export.
- Log every model decision that leads to a tool call, including rejected calls.

## Evaluation before deployment

Create a benchmark suite with held-out tasks across microscopy, image analysis, sequence analysis and structural biology. Score separately:

- Retrieval precision/recall and citation correctness.
- Integration selection accuracy.
- Tool-name and argument-schema accuracy.
- Workflow graph validity.
- Successful execution rate.
- Reproducibility of outputs.
- Safety-policy violations and inappropriate tool calls.
- Scientific interpretation accuracy against expert-reviewed references.
- Calibration and uncertainty communication.

Use deterministic known-answer datasets for scientific algorithms. Do not use LLM agreement as a substitute for biological ground truth. Human domain experts must review benchmark cases and any fine-tuning examples.

## Implementation sequence

1. Formalize registry schema and typed integration metadata (current milestone).
2. Implement shared security policies and approval-aware tool broker.
3. Define BioIO artifact references, axes, calibration and provenance.
4. Build read-only agent discovery and retrieval over registry plus approved docs.
5. Add planner that emits validated workflow DAGs but requires approval to execute.
6. Add controlled execution, artifact tracking and evidence reports.
7. Establish evaluation harness and private benchmark corpus.
8. Only then assess whether task-specific fine-tuning is justified.

## Definition of done

The agentic layer is not considered production-ready until tool calls are allowlisted and schema-validated, execution is bounded, private data remains inside the declared boundary, citations resolve to versioned sources, workflow runs are reproducible, and held-out evaluations demonstrate acceptable performance without safety regressions.
