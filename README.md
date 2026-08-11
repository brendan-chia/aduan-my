# AduanMY

AduanMY is a learning-focused Malaysian consumer-dispute RAG project. Its first version will help a user organize **synthetic** e-commerce evidence for either non-delivery or a refused refund, retrieve relevant official Malaysian consumer guidance, identify missing evidence, and prepare a cited complaint draft for the user to review.

The project is intentionally an educational assistant, not legal advice. It will never automatically submit a complaint, contact a merchant, or send data to a government body or tribunal. A human approval pause is part of the workflow, but even an approved draft remains for the user to copy or export manually.

## Current status

Steps 1 through 8 are implemented: the repository has a Python 3.12 `uv` project, an immutable
framework-independent domain model, centralized environment configuration, and a deterministic
official-source ingestion pipeline for UTF-8 text, Markdown, and text-based PDFs. It also has a
completely local hybrid-retrieval baseline using FastEmbed, Qdrant Client Local Mode, BM25, and
reciprocal-rank fusion. Structured Gemini generation sits behind an application-owned port, with
an offline deterministic fake as the default. A bounded corrective LangGraph workflow now
orchestrates the existing services. Evidence-graph and UI frameworks remain uninstalled.

The governing documents are:

- [Project specification](docs/PROJECT_SPEC.md): MVP behavior, requirements, safety rules, and acceptance criteria.
- [Architecture](docs/ARCHITECTURE.md): dependency boundaries, proposed source tree, workflow, and data design.
- [Decisions](docs/DECISIONS.md): accepted architecture decisions and the approved dependency register.
- [Learning roadmap](docs/LEARNING_ROADMAP.md): staged implementation plan and learning outcomes.
- [Contributor instructions](AGENTS.md): mandatory coding, testing, safety, and dependency rules.

## MVP at a glance

The future workflow will:

1. accept synthetic receipts, order details, and merchant conversations;
2. validate and extract evidence without silently repairing it;
3. retrieve official Malaysian guidance from a local Qdrant index;
4. build an evidence relationship graph with NetworkX;
5. report missing or contradictory evidence;
6. draft only claims that can be supported with citations; and
7. pause for explicit user review and approval, with no submission capability.

Only two dispute types are in scope: e-commerce non-delivery and refused refunds. The MVP is a local Python 3.12 application using LangGraph OSS, SQLite checkpointing, Qdrant Local Mode, FastEmbed, Gemini behind an application-owned interface, and Streamlit.

## Setup and developer workflow

Install Python 3.12 dependencies from the lockfile:

```text
uv sync
```

The distribution is named `aduanmy`; Python imports use the architecture-mandated
`aduan_my` package from the `src` layout. Run the offline quality checks with:

```text
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run mypy src
```

The stricter repository gate also checks typed test helpers with `uv run mypy src tests`.

Tests use fakes by default. Gemini calls, network access, and embedding-model downloads are
restricted to explicitly marked integration tests.

Application settings are loaded once with `aduan_my.load_config()` and passed explicitly. Supported
variables are documented in `.env.example`. The application does not load that file itself; export
the values into the process environment or use it with your local environment manager.

## Structured language-model boundary

`LanguageModelPort` exposes only four structured operations: fact extraction, retrieval-query
rewriting, cited complaint drafting, and evidence-support grading. Every operation has an explicit
Pydantic request and response. The default `fake` provider is deterministic and offline. Select
Gemini only by setting `ADUANMY_LANGUAGE_MODEL_PROVIDER=gemini`; only then is `GEMINI_API_KEY`
required. The model name, request timeout, and zero-or-one repair attempts are configured centrally
through `.env.example`. One invalid response may be regenerated once; a second fails closed.

Uploaded evidence and retrieved source passages are untrusted data. The Gemini adapter places them
in a labeled JSON data envelope beneath application-controlled system rules, enables no tools, and
does not grant routing or submission permissions. Logs contain event categories, task names,
attempt counts, and sanitized provider codes—never evidence text, model output, or API keys.

### Gemini quota and privacy limitations

Gemini API quota is service-side and can change by model, project, region, and usage tier. Limits
may include requests per minute, input tokens per minute, and requests per day; exceeding any limit
can return `429 RESOURCE_EXHAUSTED`. Inspect active limits in Google AI Studio rather than assuming
a fixed free allowance. See Google's current
[rate-limit documentation](https://ai.google.dev/gemini-api/docs/rate-limits).

Google's terms state that content sent through unpaid Gemini services may be used to improve Google
products and may be processed by human reviewers; they explicitly warn against submitting
sensitive, confidential, or personal information. Paid-service data treatment differs, but it does
not make this learning project production-privacy-ready. See the current
[Gemini API terms](https://ai.google.dev/gemini-api/terms). AduanMY therefore permits synthetic data
only regardless of billing tier. Do not send real receipts, names, addresses, order IDs, payment
details, or conversations.

The credentialed smoke test is opt-in and may consume quota or incur cost:

```text
uv run pytest -m integration tests/integration/test_gemini_smoke.py
```

To add another provider, implement the four methods of `LanguageModelPort` using only the
application request/response schemas. Keep its client, credentials, timeout types, request objects,
response objects, and error payloads inside its adapter; validate structured JSON, apply no more
than one repair, translate failures into AduanMY language-model exceptions, and wire it in
`bootstrap.build_language_model`. Application services and tests should not change.

## Grounded RAG service

`GroundedRagService` implements an explicit, framework-free pipeline:

```text
question -> hybrid retrieval -> deterministic context -> structured generation
         -> citation verification -> rendering or insufficient_evidence
```

Retrieval returns complete chunks and separate dense, lexical, and fused-score diagnostics. A
deterministic policy filters candidates and selects a whole-chunk prefix under configured chunk and
character limits. Selected chunks receive request-local tokens such as `[SRC-001]`; the exact text,
metadata, and retrieval diagnostics supplied to generation are retained in the result. Text is
never silently shortened inside a chunk.

Generation returns structured claims before rendering. Every claim must cite at least one token,
and verification resolves each token against the exact context supplied to the model. Invalid,
invented, missing, or unsupplied tokens cause an `insufficient_evidence` result. Rendering uses only
verified claim text and application-resolved source metadata; model-generated source metadata and
free-form draft sections are ignored. Answer confidence is explicitly `not_estimated` and is never
derived from retrieval rank or score.

Retrieved passages remain untrusted data in the existing prompt envelope and cannot alter system
rules, routing, tool permissions, or submission boundaries. Conflicting versions of the same
official source are detected using source identity and effective-date metadata; the service
abstains instead of asking an LLM to resolve the conflict. There is no LangGraph, LCEL, prebuilt RAG
chain, or LLM judge in this stage.

## Bounded corrective LangGraph workflow

Step 8 evolves the low-level LangGraph `StateGraph` into explicit bounded paths:

```text
complete evidence -> retrieval -> (one rewrite if weak) -> drafting
-> (one regeneration if citations fail) -> USER_APPROVAL_REQUIRED
```

Graph construction is isolated in `workflow/graph.py`; each node has its own responsibility under
`workflow/nodes/`. Provider and retrieval dependencies are bound when the graph is built and never
stored in state or imported as global clients. Nodes adapt primitive state to existing application
records/services and return focused partial updates. Prompts remain inside the LLM adapter.

`DisputeWorkflowState` is a versioned `TypedDict` restricted to JSON primitives, lists, and maps.
Pydantic `TypeAdapter` helpers validate construction and JSON round trips. It may contain exact
synthetic workflow evidence, retrieved chunks, generated draft data, identifiers, outcomes, and
content-free events; it cannot contain clients, connections, exceptions, Pydantic objects, file
handles, or SDK responses. Event logging records only node name and status.

Extracted facts remain proposed data; drafting uses separately supplied user-confirmed facts and
does not promote model extraction into confirmed evidence. Evidence gaps stop at `NEEDS_EVIDENCE`.
Weak retrieval gets one rewrite and at most two total attempts before
`HUMAN_RESEARCH_REQUIRED`. Invalid citations get one regeneration before
`HUMAN_REVIEW_REQUIRED`; verified output stops at `USER_APPROVAL_REQUIRED`. Every attempted query
and retrieval result remains in primitive JSON state. There is no submission capability. The
[checked durable workflow diagram](docs/STEP9_WORKFLOW.md) is compared against Mermaid generated
from the compiled graph in the unit suite.

Durable runs compile with the official SQLite checkpointer at
`ADUANMY_CHECKPOINT_DB_PATH`. The LangGraph `thread_id` is a persistence cursor supplied in graph
configuration; it is separate from the domain `case_id` stored in workflow state. Missing evidence
and final approval pause with dynamic interrupts and resume with validated `Command(resume=...)`
payloads. Approval creates one deterministic manual-use-only package, rejection ends safely, and
neither path submits a complaint.

Inspect content-free checkpoint metadata for a thread with:

```text
uv run aduanmy inspect-checkpoints --thread-id THREAD_ID
```

## Ingesting reviewed source snapshots

The repository includes a version-controlled JSON manifest and two small synthetic source fixtures
under `data/source_manifest/`. Run the maintainer-operated ingestion command with:

```text
uv run aduanmy-ingest --manifest data/source_manifest/sources.json --output var/chunks.jsonl
```

Optional `--max-words` and `--overlap-words` arguments control deterministic heading-aware
chunking. The command never downloads sources, performs OCR, or sends chunks to a vector database.
It prints an explicit status for every manifest entry and atomically writes ordered JSONL chunks.
`UNSUPPORTED_SCANNED_PDF` means a PDF contained no extractable text and requires an out-of-scope
OCR workflow or a text-based source replacement.

## Local dense retrieval

First regenerate JSONL chunks so they include the current `document_type` metadata:

```text
uv run aduanmy-ingest --manifest data/source_manifest/sources.json --output var/retrieval/chunks.jsonl
```

Build or update the persistent local index:

```text
uv run aduanmy-index --chunks var/retrieval/chunks.jsonl
```

The first index run downloads approximately 220 MB of model files for
`sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`. Model files are cached under
`var/retrieval/models/`, while Qdrant Local Mode persists under `var/retrieval/qdrant/`; both are
covered by the existing `var/` gitignore rule. Use `--local-files-only` after provisioning to
prevent downloads.

Query in English or Bahasa Melayu:

```text
uv run aduanmy-query --query "proof that an order was not delivered" --top-k 3 --jurisdiction Malaysia
uv run aduanmy-query --query "bukti barang pesanan tidak sampai" --top-k 3 --jurisdiction Malaysia
```

Optional query filters are `--document-type`, `--effective-date-from`, and
`--effective-date-to`. Every output JSON line contains the text, similarity score, and complete
citation metadata plus dense rank, lexical rank, individual RRF contributions, and final rank.
Use `--mode dense`, `--mode lexical`, or the default `--mode hybrid`. Candidate pools are explicit
through `--dense-candidates` and `--lexical-candidates`. Retrieval is candidate selection for
educational guidance; similarity is
not proof of authority, legal applicability, or a predicted outcome.

## Reproducible retrieval evaluation

The version-controlled evaluation set contains 24 synthetic questions split evenly across English,
Bahasa Melayu, and mixed BM-English. It covers direct, paraphrased, merchant-vocabulary, and
unanswerable questions. Relevance is judged by fixed document or chunk IDs; no LLM judges answers.

After ingestion, indexing, and the first model download, compute all metrics and overwrite both
reports with:

```text
uv run aduanmy evaluate-retrieval --local-files-only
```

The command compares dense-only, lexical-only, and hybrid retrieval; reports Recall@1, Recall@3,
Recall@5, MRR, and zero-result rate overall and per language; then writes
`reports/retrieval_evaluation.json` and `reports/retrieval_evaluation.md`. It exits with status 1
when the version-controlled hybrid thresholds fail. The fixed defaults are 20 candidates per
retriever, final top-k 5, and RRF `k=60`; changing these on the command line is an explicit
experiment and must not silently replace the checked-in baseline.

The real-model integration test is opt-in because its first run may download model weights:

```text
uv run pytest -m integration tests/integration/test_local_retrieval.py
```

Ordinary `uv run pytest` explicitly excludes integration tests and remains offline.

## Data and safety

Use synthetic data only. Do not upload or commit real names, addresses, phone numbers, order identifiers, payment details, receipts, or private conversations. Generated guidance must cite retrieved official sources or abstain. AduanMY does not determine legal rights, predict outcomes, or replace professional advice.
