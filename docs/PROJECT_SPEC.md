# AduanMY Project Specification

## 1. Product intent

AduanMY is a local, learning-focused application for studying RAG fundamentals and explicit LangGraph state-machine design in a bounded Malaysian consumer context. It helps a learner see how unstructured evidence, authoritative retrieval, deterministic workflow routing, human review, and cited generation fit together.

It is not a legal service, complaint-filing agent, eligibility engine, or production case-management system.

## 2. MVP boundary

### Supported disputes

The MVP supports exactly two e-commerce dispute categories:

1. **Non-delivery:** an ordered item was not delivered by the represented or agreed date.
2. **Refused refund:** a merchant refused or failed to provide a requested refund after the user sought one.

Cases outside those categories must be rejected as unsupported or handled with a neutral message explaining the limitation. The system must not stretch a case into a supported category.

### Accepted synthetic inputs

- Receipt or order-document PDFs containing synthetic information.
- Structured order details entered by the user.
- Synthetic merchant conversation text.
- User corrections to extracted facts and explicit draft approval or rejection.

PDF handling in the MVP is text extraction with `pypdf`; OCR and image-only document interpretation are out of scope. The interface must warn when a PDF has no usable text rather than pretending it was read.

### Produced outputs

- A reviewable evidence summary that distinguishes supplied, extracted, missing, malformed, and contradictory facts.
- Retrieved official-guidance passages with complete source metadata.
- A checklist of evidence missing for the selected dispute type.
- An educational explanation limited to retrieved, cited official guidance.
- A structured complaint draft with citations and explicit placeholders for missing facts.
- A paused review state where the user may approve, reject, or request changes to the draft.

Approval only records the user's review decision. The product has no submission action or external recipient integration.

## 3. Primary user journey

1. The user sees a synthetic-data-only notice and a statement that the tool does not provide legal advice.
2. The user selects non-delivery or refused refund and provides synthetic documents/details.
3. The system validates file/type limits and extracts proposed evidence into a structured schema.
4. The user can see extraction problems; malformed or contradictory values remain visible and are never silently corrected.
5. The system retrieves versioned chunks from an offline index of allowlisted official Malaysian guidance.
6. The system relates evidence items (for example, order, promised delivery date, delivery status, refund request, and merchant response) using a NetworkX evidence graph.
7. Deterministic rules identify missing evidence and decide whether drafting can proceed, must request clarification, or must abstain.
8. The language model produces a validated structured draft based only on confirmed evidence and retrieved guidance.
9. A citation-validation step verifies that procedural or legal claims resolve to retrieved chunks. Unsupported claims are removed or cause abstention; they are never presented uncited.
10. LangGraph checkpoints the workflow and pauses for user review.
11. The user approves, rejects, or requests a bounded revision. The session ends with a draft for manual use; nothing is submitted.

## 4. Functional requirements

### FR-1 — Intake and classification

- Require an explicit supported dispute type; do not ask a language model to expand the supported taxonomy.
- Accept only documented input types and configurable bounded sizes.
- Associate each uploaded or entered item with an evidence ID and provenance.
- Reject real-data use in the interface through clear instruction; the MVP does not claim automated personal-data detection.

### FR-2 — Evidence extraction and confirmation

- Extract facts through a validated Pydantic schema behind the application-owned text-generation interface.
- Preserve source evidence and offsets/page references where feasible.
- Assign a confidence/status for user review without treating confidence as truth.
- Represent missing, malformed, ambiguous, and contradictory values explicitly.
- Never infer a missing date, amount, merchant statement, delivery status, or refund decision.

### FR-3 — Official-source ingestion

- Ingest only an explicit allowlist of official Malaysian sources selected and reviewed by a maintainer.
- Store the fetched snapshot or extracted text used to build an index, subject to source terms and repository policy.
- Chunk deterministically and retain source URL, document title, page, effective date, and stable chunk ID on every chunk.
- Use explicit null/unknown metadata for genuinely unavailable page or effective date values; do not fabricate them.
- Record when a source was acquired and distinguish acquisition date from effective date.

### FR-4 — Retrieval

- Embed official chunks with `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` through FastEmbed.
- Store and query embeddings in Qdrant Local Mode.
- Return bounded top-k results with scores and full chunk metadata.
- Treat retrieval as candidate selection, not a determination that text is authoritative or applicable.
- Support abstention when retrieval is empty, below a defined relevance threshold, incomplete, contradictory, or missing required metadata.
- When a configured freshness cutoff is present, exclude source chunks with an older, unknown, or
  temporally impossible effective date; abstain if no usable alternative remains.

### FR-5 — Evidence relationship analysis

- Use NetworkX to model evidence entities and typed relationships for explainable completeness checks.
- Support `Claim`, `EvidenceItem`, `TimelineEvent`, `MerchantStatement`, and `SourceRule` nodes.
- Support `SUPPORTS`, `CONTRADICTS`, `PRECEDES`, `REQUIRES`, and `DERIVED_FROM` edges.
- Require stable node/edge IDs and provenance on every edge; validate any LLM-proposed relationship before acceptance.
- Export a deterministic JSON representation and summarize unsupported claims, conflicts, timeline events, and missing rule requirements.
- Serialize only a primitive node/edge representation into workflow state; reconstruct the NetworkX object within the responsible service.
- Use deterministic domain rules, not graph centrality or an LLM, to decide required evidence for each supported dispute.

### FR-6 — Drafting and citations

- Generate a structured draft with sections for parties/placeholders, chronology, issue, requested resolution, evidence list, and supporting guidance.
- Use only user-confirmed synthetic facts or clearly labeled placeholders.
- Require each legal or procedural claim to cite one or more retrieved stable chunk IDs.
- Resolve citations to their URL, document title, page, and effective date for display.
- Abstain when a material claim cannot be supported. A fluent uncited answer is a failure.
- Label all output as educational information and a user-editable draft, not legal advice.

### FR-7 — Workflow and approval

- Implement the user journey as an explicit LangGraph graph with typed, JSON-serializable state.
- Persist local checkpoints with the SQLite LangGraph checkpointer.
- Make routing deterministic and separately testable.
- Bound extraction/draft correction attempts. Exhaustion must lead to an error or abstention state.
- Pause before approval using the supported LangGraph interrupt/resume mechanism.
- Provide no submission node, HTTP integration, email action, browser automation, or hidden side effect.

### FR-8 — Session and UI

- Use Streamlit as a thin UI over workflow/application interfaces.
- Show current phase, evidence provenance/status, retrieved sources, missing evidence, citations, and approval state.
- Make limitations and synthetic-data restriction visible before upload.
- Allow the user to correct or reject extracted facts and reject or request bounded changes to a draft.

## 5. Quality and safety requirements

- **Traceability:** a displayed source citation must resolve to the exact indexed chunk and source metadata used in the run.
- **Reproducibility:** unchanged source material and chunking configuration produce the same stable chunk IDs.
- **Validation:** all model responses are accepted only after Pydantic validation.
- **Offline default tests:** pytest must not call Ollama, access the network, or download models except in opt-in `integration` tests.
- **Typing and style:** production code is typed and must pass mypy and Ruff.
- **Privacy posture:** use synthetic data only. The MVP is not designed or represented as safe storage for real personal or financial data.
- **Failure clarity:** errors, low retrieval confidence, stale/unknown dates, contradictions, and missing information are visible to the user.
- **Bounded execution:** no unbounded retries, recursive agent loops, or autonomous multi-agent behavior.
- **Local-first infrastructure:** local index and checkpoint storage; no hosted LangGraph or paid vector database.

## 6. Non-goals

The MVP will not provide:

- legal advice, legal conclusions, outcome predictions, limitation-period calculations, or professional representation;
- automatic complaint, tribunal, government, merchant, email, or form submission;
- support beyond the two named dispute types;
- real personal, payment, banking, identity, or confidential case data;
- OCR, handwriting recognition, audio transcription, email/chat account ingestion, or merchant-platform integrations;
- general web search at answer time or ingestion from unreviewed sources;
- autonomous multi-agent planning or tool use;
- LangSmith, LangGraph hosted services, paid vector databases, OpenAI API, Docker, microservices, or production cloud deployment;
- multilingual quality guarantees, even though the selected embedding model is multilingual;
- comprehensive coverage of Malaysian consumer law or an assurance that guidance is current.

## 7. Proposed workflow states

The names are provisional but their responsibilities are deliberate:

```text
START
  -> validate_intake
  -> extract_evidence
  -> assess_completeness
       -> UNSUPPORTED_DISPUTE -> END
       -> contradictory complete evidence -> HUMAN_REVIEW_REQUIRED -> END
       -> NEEDS_EVIDENCE -> await_missing_evidence (interrupt)
            -> Command(resume=validated_evidence) -> assess_completeness
  -> retrieve_guidance
  -> build_evidence_relationships
       -> insufficient retrieval / bounded query rewrite / human research
       -> draft_complaint
  -> validate_draft_schema
  -> validate_citations
       -> bounded_revision / abstain
       -> USER_APPROVAL_REQUIRED -> await_user_approval (interrupt)
            -> Command(resume=approve) -> prepare_manual_package
            -> Command(resume=reject) -> USER_REJECTED
  -> END
```

SQLite checkpoints retain each thread across process restarts. The LangGraph `thread_id` is the
persistence cursor and is separate from the domain `case_id` stored in state. There is intentionally
no `submit_complaint` state. A revision route must have a small configured attempt limit and must
terminate safely.

The implementation bounds retrieval to two attempts, citation correction to one regeneration, and
invalid evidence/approval resumes to two distinct attempts. An exact duplicate resume payload is a
no-op identified by a content-free fingerprint. Unsupported dispute values stop at
`UNSUPPORTED_DISPUTE`; contradictory confirmed facts stop at `HUMAN_REVIEW_REQUIRED` before model
generation.

## 8. Acceptance criteria for the eventual MVP

- Both supported scenarios can traverse the graph using synthetic fixtures.
- Unsupported disputes stop with a clear boundary message.
- At least one missing-evidence and one contradictory-evidence fixture demonstrate explicit handling.
- Retrieved results expose all required metadata and stable IDs.
- A procedural/legal sentence without a resolvable citation is blocked or replaced by abstention.
- The workflow resumes from a local SQLite checkpoint at the human-review boundary.
- The successful refused-refund, incomplete non-delivery, contradictory, and unsupported-boundary
  synthetic scenarios have fake-only end-to-end coverage.
- Every declared compiled-graph edge has a named route witness in
  `reports/graph_path_coverage.md`.
- Default tests run offline; integration tests are explicitly marked.
- The UI has no submission control and no adapter capable of submission exists.
- pytest, Ruff, Ruff format check, and mypy pass.

## 9. Architecture-phase definition of done

This initial phase is complete when the seven requested governance/documentation files exist, agree on the MVP and dependencies, provide an explicit proposed directory tree, and contain no runtime application code. Package configuration and dependency locking belong to the first implementation phase, after review of these documents.
