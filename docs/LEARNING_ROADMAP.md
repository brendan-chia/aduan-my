# AduanMY Learning Roadmap

## How to use this roadmap

Each phase adds one observable concept and ends with an offline demonstration, tests, and a short written reflection. Do not jump to UI polish before the underlying domain, retrieval, and workflow behaviors can be exercised with deterministic tests. A phase is complete only after pytest, Ruff checks/format verification, and mypy pass.

The roadmap is intentionally incremental. It does not authorize any excluded technology or real-data use.

## Phase 0 — Architecture and governance

**Goal:** Agree on product boundaries, layer responsibilities, safety rules, and learning sequence before application code exists.

**Work:**

- Review `AGENTS.md`, project specification, architecture, decisions, and this roadmap for consistency.
- Confirm the two supported dispute types and synthetic-data-only policy.
- Confirm there is no runtime code, dependency configuration, or model download in this phase.

**Learning check:** Explain in your own words why LangGraph, NetworkX, and Qdrant are three different structures.

**Exit evidence:** The seven requested files exist and agree on boundaries. This phase's quality check is document review because there is no Python project yet.

## Phase 1 — Bootstrap the typed Python project

**Goal:** Establish a reproducible Python 3.12 `uv` project and enforce inward dependency boundaries.

**Work:**

- Add `pyproject.toml`, `uv.lock`, `src/aduan_my`, and test directories.
- Pin only dependencies already approved in `docs/DECISIONS.md`; verify licenses while locking.
- Configure pytest markers, Ruff, and strict-enough mypy settings.
- Add a minimal import-boundary test or documented review check without adding an unapproved architecture tool.

**Learning check:** Demonstrate why a `src` layout catches accidental imports that a repository-root package can hide.

**Exit evidence:** An empty typed package passes pytest, Ruff check/format check, and mypy offline.

## Phase 2 — Model the domain and evidence rules

**Goal:** Implement framework-independent value objects and deterministic completeness rules.

**Work:**

- Define the closed dispute taxonomy, evidence/provenance records, official chunk metadata, claims, drafts, and assessment results.
- Encode required evidence separately for non-delivery and refused-refund cases.
- Represent missing, malformed, ambiguous, contradictory, and confirmed information explicitly.
- Test that no domain module imports LangGraph, Qdrant, Ollama, FastEmbed, or Streamlit.

**Learning check:** Given a synthetic contradictory order date, show why preserving the contradiction is safer than silently selecting one value.

**Exit evidence:** Table-driven tests cover positive, missing, malformed, and contradictory fixtures for both dispute types.

## Phase 3 — Build deterministic official-source ingestion

**Goal:** Turn a small reviewed official corpus into traceable chunks before adding semantic search.

**Work:**

- Record a reviewed source manifest and snapshot/version policy in a new ADR.
- Implement the document/source-loading ports and `pypdf` adapter.
- Define and test normalization, chunk boundaries, required metadata, and stable chunk identity.
- Fail visibly on image-only PDFs or missing metadata; never invent page/effective date values.

**Learning check:** Re-index the same fixture twice and prove stable chunk IDs are unchanged; modify source content and explain the expected identity change.

**Exit evidence:** Synthetic/local source fixtures produce deterministic chunks with URL, title, page, effective date, and stable ID fields.

## Phase 4 — Add local embeddings and vector retrieval

**Goal:** Learn the full retrieval path using FastEmbed and Qdrant Local Mode.

**Work:**

- Implement `Embedder` and `GuidanceIndex` adapters.
- Use `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` with documented first-download behavior.
- Keep model-download tests marked `integration`; default tests use fakes.
- Create a small bilingual/synthetic query evaluation set tied to the reviewed corpus.
- Record chosen top-k and threshold policy in an ADR based on measured results.

**Learning check:** Inspect false positives and explain why vector similarity selects candidates but cannot prove authority or applicability.

**Exit evidence:** An opt-in local integration test retrieves expected chunks, while the complete default suite remains offline.

## Phase 5 — Build the NetworkX evidence relationship service

**Goal:** Make evidence completeness and contradictions explainable as relationships without confusing this graph with retrieval or execution.

**Status:** Implemented in `aduan_my.application.evidence_graph`. The service uses stable IDs,
deterministic contradiction/timeline/rule checks, schema-validated LLM proposals, provenance on
every edge, deterministic JSON export, and a JSON-safe workflow summary.

**Work:**

- Convert domain evidence to typed NetworkX nodes/edges within an application service.
- Apply deterministic completeness rules and return serialized results.
- Ensure workflow-facing data is primitive/JSON-compatible and no NetworkX object crosses the service boundary.

**Learning check:** Draw one evidence graph for each dispute type and trace which missing node/edge produces which completeness result.

**Exit evidence:** Unit tests show relationship construction, missing edges, contradictions, and repeatable serialization.

## Phase 6 — Add structured Ollama generation behind a port

**Goal:** Learn schema-constrained LLM use without coupling the application to the provider.

**Work:**

- Implement the `StructuredTextGenerator` protocol and deterministic fake first.
- Define evidence-extraction and complaint-draft schemas with Pydantic.
- Implement the Ollama adapter with explicit endpoint/model configuration, timeouts, bounded attempts, and translated errors.
- Delimit uploaded evidence and retrieved passages as untrusted data.
- Keep real service calls in explicitly marked integration tests and document possible quota/cost.

**Learning check:** Feed malformed fake model output and demonstrate that validation stops it rather than heuristically repairing it.

**Exit evidence:** Application-service tests pass entirely with fakes; an optional credentialed smoke test validates the adapter contract.

## Phase 7 — Enforce citations and abstention

**Goal:** Make grounded generation measurable and fail closed on unsupported claims.

**Work:**

- Require stable chunk IDs on every procedural/legal claim in the draft schema.
- Resolve source display metadata from retrieved records, never generated text.
- Implement deterministic validation for unknown IDs, missing support, missing metadata, and contradictory guidance.
- Define a small bounded revision count and terminal abstention behavior.

**Learning check:** Deliberately generate an invented citation and show exactly where it is rejected.

**Exit evidence:** Tests prove uncited or fabricated claims cannot reach the reviewable-draft state.

## Phase 8 — Assemble the LangGraph workflow

**Goal:** Express the use case as an inspectable state machine with checkpoint/resume.

**Work:**

- Define JSON-serializable state and state-version policy.
- Implement one small node per application operation and pure route functions.
- Add explicit attempt counters, terminal error/abstention routes, and human interrupts.
- Configure the local SQLite checkpointer at the composition root.
- Test nodes and routing truth tables separately before end-to-end graph tests.

**Learning check:** Trace one happy path, one missing-evidence path, and one citation-failure path from saved state without relying on an LLM to choose routes.

**Exit evidence:** Synthetic fake-driven tests pause, checkpoint, resume, and terminate predictably. No route is unbounded and no submission state exists.

### Step 8–9 implementation note

The first Step 8 increment replaces the Step 7 linear graph with deterministic evidence,
retrieval, citation, and final-outcome routing. Retrieval has two attempts total; citation
validation has two attempts total (one regeneration). Full query/result attempt history remains in
JSON state. The checked topology and successful/exhausted traces are documented in
`STEP8_WORKFLOW.md`. Step 9 adds the configured SQLite checkpointer, distinct thread and case
identities, validated missing-evidence and final-approval interrupts, safe rejection, deterministic
manual packaging, duplicate-resume protection, and a content-free checkpoint inspection command.
The durable topology and restart trace are documented in `STEP9_WORKFLOW.md`.

## Phase 9 — Add the thin Streamlit UI

**Goal:** Expose the workflow without moving rules into UI callbacks.

**Work:**

- Show limitations and require synthetic-data acknowledgement before intake.
- Display evidence provenance/status, missing evidence, retrieved passages, citation details, and graph phase.
- Support evidence confirmation and draft approve/reject/revise interrupts.
- Keep Streamlit isolated from Qdrant and Ollama; invoke only the workflow-facing composition/facade.
- Specify local upload and checkpoint retention before handling files.

**Learning check:** Demonstrate the same application service in a unit test without Streamlit and explain why this proves separation.

**Exit evidence:** Both supported scenarios work locally with synthetic data and there is no submission control or submission adapter.

## Phase 10 — Evaluate, document, and harden the learning MVP

**Goal:** Measure the system's limits and make failures understandable.

**Work:**

- Create a versioned synthetic evaluation set covering retrieval, extraction, completeness, citations, abstention, and workflow routes.
- Report retrieval hit rate at k and citation validity separately from prose quality.
- Review logs/checkpoints for accidental content leakage.
- Test unavailable Ollama, unavailable/corrupt index, unreadable PDF, stale/unknown source dates, and checkpoint resume failures.
- Update README usage instructions and every deferred ADR that implementation resolved.

**Learning check:** Write a short failure analysis separating retrieval failure, generation failure, evidence insufficiency, and workflow failure.

**Exit evidence:** Quality gates pass; limitations and evaluation results are documented; a clean environment can reproduce the local demo without Docker.

## Ideas explicitly postponed beyond the MVP

Do not quietly pull these into a phase: more dispute types, OCR, production authentication, real-user data, cloud deployment, source crawling, rerankers, multilingual quality claims, multi-agent systems, analytics platforms, external messaging, or complaint submission. Each would require a new product decision, risk review, and dependency review.
