# AduanMY LangGraph walkthrough

LangGraph is used here as an explicit execution graph, not as an autonomous agent. Business rules,
retrieval sufficiency, citation resolution, and evidence-graph construction remain in application
services. Nodes adapt primitive state to one service call; pure route functions choose the next node.

The compiled Mermaid topology is checked in at [`STEP9_WORKFLOW.md`](STEP9_WORKFLOW.md) and is
compared with `draw_mermaid()` by a unit test. The current edge report is
[`reports/graph_path_coverage.md`](../reports/graph_path_coverage.md).

## State entering the graph

`initial_workflow_state()` creates a schema-versioned `TypedDict` containing only JSON-compatible
values: strings, numbers, booleans, lists, mappings, and nulls. It contains synthetic evidence text,
confirmed facts, retrieval history, attempt counters, citation status, approval status, and
content-free workflow events. It does not contain a client, callable, exception, Pydantic model,
NetworkX object, or vendor response.

The LangGraph `thread_id` is supplied in invocation configuration and is not the domain `case_id`.
The SQLite checkpointer stores execution history; it is not a domain repository.

## Main path

```text
START
  -> validate_case
  -> extract_facts
  -> retrieve_guidance
  -> draft_complaint
  -> validate_citations
  -> USER_APPROVAL_REQUIRED
  -> await_user_approval [interrupt]
  -> prepare_complaint_package
  -> END
```

`validate_case` first enforces the closed dispute taxonomy, supplied evidence references, required
facts, and deterministic evidence-graph contradictions. A complete contradiction goes directly to
`HUMAN_REVIEW_REQUIRED`; an unsupported type goes to `UNSUPPORTED_DISPUTE`. The extraction model
never decides whether a dispute type is supported.

`retrieve_guidance` calls the application-owned retrieval port once, records the complete primitive
diagnostic snapshot, and combines source availability, fused-score threshold, context validity,
query coverage, source conflicts, and the configured effective-date cutoff. A weak result can take
one `rewrite_query` correction. The second insufficient result ends at
`HUMAN_RESEARCH_REQUIRED`.

`draft_complaint` receives only confirmed facts and exact context chunks. The model returns an
explicit Pydantic schema. `validate_citations` resolves request-local tokens such as `[SRC-001]`
against the exact context. Unknown tokens, missing citations, unsafe labels, and malformed output
cannot render as a grounded answer. One regeneration is allowed; the next failure ends at
`HUMAN_REVIEW_REQUIRED`.

## Interrupt and resume behavior

Missing evidence and final approval are real dynamic interrupts. The interrupt payload tells the UI
what kind of structured input is expected, but it never authorizes submission. Resume payloads are
validated at the workflow boundary and merged without overwriting an existing evidence ID.

Each JSON resume payload receives a SHA-256 fingerprint. If the same command is replayed against the
same waiting thread, `resume_workflow()` returns the current snapshot without invoking the graph.
This covers a repeated button click or a stale client retry. A completed thread is also a safe no-op
for a later resume command. Different invalid evidence or approval payloads are accepted for at most
two attempts; after that the route is `HUMAN_REVIEW_REQUIRED` instead of an unbounded interrupt loop.

Approval has two outcomes:

- `approve` creates one deterministic manual-use package with `submission_status: not_submitted`.
- `reject` ends at `USER_REJECTED` without packaging.

There is no `submit_complaint` node, no external recipient, and no hidden post-approval action.

## Route coverage

The report currently covers all 28 compiled edges using named witnesses for successful approval,
missing-evidence resume, contradiction, unsupported input, weak retrieval, retrieval exhaustion,
citation regeneration, citation exhaustion, invalid resume exhaustion, and rejection. Route tests
also exercise the pure truth tables independently. This is graph-path coverage, not proof that every
future input or model behavior is safe.
