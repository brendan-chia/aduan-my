# AduanMY Architecture Decisions

This file is both a lightweight architecture decision record and the dependency register. Decisions are append-only in spirit: supersede an accepted decision with a new entry rather than silently rewriting the rationale after implementation depends on it.

## Decision status vocabulary

- **Accepted:** governs current work.
- **Proposed:** requires review before implementation.
- **Superseded:** retained for history and linked to its replacement.

## ADR-001 — Use a local modular monolith

**Status:** Accepted
**Decision:** Build one Python 3.12 application with explicit internal layers and local persistence. Do not introduce microservices, Docker, or a dependency-injection framework for the MVP.  
**Rationale:** The learning goals are RAG and state-machine engineering. Distributed deployment would add operational concepts without improving those lessons. Explicit constructor/function wiring at a small composition root is sufficient.  
**Consequences:** Boundaries are enforced by imports, reviews, typing, and tests rather than network APIs. A future deployment decision must not weaken the domain/application boundaries.

## ADR-002 — Protect the domain with application-owned ports

**Status:** Accepted
**Decision:** Domain code imports no LangGraph, Qdrant, FastEmbed, Ollama client details, Streamlit, or checkpointer types. Application-owned `Protocol` interfaces define meaningful external seams; adapters implement them.
**Rationale:** Vendor replacement, deterministic testing, and readable business rules should not require framework objects.  
**Consequences:** Vendor request/response translation happens once at adapter boundaries. Do not create interfaces around trivial in-memory collections or stable internal functions merely to claim abstraction.

## ADR-003 — Use an explicit bounded LangGraph state machine

**Status:** Accepted
**Decision:** Use LangGraph OSS for small orchestration nodes, pure deterministic routing, explicit JSON-serializable state, bounded correction attempts, SQLite checkpoints, and human interrupts. No autonomous multi-agent architecture or open-ended loops.  
**Rationale:** Visible control flow is a primary learning objective and a safety mechanism.  
**Consequences:** Business rules reside in domain/application services, not nodes. Route functions receive state and return a route without side effects. There is no submission node.

## ADR-004 — Keep execution, evidence, and retrieval structures separate

**Status:** Accepted (recorded)
**Decision:** LangGraph controls execution; NetworkX represents case-evidence relationships; Qdrant stores/searches embeddings of reviewed official guidance.  
**Rationale:** Each structure has a different semantic purpose. Combining them creates implicit routing and obscures provenance.  
**Consequences:** A raw NetworkX graph is reconstructed inside a service and is not stored in workflow state. User evidence is not added to the official-guidance vector collection.

## ADR-005 — Require structured generation and deterministic citation validation

**Status:** Accepted  
**Decision:** All Ollama output passes an explicit Pydantic schema. Procedural/legal claims must reference stable IDs from the retrieved chunk set, and a deterministic validator resolves metadata. Missing support causes bounded revision or abstention.
**Rationale:** Fluent text is not evidence. The application, not the model, owns citation integrity.  
**Consequences:** Free-form fallbacks and invented source metadata are prohibited. Schema or citation failure is visible and safely terminal after the configured retry limit.

## ADR-006 — Use a reviewed, versioned official-source corpus

**Status:** Accepted  
**Decision:** Maintainers curate an allowlist of official Malaysian sources and build a local index through deterministic ingestion. Every chunk retains source URL, document title, page, effective date, and stable chunk ID; unavailable values remain explicit rather than inferred.  
**Rationale:** Open-web retrieval at answer time weakens authority, reproducibility, and citation traceability.  
**Consequences:** Corpus freshness is a maintainer responsibility and the UI must not promise comprehensive or current legal coverage. Acquisition date and effective date remain distinct.

## ADR-007 — Synthetic data only

**Status:** Accepted  
**Decision:** Documentation, fixtures, demonstrations, indexes, uploads, and checkpoints must not use real personal or financial data.  
**Rationale:** This is a learning application without a production privacy/security program.  
**Consequences:** The UI provides conspicuous warnings. Automated PII detection is not promised and does not make real-data use acceptable.

## ADR-008 — Offline, fake-driven tests by default

**Status:** Accepted  
**Decision:** Default pytest runs use deterministic fakes behind protocols and cannot call Ollama, the network, or trigger model downloads. External/model tests are marked `integration` and opt-in.
**Rationale:** Tests must be reproducible, fast, and free to run.  
**Consequences:** Adapter contract tests and a small opt-in integration suite cover real boundaries; most behavior is proven without them. Each phase also runs Ruff and mypy.

## ADR-009 — Local model access through an application-owned interface

**Status:** Accepted  
**Decision:** Use Ollama through its local OpenAI-compatible HTTP endpoint only inside an LLM adapter implementing the application-owned structured-generation protocol. Do not use a hosted model API.
**Rationale:** This prevents provider data types and prompt mechanics from spreading through services and workflow code while keeping inference local for the learning project.
**Consequences:** Endpoint, API-key placeholder, model name, timeout, and bounded retry configuration live at the adapter/composition boundary. The local model must be installed and running; integration runs are explicitly opt-in.

## Approved dependency register

No dependency may be added to project configuration until it appears here with purpose, license, and cost status. Versions and transitive licenses will be captured by the lockfile and reviewed during the implementation bootstrap. License labels below describe the expected upstream license and must be verified when pinning.

| Dependency/tool | Purpose | Expected license | Free/paid status for this project |
| --- | --- | --- | --- |
| Python 3.12 | Runtime and standard library | PSF License | Free/open source |
| uv | Environment, dependency, lockfile, and command management | MIT OR Apache-2.0 | Free/open source |
| LangGraph OSS | Explicit state graph, interrupts, and checkpoint integration | MIT | Free/open source; hosted platform excluded |
| Pydantic | Typed validation and structured schemas | MIT | Free/open source |
| Qdrant client / Local Mode | Local vector storage and similarity search | Apache-2.0 | Free/open source; paid/hosted databases excluded |
| FastEmbed | Local embedding integration | Apache-2.0 | Free/open source; first model download uses network/storage |
| `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` model | Multilingual embedding weights | Apache-2.0 (recorded from the model card) | Free weights; local compute/storage required |
| SQLite / LangGraph SQLite checkpointer package | Local workflow checkpoints | SQLite public domain; `langgraph-checkpoint-sqlite` MIT | Free/local |
| `httpx` | Call Ollama's local OpenAI-compatible endpoint and translate transport errors at the adapter boundary | BSD-3-Clause | Free/open source; local inference service only |
| pypdf | Text extraction from text-based PDFs | BSD-3-Clause | Free/open source |
| NetworkX | In-memory typed evidence relationship graph | BSD-3-Clause | Free/open source; no graph database or hosted service |
| `types-networkx` | Strict mypy stubs for the NetworkX graph adapter | MIT | Free/open source; development-only typing support |
| Streamlit | Local learning UI | Apache-2.0 | Free/open source for local use; hosted services not required |
| pytest | Test runner and markers | MIT | Free/open source |
| Ruff | Linting and formatting | MIT | Free/open source |
| mypy | Static type checking | MIT | Free/open source |
| Hatchling | Build backend for the `src`-layout wheel | MIT | Free/open source |

Python's standard library should be preferred where it is clear and adequate. Development conveniences, type-stub packages, Streamlit components, HTTP clients, retry libraries, logging packages, and test plugins are **not implicitly approved**; record them here before adding them.

## Deliberately deferred decisions

The following require a focused ADR during the relevant roadmap phase:

- exact production official-source allowlist and redistribution rules;
- retrieval top-k, score threshold, reranking (if any), and evaluation dataset;
- local upload retention/deletion policy and checkpoint lifecycle;
- export format for an approved draft (manual copy is sufficient for MVP);
- exact package/version for LangGraph SQLite checkpointing after license verification.

None of these deferred decisions authorizes a new dependency or expands the MVP.

## ADR-013 — Reproducible hybrid retrieval evaluation

**Status:** Accepted  
**Decision:** Step 4 adds an application-owned `LexicalIndexPort`, a standard-library in-memory
Okapi BM25 adapter, and reciprocal-rank fusion in an application service. BM25 uses a fixed Unicode
NFKC/case-fold/word-token policy with `k1=1.5` and `b=0.75`. RRF combines rank positions rather
than incomparable cosine and BM25 score scales, uses `k=60`, deduplicates by stable chunk ID, and
breaks equal fused scores by chunk ID. The baseline takes 20 dense and 20 lexical candidates and
returns five final results. Every result exposes source ranks, raw scores, RRF contributions, and
complete citation metadata.

The versioned `synthetic-retrieval-v1` evaluation dataset has 24 manually labeled synthetic
questions: eight English, eight Bahasa Melayu, and eight mixed BM-English, with direct,
paraphrased, merchant-vocabulary, and unanswerable cases. Relevance judgments are explicit stable
document/chunk IDs. Recall and MRR exclude unanswerable items; zero-result rate includes every
item. Results are reported overall and per language for dense-only, lexical-only, and hybrid modes.
Before the first real-model run, regression minima were fixed at hybrid Recall@1 0.60, Recall@3
0.90, and MRR 0.70. Parameter changes must be disclosed as a new experiment rather than silently
overwriting this baseline.

**Rationale:** Dense retrieval can bridge multilingual paraphrases, while BM25 preserves exact
merchant terms and identifiers. RRF makes the combination scale-independent and auditable. Fixed
labels and computed metrics make regressions visible without subjective answer inspection or an
LLM judge.

**Consequences:** Hybrid may legitimately perform worse when a lexical exact match promotes an
irrelevant chunk; generated reports identify such query-level rank shifts instead of hiding them.
Dense retrieval still returns nearest neighbours for unanswerable questions, so zero-result rate
is a diagnostic rather than an abstention guarantee until a separately evaluated score policy is
introduced. No dependency was added: BM25, evaluation, JSON, hashing, and Markdown rendering use
the Python standard library. Existing FastEmbed and Qdrant dependency licenses and status remain
as recorded in ADR-012.

## ADR-010 — Bootstrap dependencies and stable domain identity

**Status:** Accepted  
**Decision:** Step 1 uses Pydantic 2 as its only runtime dependency; pytest, Ruff, and mypy
are development dependencies; Hatchling is the build backend. Stable domain identifiers use a
versioned `SHA-256` digest over compact JSON components. Text components are normalized with
Unicode NFKC, whitespace collapsing, and case folding. Source and chunk identities include
source/version/location/content inputs, while transient retrieval rank and score are excluded.
Original evidence and source text remain separate fields and are never overwritten by normalized
text.  
**Rationale:** These are the smallest approved tools needed for validated serialization, testing,
linting, typing, and a correct `src`-layout build. Versioned canonicalization makes identity
repeatable and allows a future migration without confusing old and new IDs.  
**Consequences:** Re-ingesting semantically unchanged text with only compatible Unicode, casing,
or whitespace differences produces the same ID. A material content, source-version, page/section,
or position change produces a different chunk ID. Supplied IDs are re-derived and rejected if they
do not match their content. The dependency configuration intentionally contains no LangGraph,
Qdrant, FastEmbed, Ollama client details, NetworkX, or Streamlit package. All listed tools are free/open source:
Pydantic, pytest, Ruff, mypy, and Hatchling use the MIT license; uv uses MIT OR Apache-2.0.

## ADR-011 — Reviewed snapshots and deterministic heading-aware ingestion

**Status:** Accepted  
**Decision:** Maintainers store reviewed source metadata in a version-controlled JSON manifest and
keep local snapshots beneath that manifest directory. Step 2 accepts UTF-8 `.txt`, `.md`,
`.markdown`, and text-based `.pdf` files. `pypdf` 5.x is the only new runtime dependency and is
confined to the document adapter. There is no downloader, crawler, OCR capability, embedding, or
vector database in this phase.  

Text normalization uses Unicode NFKC, canonical newlines, trimmed inline whitespace, and bounded
blank lines while preserving case and paragraph boundaries. Chunking never crosses a page or
recognized heading. Its versioned `heading_words_v1` policy defaults to 120 words with 20 words of
overlap. Document hashes include explicit page markers and normalized page text. Document IDs bind
the URL, jurisdiction, declared source version, effective date, and document content hash. Chunk
IDs additionally bind policy version, page, heading, ordinal, and chunk text. Retrieval rank and
download runtime are not identity inputs.  

**Rationale:** A reviewed local snapshot makes authority and provenance inspectable before semantic
retrieval exists. Page/heading boundaries keep concepts coherent, while bounded overlap retains
context near deterministic splits. Content-addressed, versioned identities make repeated ingestion
idempotent and make material changes observable.  

**Consequences:** Retrieval dates are declared manifest metadata and never substituted for unknown
effective dates. Duplicate source keys, paths, or URLs are rejected. Absolute paths, parent
traversal, symlink escapes, unsupported extensions, malformed UTF-8, empty input, failed PDF pages,
and PDFs without extractable text receive explicit errors or statuses. A partially text-based PDF
may produce chunks only when every non-extractable page is reported; a page extraction exception
fails that document instead of silently dropping the page. `pypdf` is BSD-3-Clause and free/open
source; version 5.9.0 is currently resolved in `uv.lock`.

## ADR-012 — Local multilingual dense retrieval baseline

**Status:** Accepted  
**Decision:** Use the application-owned `EmbeddingPort` and `VectorIndexPort` as the only service
dependencies for retrieval infrastructure. The concrete adapters use FastEmbed 0.8.x with
`sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` and Qdrant Client 1.18.x Local Mode.
The configured model and unnamed cosine collection both use exactly 384 dimensions; startup fails
closed when model configuration, produced vectors, or an existing collection has another size.
No LangChain wrapper, LLM, sparse vector, hybrid search, or hosted service is introduced.  

Qdrant data lives under `var/retrieval/qdrant/` and model files under
`var/retrieval/models/`. Stable chunk IDs map deterministically to UUID point IDs, and complete
chunk/citation records are stored as payload. A logical source identity consists of official URL,
jurisdiction, and document type. Re-indexing upserts the same point IDs, while a new document ID for
that source deletes older points before inserting the current version. Stale chunks from a changed
chunking policy are also removed.  

Dense search returns a bounded top-k (CLI default 5; service maximum 50) and supports exact
jurisdiction/document-type filters plus inclusive effective-date ranges. Unknown effective dates
do not satisfy a date-range filter. Similarity scores rank candidates but do not establish source
authority or legal applicability. Retrieval results structurally require both text and complete
citation metadata.  

**Rationale:** Ports keep local model/index choices replaceable and let ordinary tests use tiny,
deterministic bilingual fakes. Qdrant payload filters enforce non-semantic constraints before
ranking, and content-addressed point identity makes repeated local indexing safe.  

**Consequences:** Default pytest excludes `integration` and performs no model download. The opt-in
integration command may download approximately 220 MB on first use and stores it only in the
gitignored model cache. FastEmbed, Qdrant Client, and the selected model are Apache-2.0 and
free/open source; their transitive dependencies are recorded in `uv.lock`. Retrieval thresholds,
evaluation measurements, and hybrid search remain deferred. FastEmbed 0.8.0 reports that this model
uses mean pooling rather than the older CLS behavior; `uv.lock` preserves the tested baseline, and a
FastEmbed upgrade requires rerunning the bilingual retrieval evaluation before acceptance.

## ADR-014 — Narrow structured language-model boundary

**Status:** Accepted  
**Decision:** Step 5 introduces `LanguageModelPort` with exactly four typed tasks: extract dispute
facts, rewrite a retrieval query, draft a cited complaint, and grade evidence support. Every task
uses application-owned Pydantic request and response schemas. `DeterministicFakeLanguageModel` is
the offline default. `OllamaLanguageModel` alone imports the HTTP client and uses a single centrally
configured model name (default `qwen2.5:1.5b`), a 120-second request timeout, one HTTP transport
attempt, and at most one application-level repair after malformed structured output. Provider,
timeout, and malformed-output failures become AduanMY exceptions without provider payloads. No
LangGraph dependency or workflow routing is introduced.

Prompts use application-controlled system rules plus a labeled JSON envelope. User evidence and
retrieved passages are explicitly untrusted data, cannot change routing or permissions, and cannot
authorize tools or submission; the adapter supplies no tools. Deterministic reference validation
rejects evidence and chunk IDs absent from the request. Logging records only sanitized event,
task, attempt, provider, and numeric provider-code fields. Configuration defaults to the fake;
`ADUANMY_OLLAMA_API_KEY` is validated only when Ollama is selected.

**Rationale:** Four business-shaped methods prevent a generic generation API from becoming an
unreviewed prompt or tool escape hatch. Application-owned records make offline tests deterministic
and let another provider replace Ollama without changing application services. A single bounded
repair demonstrates schema correction while preventing open-ended model loops.

**Privacy, quota, and cost:** Ollama inference is local and does not require a hosted model quota or
remote API key. The configured model must be downloaded into the local Ollama installation, and
runtime speed and quality depend on local hardware and model size. AduanMY remains
synthetic-data-only because local execution does not itself provide production privacy, retention,
access-control, or security guarantees. The local smoke test is marked `integration`, excluded by
default, and requires a running Ollama service. `httpx` is BSD-3-Clause, free/open source, and is
used only at the adapter boundary.

**Consequences:** Provider SDK clients, requests, responses, exceptions, and schema types never
cross the adapter. The port cannot submit complaints, select workflow routes, call tools, or accept
arbitrary prompts. Adding a provider requires the same four methods, structured validation and
bounded repair policy, safe prompt separation, sanitized logging, and controlled error translation;
only composition wiring changes.

## ADR-015 — Explicit grounded RAG service before workflow orchestration

**Status:** Accepted  
**Decision:** Step 6 composes the existing hybrid-retrieval and `LanguageModelPort` boundaries in a
plain application service. The stages remain separate functions or typed calls: retrieve, filter
and construct context, request structured generation, verify citations, and render. No LangGraph,
LCEL, prebuilt chain, or LLM judge is introduced.

Context construction preserves retrieval order and selects only whole chunks under configurable
maximum chunk and character budgets. It never truncates chunk text. Every selected chunk receives
a request-local `[SRC-NNN]` token, and the result preserves all retrieved candidates plus the exact
token, text, metadata, and retrieval diagnostics sent to the model. Retrieval relevance uses an
explicit configured fused-score floor; it is a selection policy, not answer confidence. Answer
confidence remains `not_estimated` because citation validity does not establish factual or legal
certainty.

The existing structured complaint task accepts an optional guidance question. The RAG service uses
only its structured cited claims. Every claim must cite one or more supplied tokens. A deterministic
validator rejects missing tokens, malformed/invented identifiers, well-formed but unsupplied tokens,
and output that labels itself as legal advice. Rendering happens only after validation and resolves
source titles, URLs, and locations from retained citation metadata rather than model output.

No results, below-threshold results, conflicting source versions, an unusable context budget,
generation failure, or citation failure returns the explicit `insufficient_evidence` outcome. The
conflict policy detects inconsistent content for one chunk ID and multiple effective dates for the
same official URL/title identity. It does not pretend to understand semantic contradictions in raw
prose; such conflicts need explicit structured evidence in a later analysis phase.

**Rationale:** Keeping the pipeline inspectable demonstrates exactly which retrieved material
reached generation and exactly which deterministic check authorized rendering. Request-local tokens
make citations easy for a model to emit while the application retains authoritative stable chunk
IDs and metadata. Conservative abstention is safer than repairing or reconciling missing,
irrelevant, stale, ambiguous, or contradictory support.

**Consequences:** The service is independently unit-testable with deterministic retrieval and LLM
fakes. Prompt injection inside retrieved text remains data because the Ollama prompt boundary keeps
system rules and retrieved content separate and supplies no tools. Workflow state and human
approval remain deferred; no output can submit or communicate a complaint.

## ADR-016 — First LangGraph is linear and ephemeral

**Status:** Accepted  
**Decision:** Step 7 introduces LangGraph 1.2.x only as a low-level orchestration layer around the
existing application services and ports. The graph is a fixed sequence from `START` through
`validate_case`, `extract_facts`, `retrieve_guidance`, `draft_complaint`, and
`validate_citations` to `END`. Graph construction is separate from focused node modules. Runtime
dependencies are supplied to the builder and captured by node factories; no provider client,
retrieval connection, or service object enters state or exists as a global singleton. No prompts
appear in graph construction.

`DisputeWorkflowState` is a schema-versioned `TypedDict` whose leaves are JSON primitives. Nested
application/domain models are converted to primitive maps at node boundaries and reconstructed only
for a service call. Pydantic `TypeAdapter` validates initial state and JSON round trips. A reducer
appends content-free `{node, status}` workflow events; standard logging emits only those two fields
and never evidence or generated text.

The extraction node records proposed facts, while drafting consumes only separately supplied
user-confirmed facts. Retrieval or generation abstention is recorded as
`insufficient_evidence`; because this phase intentionally has no routing, downstream nodes return
explicit skipped events. Node exceptions are not retried or hidden. The graph compiles without a
checkpointer, store, cache, interrupts, conditional edges, retry policy, or persistence. LangSmith
may be present as a transitive LangGraph package dependency but AduanMY does not configure or import
it and performs no tracing integration.

**Rationale:** A fixed graph makes state channels, partial node updates, reducers, dependency
binding, compilation, invocation, and topology inspection visible before adding durability or human
control. It avoids attributing later-phase capabilities to the framework before AduanMY actually
configures them.

**Consequences:** The deterministic fake-based workflow can run end to end and every node remains
unit-testable as a normal callable. The checked-in Mermaid diagram is asserted against
`draw_mermaid()` from the compiled graph. This phase does not survive process failure, resume a
case, pause for review, branch around failures, revise invalid drafts, or provide approval.

## ADR-017 — Corrective RAG routing is deterministic and bounded

**Status:** Accepted  
**Decision:** Step 8 replaces the linear graph with conditional business-outcome routes. Evidence
completeness is decided from confirmed evidence rules before retrieval. Retrieval sufficiency
requires an official-source result, a configured fused-score floor, usable context, and configured
lexical query coverage; no language-model judgment selects the route. A weak first retrieval may
invoke one structured query rewrite, but the workflow permits exactly two retrieval attempts total.
Exhaustion stops at `HUMAN_RESEARCH_REQUIRED`.

Citation validation remains deterministic. The first invalid draft may invoke one regeneration,
and a second failure stops at `HUMAN_REVIEW_REQUIRED`. A verified draft stops at
`USER_APPROVAL_REQUIRED`. These are terminal review or escalation outcomes, not submission
authority, and the graph contains no submission node or external communication edge.

Attempt counters and the full ordered history of attempted queries, retrieved candidates, selected
context, sufficiency signals, and failure reasons remain in JSON-compatible workflow state. Pure
route functions inspect only state, all cycles have counter-enforced exits, and the checked Mermaid
topology is generated from the compiled graph.

**Rationale:** Corrective retrieval is useful for learning only when every decision is inspectable
and termination can be proven. Combining independent retrieval signals avoids treating either a
single similarity score or a model's confidence statement as evidence of sufficient grounding.

**Consequences:** The graph may perform at most two retrieval calls and two citation validations
per invocation. Weak retrieval and unsupported citations fail closed to named human outcomes.
SQLite checkpoint/resume and LangGraph interrupt handling remain separate follow-up work; the
current approval outcome records a safe boundary and cannot submit a complaint.

## ADR-018 — Durable local checkpoints use LangGraph SQLite

**Status:** Accepted  
**Decision:** Step 9 adds the official `langgraph-checkpoint-sqlite` package, constrained to
`>=3.1,<4`, and uses its synchronous `SqliteSaver` at the composition boundary. The dependency is
open source under the MIT license and free to use. Its purpose is durable local LangGraph
checkpoint persistence across process restarts; it is not a domain repository and does not add a
hosted service or paid dependency.

The SQLite file path comes from `AppConfig`. Every durable invocation supplies a LangGraph
`thread_id`, while the consumer-dispute `case_id` remains a separate value inside workflow state.
A thread is the persistence cursor for one execution history; a case identifier is the domain
identity shown to the application. Tests deliberately use different values to prevent accidental
coupling.

Missing-evidence and final-approval nodes use the official dynamic `interrupt()` API and resume
with `Command(resume=...)`. Resume payloads are validated structured data. Invalid input produces
a state update and a conditional edge back to exactly one new interrupt rather than an interrupt
loop inside one node. Complaint packaging occurs only after a validated approval and is
deterministic/idempotent; duplicate resume commands against a completed thread cannot create a
second package. Checkpoint inspection exposes identifiers, timestamps, graph status, outcome, and
content-free workflow events only.

**Rationale:** A file-backed checkpointer makes stop/restart/resume behavior observable without
introducing hosted infrastructure. Following LangGraph's interrupt rules prevents model calls and
other work before an interrupt from being replayed when its node restarts.

**Consequences:** Local checkpoint databases contain complete workflow state and therefore remain
synthetic-data-only under the MVP policy. Default application composition must not use in-memory
persistence; `InMemorySaver` is permitted only in unit tests. The application still has no
submission capability.

## ADR-019 — Final hardening remains fake-first and fail-closed

**Status:** Accepted
**Decision:** The final hardening phase adds three complete synthetic scenarios, fake-only end-to-end
tests, adversarial boundary tests, an opt-in Ollama smoke test, retrieval and compiled-graph route
reports, and documentation of threats and limitations. It does not add a provider, a hosted service,
OCR, web search, PII storage, or a submission capability.

Contradictory confirmed facts route to `HUMAN_REVIEW_REQUIRED` before extraction or retrieval.
Unsupported dispute values route to a distinct `UNSUPPORTED_DISPUTE` terminal. Source freshness is
an explicit `minimum_effective_date` policy; a source with an impossible effective date or a date
below that configured cutoff is excluded from grounding and produces `stale_source_metadata` when no
usable alternative remains. Unknown effective dates remain explicit and are not fabricated.

Evidence resume payloads reject duplicate IDs. Every resume command receives a content-free SHA-256
fingerprint; replaying the same command is a no-op. Invalid evidence and approval resumes are each
bounded to two distinct attempts before human review. Citation regeneration remains bounded to one
repair after the first failed validation, and retrieval remains bounded to two attempts.

**Rationale:** The final acceptance criteria are safety and inspectability criteria, not feature
count. A deterministic fake-first path makes the three scenarios reproducible and keeps the default
quality gate offline. Explicit terminals and counters make failure and termination visible rather
than relying on provider behavior or an implicit loop.

**Consequences:** The new reports show route/edge coverage and synthetic retrieval metrics, but neither
is evidence of legal correctness, production security, comprehensive Malaysian coverage, or safe use
with real consumer data. The dependency review remains in
[`docs/DEPENDENCY_REVIEW.md`](DEPENDENCY_REVIEW.md); every current direct dependency remains needed
for the documented MVP path, while Ollama is optional and local.
