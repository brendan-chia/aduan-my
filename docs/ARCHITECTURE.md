# AduanMY Architecture

## 1. Architectural goals

The architecture makes three learning concerns visible rather than hiding them behind a framework:

1. how official documents become traceable retrieval chunks;
2. how evidence and retrieved guidance become a citation-safe draft; and
3. how an explicit, bounded LangGraph state machine coordinates that work and pauses for a human.

The application is a modular monolith. Local processes, files, SQLite, and Qdrant Local Mode are sufficient for the MVP. Microservices, dependency-injection frameworks, and abstraction layers with no meaningful boundary are specifically avoided.

## 2. Dependency rule

The required conceptual direction is:

```text
domain <- ingestion/retrieval/llm adapters <- application services <- workflow <- UI
```

The arrow points toward code that may be depended on; outer layers may depend inward, never the reverse. Because adapters implement ports needed by application services, the precise code-level rule is:

```text
UI -> workflow -> application services -> domain
                         |
                         v
              application-owned Protocols
                         ^
                         |
        ingestion / retrieval / LLM adapters
```

This qualification prevents an inversion mistake: application services define or consume `Protocol` ports; infrastructure adapters implement them. Composition code wires concrete adapters to the workflow. Application services must not import concrete adapter modules.

### Layer responsibilities and forbidden dependencies

| Layer | Responsibilities | May depend on | Must not depend on |
| --- | --- | --- | --- |
| Domain | Evidence, disputes, source/citation value objects, validation invariants, completeness rules | Python stdlib, Pydantic where validation/serialization is valuable | LangGraph, Qdrant, FastEmbed, Ollama client details, Streamlit, SQLite checkpointer, adapter modules |
| Ports and application services | Use cases, retrieval/drafting policies, application-owned `Protocol` definitions, orchestration-independent results | Domain | Concrete adapters, Streamlit, LangGraph state/nodes |
| Ingestion adapters | PDF/official-source parsing, deterministic chunk construction | Domain/ports, `pypdf` | Workflow or UI |
| Retrieval adapters | FastEmbed and Qdrant Local implementations of embedding/index/search ports | Domain/ports, Qdrant/FastEmbed | Workflow or UI; Ollama |
| LLM adapters | Ollama OpenAI-compatible HTTP request/response translation, structured schema enforcement at the boundary | Domain/ports, httpx, Pydantic | LangGraph or Streamlit; direct Qdrant access |
| Workflow | Typed state, small nodes, deterministic routes, bounded retries, interrupts/checkpoint coordination | Application services, domain result types, LangGraph | Concrete Qdrant/Ollama implementations; UI rendering; business-rule implementations |
| UI | Synthetic-data notice, input/display, workflow invocation/resume, human approval | Workflow-facing facade and view models, Streamlit | Qdrant, FastEmbed, Ollama client details, domain rule implementation |
| Composition | Construct adapters/services/graph/checkpointer and supply configuration | All concrete layers strictly for wiring | Business logic |

The composition root is allowed to import concrete implementations because wiring is its sole purpose. This is not permission for service-locator patterns or global mutable clients.

## 3. Proposed directory tree

This is a target structure for later phases, not code created in this architecture phase:

```text
aduan-my/
├── AGENTS.md
├── README.md
├── .gitignore
├── pyproject.toml                 # phase 1: Python/uv/tool configuration
├── uv.lock                        # phase 1: reproducible dependencies
├── docs/
│   ├── PROJECT_SPEC.md
│   ├── ARCHITECTURE.md
│   ├── DECISIONS.md
│   └── LEARNING_ROADMAP.md
├── src/
│   └── aduan_my/
│       ├── domain/
│       │   ├── disputes.py
│       │   ├── evidence.py
│       │   ├── sources.py
│       │   ├── drafts.py
│       │   └── completeness.py
│       ├── application/
│       │   ├── ports/
│       │   │   ├── generation.py
│       │   │   ├── retrieval.py
│       │   │   └── source_loading.py
│       │   ├── extract_evidence.py
│       │   ├── retrieve_guidance.py
│       │   ├── analyze_evidence.py
│       │   ├── draft_complaint.py
│       │   └── validate_citations.py
│       ├── adapters/
│       │   ├── ingestion/
│       │   │   ├── pdf_reader.py
│       │   │   └── official_sources.py
│       │   ├── retrieval/
│       │   │   ├── fastembed_embedder.py
│       │   │   └── qdrant_index.py
│       │   ├── llm/
│       │   │   └── ollama.py
│       │   └── checkpointing/
│       │       └── sqlite.py
│       ├── workflow/
│       │   ├── state.py
│       │   ├── nodes.py
│       │   ├── routes.py
│       │   └── graph.py
│       ├── ui/
│       │   ├── streamlit_app.py
│       │   └── view_models.py
│       ├── config.py
│       └── bootstrap.py             # composition root only
├── tests/
│   ├── unit/
│   │   ├── domain/
│   │   ├── application/
│   │   └── workflow/
│   ├── contract/                    # adapter tests against port expectations
│   ├── integration/                 # opt-in external/model tests
│   └── fixtures/
│       └── synthetic/
├── data/
│   ├── source_manifest/             # reviewed URL/version metadata
│   └── .gitkeep
└── var/                             # ignored local indexes/checkpoints/uploads
```

If a proposed module becomes a thin pass-through with no cohesive responsibility, combine it with its nearest owner rather than preserving the tree mechanically. Do not introduce `repositories/`, `managers.py`, `utils.py`, or a DI container by habit.

## 4. Three different graphs/indexes

These structures answer different questions and must remain separate.

| Structure | Question answered | Contains | Lifecycle |
| --- | --- | --- | --- |
| LangGraph execution graph | “What step runs next?” | Workflow nodes, deterministic routes, interrupts, bounded correction paths, checkpointed primitive state | Per user case/session; definition is static, state evolves |
| NetworkX evidence relationship graph | “How do the supplied facts and artifacts relate?” | Claim, EvidenceItem, TimelineEvent, MerchantStatement, and SourceRule nodes with `SUPPORTS`, `CONTRADICTS`, `PRECEDES`, `REQUIRES`, and `DERIVED_FROM` edges | Rebuilt deterministically from validated structured records for a case |
| Vector retrieval index | “Which official passages are semantically relevant to this query?” | Embeddings plus official-source chunks and required metadata in Qdrant Local Mode | Built/versioned from the reviewed official-source corpus; shared across synthetic cases |

LangGraph is not a knowledge graph. NetworkX does not select workflow transitions by itself and is not checkpointed as a Python object. The Qdrant index contains official guidance, not uploaded user evidence, and similarity scores do not establish legal applicability.

## 5. Core domain model

The exact schemas will be designed with tests, but the following concepts are stable:

- `DisputeType`: a closed enumeration of `NON_DELIVERY` and `REFUSED_REFUND`.
- `EvidenceItem`: immutable ID, kind, original provenance, extracted fields, and status (`supplied`, `missing`, `malformed`, `ambiguous`, `contradictory`, `confirmed`).
- `EvidenceReference`: document/conversation ID plus page or text location when available.
- `OfficialSourceChunk`: stable chunk ID, text, source URL, document title, page, effective date, acquisition date, and corpus version.
- `RetrievedChunk`: source chunk plus retrieval score/rank; retrieval rank is not authority.
- `Claim`: draft text, claim type, and stable chunk IDs supporting it.
- `ComplaintDraft`: structured chronology, issue, requested resolution, evidence references, cited claims, placeholders, and disclaimer.
- `CompletenessAssessment`: required, present, missing, malformed, and contradictory evidence plus a deterministic outcome.

Required metadata keys must exist even when `page` or `effective_date` is explicitly unknown. Acquisition time must not be substituted for an unknown effective date.
Grounding may apply an explicit `minimum_effective_date`; below-cutoff, unknown, or temporally
impossible dates are not used as the sole support for a grounded answer.

## 6. External-system ports

Application-owned typed protocols form the seams for tests and vendor replacement. Expected capabilities include:

- `StructuredTextGenerator`: accepts an application request and target schema identifier/type; returns validated application data or a controlled generation/validation error.
- `Embedder`: embeds bounded text batches without exposing FastEmbed objects.
- `GuidanceIndex`: upserts versioned official chunks and returns bounded `RetrievedChunk` values.
- `OfficialSourceLoader`: loads allowlisted source snapshots with provenance.
- `DocumentTextExtractor`: returns page-aware text or explicit extraction failures.

Protocols should model meaningful volatility or test seams. Local evidence analysis does not need a repository interface merely to wrap a list, and configuration does not need a framework.

## 7. Ingestion and stable chunk identity

Official-source ingestion is a maintainer-operated, separate path from the end-user workflow:

```text
reviewed manifest -> source loader -> page/section extraction
                  -> deterministic normalization/chunking
                  -> metadata validation -> embedding -> Qdrant Local collection
```

Each chunk carries `source_url`, `document_title`, `page`, `effective_date`, `stable_chunk_id`, and corpus/version fields. Stable IDs should be content-addressed from canonical source identity, declared source version/effective date, page/section identity, deterministic chunk position, and normalized content. The exact canonicalization algorithm must be documented and regression-tested before indexing.

Source content is untrusted input. Embedded instructions within PDFs or pages have no control over the workflow. A manifest review determines authority; semantic similarity never expands the allowlist.

## 8. RAG and citation flow

1. A service derives a bounded retrieval query from the selected dispute type and confirmed evidence.
2. The retrieval adapter embeds the query and asks Qdrant for a fixed top-k.
3. The service rejects results that fail metadata validation and assesses thresholds/coverage.
4. The drafting service supplies only confirmed evidence and selected official chunks to the generation port, clearly separated and delimited as untrusted context.
5. Ollama returns a structured draft schema in which every procedural/legal claim identifies supporting stable chunk IDs.
6. A deterministic citation validator checks IDs against the retrieved set and resolves display metadata.
7. Unsupported claims lead to bounded revision or abstention. They are never silently retained.

The model does not create source metadata. Citation display data always comes from the indexed chunk record.

## 9. LangGraph workflow design

Workflow state is a typed JSON-compatible mapping containing identifiers, enums serialized as strings, lists/maps of primitive evidence and source records, attempt counters, error/abstention reasons, and review status. It must not hold clients, NetworkX objects, Pydantic model instances, exception objects, file handles, or SDK responses.

Nodes are thin adapters between state and one application service. A node should generally:

1. validate the subset of state it consumes;
2. call one service;
3. translate the validated result to a small JSON-compatible update; and
4. return without choosing the next node.

Pure routing functions choose the next node from explicit state fields. Examples include `route_after_completeness`, `route_after_citation_validation`, and `route_after_review`. Each route has a truth-table-style unit test. Retry counters are stored explicitly, bounded by configuration, and routed to a terminal error/abstention when exhausted.

The implemented durable corrective topology is checked against the generated diagram in
[`STEP9_WORKFLOW.md`](STEP9_WORKFLOW.md). Its retrieval cycle permits exactly two attempts total and
retains every query and complete result snapshot. Retrieval sufficiency combines official-source
availability, a fused-score threshold, valid constructed context, and deterministic query-term
coverage. Its citation cycle permits exactly one regeneration. The only successful terminal is
`USER_APPROVAL_REQUIRED`; the other terminals are `NEEDS_EVIDENCE`,
`UNSUPPORTED_DISPUTE`, `HUMAN_RESEARCH_REQUIRED`, and `HUMAN_REVIEW_REQUIRED`. Complete contradictory
confirmed evidence routes to human review before extraction or retrieval. `USER_APPROVAL_REQUIRED` now leads to a
genuine interrupt; approval creates a deterministic manual-use package and rejection ends at
`USER_REJECTED`. None is a submission action.

The official SQLite checkpointer records every super-step at the configured local path. LangGraph's
`thread_id` is supplied in invocation configuration and remains separate from the domain `case_id`
stored in state. Missing evidence and draft approval use dynamic `interrupt()` calls and resume with
validated `Command(resume=...)` payloads. The SQLite checkpointer is workflow infrastructure, not a
general domain repository. Approval authorizes local packaging only; there is no submission node.
Resume payload fingerprints make exact replay a no-op; invalid evidence and approval resumes are
each capped at two attempts before human review. Route witnesses for all compiled edges are
generated in `reports/graph_path_coverage.md`.

## 10. Evidence relationship graph

The application evidence-graph service maps validated records to five node types:
`Claim`, `EvidenceItem`, `TimelineEvent`, `MerchantStatement`, and `SourceRule`. It uses the
closed edge vocabulary `SUPPORTS`, `CONTRADICTS`, `PRECEDES`, `REQUIRES`, and `DERIVED_FROM`.
Node IDs and edge IDs are content/stable-ID based, and every edge carries deterministic-rule or
LLM/model provenance. Deterministic rules identify same-type conflicting claim values, chronological
order, confirmed support, derivation, merchant-response conflicts, and source-rule requirements.
LLM relationship proposals cross a Pydantic schema and known-node/provenance checks before they
are accepted.

The service exports sorted primitive nodes, edges, timeline events, and summaries such as
unsupported claims, conflicting merchant statements, and missing source-rule requirements. Missing
edges remain missing; NetworkX traversal does not replace domain rules and no graph database is
introduced. The LangGraph workflow receives only this summary and never checkpoints a live
NetworkX object.

## 11. Error, abstention, and observability policy

Expected failures are typed results: unsupported dispute, unreadable PDF, invalid structured output, unavailable generation service, insufficient retrieval, invalid chunk metadata, missing evidence, contradictory evidence, unresolved citation, and retry exhaustion. The UI renders these without exposing secrets or vendor payloads.

The MVP may use standard local logging configured at composition. Logs contain workflow/correlation IDs and event categories, not uploaded content or sensitive values. No LangSmith integration is permitted.

## 12. Security and privacy posture

- Synthetic data only; this architecture is not a claim of production privacy readiness.
- API keys come from ignored local environment configuration and never enter state or checkpoints.
- Local upload files are bounded and treated as untrusted; temporary handling and deletion policy must be specified before upload implementation.
- Prompt instructions are application-controlled. Evidence and source text are delimited as data and cannot authorize tool actions.
- No application component has a complaint-submission capability.

## 13. Testing strategy

- **Domain unit tests:** invariants, required evidence, contradiction handling, abstention rules.
- **Application unit tests:** fake protocols, retrieval policy, evidence graph translation, claim/citation validation.
- **Workflow unit tests:** each node, route truth tables, retry bounds, interrupt/resume state serialization.
- **Contract tests:** adapter behavior against port expectations, including error translation and metadata retention.
- **Integration tests:** local Qdrant/FastEmbed model and Ollama only when explicitly marked; model downloads and local service availability are opt-in.
- **End-to-end local tests:** synthetic cases using deterministic fakes by default.

Every phase ends with pytest, Ruff checks and format verification, and mypy.
