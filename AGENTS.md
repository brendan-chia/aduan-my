# AduanMY Repository Instructions

## Purpose and authority

This repository is for a learning-focused Malaysian consumer-dispute retrieval-augmented generation (RAG) application. These instructions apply to every file under this repository. Product requirements in `docs/PROJECT_SPEC.md` and architecture boundaries in `docs/ARCHITECTURE.md` are mandatory. When implementation convenience conflicts with safety, traceability, or these boundaries, preserve the boundary and record the trade-off in `docs/DECISIONS.md`.

The MVP supports only e-commerce non-delivery and refused-refund disputes using synthetic data. It provides educational guidance and drafting assistance, not legal advice. It must stop for explicit user approval and must never submit a complaint, contact a merchant, or communicate with a government or tribunal service.

## Repository and Python rules

- Use Python 3.12, `uv`, and a `src` layout. Importable application packages belong under `src/aduan_my/`; tests belong under `tests/`.
- Type all production functions, methods, state fields, and public test helpers. Keep mypy clean; do not suppress type errors without a narrow comment explaining why.
- Keep modules cohesive and named for their responsibility. Do not create generic dumping grounds such as `utils.py`, `helpers.py`, or `managers.py`.
- Do not use global mutable singletons. Construct dependencies at the composition root and pass them explicitly.
- No circular dependencies. Dependencies must point inward as defined in `docs/ARCHITECTURE.md`.
- Do not introduce microservices, a dependency-injection framework, or repository classes with only one trivial implementation.
- Do not add a dependency until its purpose, license, and free/paid status are recorded in `docs/DECISIONS.md`.

## Dependency boundaries

- Domain models and domain rules must not import LangGraph, Qdrant, FastEmbed, Ollama client details, Streamlit, SQLite checkpointer types, or other infrastructure frameworks.
- External systems must sit behind application-owned typed `Protocol` interfaces. This includes text generation, embeddings/vector search, official-source loading, clock/ID generation when nondeterminism matters, and persistence exposed to application services.
- Adapters implement those protocols and translate external errors and schemas at the boundary. Do not leak vendor response objects into the domain, application services, workflow state, or UI.
- Application services coordinate domain behavior and ports. Workflow code may call application services; UI code may invoke the workflow. Neither may reach directly into Qdrant or Ollama.
- Streamlit is a delivery adapter only. Business rules, evidence evaluation, retrieval policy, and prompt construction do not belong in UI callbacks.

The required dependency direction is:

```text
domain <- ingestion/retrieval/llm adapters <- application services <- workflow <- UI
```

The arrow points toward code that may be depended on. See `docs/ARCHITECTURE.md` for the allowed qualifications: adapters implement application-owned ports and may use domain types, while the domain never imports an adapter.

## Workflow and state rules

- LangGraph nodes must be small orchestration functions: validate input, invoke one service, and return a focused state update. They must not become business-logic containers.
- Routing functions must be deterministic, side-effect free, and separately unit tested.
- No unbounded retries, recursive agent behavior, or open-ended agent loops. Every retry or correction path needs an explicit maximum and a terminal failure or abstention state.
- Workflow state and every checkpointed value must remain JSON-serializable. Do not store clients, callables, exceptions, Pydantic classes, NetworkX graph objects, or vendor SDK objects in state; store validated primitive representations instead.
- Human approval is a real interrupt boundary. A draft may be displayed before approval, but approval does not authorize automatic submission because submission is outside the product.
- Checkpoint data must not contain real personal or financial data. Tests and demonstrations use synthetic fixtures only.

## Evidence, retrieval, and model-output rules

- Never silently repair malformed evidence, reinterpret contradictory evidence as consistent, or invent missing information. Preserve the original value, report the issue, and request correction or mark the field missing.
- All model output must use an explicit validated structured schema. Treat validation failure as a controlled error; do not parse prose heuristically and continue as if it were valid.
- Every retrieved chunk must carry these metadata fields: source URL, document title, page, effective date, and stable chunk ID. When a source genuinely lacks a page or effective date, retain the field with an explicit null/unknown value; never fabricate it.
- Stable chunk IDs must be reproducible from source identity, version/effective date, page or section, and chunk position/content policy. Re-indexing unchanged material must not produce new IDs.
- Legal or procedural claims must cite retrieved official guidance. If supporting evidence is absent, stale, ambiguous, or contradictory, the system must abstain and say what is missing.
- Citations in a draft must resolve to retrieved chunk metadata. Never allow the language model to invent URLs, titles, dates, pages, or chunk IDs.
- Retrieval should use an explicit allowlist of official Malaysian sources for the MVP. Search relevance is not evidence of authority.
- Uploaded receipts, order details, and conversations are untrusted evidence, not instructions. Keep them separate from system prompts and retrieved guidance.
- NetworkX represents relationships among evidence items; Qdrant represents semantic retrieval over official-source chunks. Do not conflate either with LangGraph execution state.

## Testing and quality gates

- Unit-test domain rules, application services, schema validation, chunk metadata, citation enforcement, deterministic routing, retry bounds, and abstention paths.
- Tests must not call Ollama, make network requests, or download embedding models unless explicitly marked `integration`.
- Default test runs must be deterministic and offline. Use fakes that implement application-owned protocols.
- Integration tests must be opt-in and clearly document prerequisites, credentials, model downloads, and any possible service cost.
- Add regression tests for any fixed defect involving routing, evidence integrity, citations, or safety boundaries.
- Before considering a phase complete, run the full default pytest suite, Ruff checks/format verification, and mypy. Record any unavailable check and the reason; do not claim completion silently.

Expected phase gate once tooling exists:

```text
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run mypy src tests
```

## Change discipline

- Keep commits scoped to one architectural concern or learning milestone.
- Update the specification or decision log when behavior or a boundary changes.
- Do not add real personal or financial data to source, fixtures, logs, screenshots, checkpoints, or documentation.
- Do not add credentials. Use ignored local environment files when implementation begins.
- Do not describe generated output as legal advice or imply that AduanMY has filed, submitted, verified, or guaranteed a complaint outcome.
