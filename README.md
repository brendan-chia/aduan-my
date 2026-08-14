# AduanMY

AduanMY is a learning-focused Malaysian consumer-dispute RAG project. Its first version will help a user organize **synthetic** e-commerce evidence for either non-delivery or a refused refund, retrieve relevant official Malaysian consumer guidance, identify missing evidence, and prepare a cited complaint draft for the user to review.

The project is intentionally an educational assistant, not legal advice. It will never automatically submit a complaint, contact a merchant, or send data to a government body or tribunal. A human approval pause is part of the workflow, but even an approved draft remains for the user to copy or export manually.

## Current status

Steps 1 through final hardening are implemented: the repository has a Python 3.12 `uv` project, an immutable
framework-independent domain model, centralized environment configuration, and a deterministic
official-source ingestion pipeline for UTF-8 text, Markdown, and text-based PDFs. It also has a
completely local hybrid-retrieval baseline using FastEmbed, Qdrant Client Local Mode, BM25, and
reciprocal-rank fusion. Structured Ollama generation sits behind an application-owned port, with
an offline deterministic fake as the default. A bounded corrective LangGraph workflow now
orchestrates the existing services, while the NetworkX evidence graph builds stable, provenance-
carrying relationships and returns only a JSON-safe summary to workflow state. Evidence-graph
exports are local JSON; no graph database is used. A thin Streamlit delivery adapter now exposes
the synthetic workflow, durable pauses, citations, contradiction graph, retrieval diagnostics,
and a manual-use-only download.

The hardening gate now includes three complete synthetic scenarios, fake-only end-to-end tests,
adversarial boundary regressions, bounded/idempotent resume behavior, an opt-in real-provider smoke
test, a retrieval evaluation report, and a 100%-covered compiled-graph route report. This remains
a prototype and is not production-ready.

The governing documents are:

- [Project specification](docs/PROJECT_SPEC.md): MVP behavior, requirements, safety rules, and acceptance criteria.
- [Architecture](docs/ARCHITECTURE.md): dependency boundaries, proposed source tree, workflow, and data design.
- [Decisions](docs/DECISIONS.md): accepted architecture decisions and the approved dependency register.
- [Learning roadmap](docs/LEARNING_ROADMAP.md): staged implementation plan and learning outcomes.
- [Contributor instructions](AGENTS.md): mandatory coding, testing, safety, and dependency rules.
- [Demo script](docs/DEMO_SCRIPT.md): exact clean-start scenario and optional UI commands.
- [Limitations](docs/LIMITATIONS.md): explicit product, model, privacy, and operations limits.
- [Threat model](docs/THREAT_MODEL.md): assets, trust boundaries, mitigations, and residual risk.
- [RAG evaluation](docs/RAG_EVALUATION.md): synthetic dataset, metrics, thresholds, and reproduction.
- [LangGraph walkthrough](docs/LANGGRAPH_WALKTHROUGH.md): state, nodes, interrupts, and routes.
- [Dependency review](docs/DEPENDENCY_REVIEW.md): purpose, licenses, cost status, and necessity.

## MVP at a glance

The offline workflow demonstrates:

1. accept synthetic receipts, order details, and merchant conversations;
2. validate and extract evidence without silently repairing it;
3. retrieve official Malaysian guidance from a local Qdrant index;
4. build an evidence relationship graph with NetworkX;
5. report missing or contradictory evidence;
6. draft only claims that can be supported with citations; and
7. pause for explicit user review and approval, with no submission capability.

Only two dispute types are in scope: e-commerce non-delivery and refused refunds. The MVP is a local Python 3.12 application using LangGraph OSS, SQLite checkpointing, Qdrant Local Mode, FastEmbed, Ollama through its local OpenAI-compatible HTTP endpoint behind an application-owned interface, and Streamlit.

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
uv run mypy src tests
uv run aduanmy graph-coverage
uv run aduanmy demo
```

The stricter repository gate also checks typed test helpers with `uv run mypy src tests`.

Tests use fakes by default. Ollama calls, other network access, and embedding-model downloads
are restricted to explicitly marked integration tests.

The default fake-only clean-start demo is:

```text
uv run aduanmy demo
```

It runs the successful refused-refund case, the incomplete non-delivery resume case, and the
contradictory case that stops for human review using a temporary SQLite file. It does not call a
real model or submit anything. See [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md).

Generate the graph route report with:

```text
uv run aduanmy graph-coverage
```

The command writes `reports/graph_path_coverage.json` and `reports/graph_path_coverage.md` and
fails unless every declared compiled-graph edge has a valid witness.

## Start the local Streamlit demonstration

After `uv sync`, start the interface with:

```text
uv run streamlit run src/aduan_my/ui/streamlit_app.py
```

The default fake language model is offline. To complete the cited guidance path, prepare the
local reviewed corpus and index first:

```text
uv run aduanmy-ingest --manifest data/source_manifest/sources.json --output var/retrieval/chunks.jsonl
uv run aduanmy-index --chunks var/retrieval/chunks.jsonl
```

The interface can still start when the local index is absent and will explain that retrieval is
unavailable. It accepts only text-based PDFs/TXT/MD/Markdown, rejects oversized or malformed
evidence, and explicitly reports that scanned PDFs are outside the MVP. Streamlit reruns retain
only the synthetic case/thread identifiers in session state; the durable workflow state remains
in the configured SQLite checkpoint file. No screen contains a submission control.

Application settings are loaded once with `aduan_my.load_config()` and passed explicitly. Supported
variables are documented in `.env.example`. The application does not load that file itself; export
the values into the process environment or use it with your local environment manager.

## Structured language-model boundary

`LanguageModelPort` exposes only four structured operations: fact extraction, retrieval-query
rewriting, cited complaint drafting, and evidence-support grading. Every operation has an explicit
Pydantic request and response. The default `fake` provider is deterministic and offline. Use local
Ollama by setting `ADUANMY_LANGUAGE_MODEL_PROVIDER=ollama`, with
`ADUANMY_OLLAMA_BASE_URL=http://127.0.0.1:11434/v1`,
`ADUANMY_OLLAMA_MODEL=qwen2.5:1.5b`, and `ADUANMY_OLLAMA_API_KEY=ollama`. The model name,
request timeout, and zero-or-one repair attempts are configured centrally through `.env.example`.
One invalid response may be regenerated once; a second fails closed.

Uploaded evidence and retrieved source passages are untrusted data. The Ollama adapter places them
in a labeled JSON data envelope beneath application-controlled system rules, requests JSON output,
enables no tools, and does not grant routing or submission permissions. Logs contain event
categories, task names, attempt counts, and sanitized provider codes—never evidence text, model
output, or API keys.

### Ollama local-model limitations

Ollama runs as a local service and does not require a remote model API account or hosted API key. The
configured model must already be downloaded into the local Ollama installation, and response speed
and quality depend on the available hardware and model size. The OpenAI-compatible endpoint is a
local transport convenience; AduanMY does not use OpenAI-hosted inference.

Although inference is local, AduanMY still permits synthetic data only. Do not send real receipts,
names, addresses, order IDs, payment details, or conversations. Local execution does not by itself
provide a production privacy, retention, access-control, or security program.

The local smoke test is opt-in and requires Ollama to be running with the configured model:

```text
uv run pytest -m integration tests/integration/test_ollama_smoke.py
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

## After drafting: manual real-world path

The draft is not a complaint submission. After `USER_APPROVAL_REQUIRED`, the user reviews the
facts, corrects any remaining errors, chooses the requested resolution, and receives a manual-use
package. The user—not AduanMY—decides whether and where to send it.

The normal path is:

1. Contact the seller or marketplace customer-support channel in writing and request delivery,
   cancellation, or a refund. Keep the message, ticket number, and response.
2. If the seller does not resolve the matter and the user wants financial redress, consider filing
   a claim with the [Tribunal Tuntutan Pengguna Malaysia (TTPM)](https://ttpm.kpdn.gov.my/).
   The official TTPM jurisdiction page currently states that qualifying personal or household
   consumer claims are limited to RM50,000 and must accrue within three years; the user must verify
   the current requirements before filing. TTPM may make awards such as a refund, replacement,
   repair, or compensation. See [TTPM jurisdiction](https://ttpm.kpdn.gov.my/Bidang_Kuasa_Tribunal.html?lang=bm),
   [filing procedure](https://ttpm.kpdn.gov.my/Prosedur_Pemfailan.html?lang=en), and
   [possible awards](https://ttpm.kpdn.gov.my/Award_Tribunal.html?lang=en).
3. If the user wants to report suspected trader misconduct or a consumer-law issue, they may
   submit a complaint manually through [KPDN e-Aduan](https://eaduan.kpdn.gov.my/). KPDN e-Aduan
   is a regulatory complaint channel; it is not a guaranteed refund or compensation forum.
4. If the facts indicate an online financial scam or an unauthorised/induced transfer of money,
   the user should contact the bank immediately, contact the [National Scam Response Centre
   (NSRC)](https://nfcc.jpm.gov.my/index.php/en/about-nsrc) at 997, and make a police report.
   This branch is for suspected fraud, not an ordinary late-delivery or refused-refund dispute.
5. Claims outside TTPM's scope or amount limit are outside this MVP. AduanMY should explain the
   limitation and suggest that the user obtain independent legal guidance rather than making a
   legal conclusion.

The manual-use package should contain the approved draft, chronology, requested resolution,
order/receipt and payment evidence, listing and delivery evidence, refund requests and responses,
missing-evidence warnings, and the resolved official citations. It must not contain a submit,
send, contact, browser-automation, or government/merchant integration action. The project remains
synthetic-data-only, so this path is demonstrated with synthetic fixtures rather than real cases.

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

## Uncompromising assessment

Genuinely strong:

- The workflow is explicit, bounded, and submission-free. Retrieval, citation resolution, approval,
  and resume are visible state transitions rather than hidden agent behavior.
- Evidence and retrieved documents remain untrusted data; structured schemas, stable chunk metadata,
  deterministic citation checks, contradiction handling, and fake-driven tests are real safeguards.
- The three synthetic scenarios, adversarial tests, 28-edge route report, and reproducible retrieval
  report make the learning behavior inspectable and repeatable.

Still prototype-grade:

- The corpus is tiny and synthetic, the model evaluation is shallow, and retrieval scores do not
  establish legal authority, currentness, applicability, or outcome quality.
- There is no production privacy, authentication, authorization, retention/deletion, encryption,
  abuse monitoring, malware scanning, concurrency, incident response, or independent security/legal
  review program.
- PDF support is text-only, model behavior can still be wrong, multilingual quality is not
  guaranteed, and the freshness cutoff is an explicit policy—not proof that guidance is current.

Before real Malaysian consumers could safely use a successor, it would need a reviewed and legally
maintained official corpus, expert-designed dispute and citation evaluations, independent security
and privacy testing, secure secrets and storage, identity/consent/access controls, robust file and
model supply-chain controls, operational monitoring and incident response, clear human/legal review,
and a separately authorized submission design with new threat modeling. None of those prerequisites
is claimed here.
