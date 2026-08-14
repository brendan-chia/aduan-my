# Step 9 Durable Human-in-the-Loop Workflow

This Mermaid diagram is generated from the compiled graph. A unit test compares this checked-in
block with `graph.get_graph().draw_mermaid()` so persistence and interrupt route changes cannot
silently leave the architecture documentation stale.

```mermaid
---
config:
  flowchart:
    curve: linear
---
graph TD;
	__start__([<p>__start__</p>]):::first
	validate_case(validate_case)
	extract_facts(extract_facts)
	retrieve_guidance(retrieve_guidance)
	rewrite_query(rewrite_query)
	draft_complaint(draft_complaint)
	validate_citations(validate_citations)
	NEEDS_EVIDENCE(NEEDS_EVIDENCE)
	UNSUPPORTED_DISPUTE(UNSUPPORTED_DISPUTE)
	HUMAN_RESEARCH_REQUIRED(HUMAN_RESEARCH_REQUIRED)
	HUMAN_REVIEW_REQUIRED(HUMAN_REVIEW_REQUIRED)
	USER_APPROVAL_REQUIRED(USER_APPROVAL_REQUIRED)
	await_missing_evidence(await_missing_evidence)
	await_user_approval(await_user_approval)
	prepare_complaint_package(prepare_complaint_package)
	USER_REJECTED(USER_REJECTED)
	__end__([<p>__end__</p>]):::last
	NEEDS_EVIDENCE --> await_missing_evidence;
	USER_APPROVAL_REQUIRED --> await_user_approval;
	__start__ --> validate_case;
	await_missing_evidence -.-> HUMAN_REVIEW_REQUIRED;
	await_missing_evidence -. &nbsp;EVIDENCE_RECEIVED&nbsp; .-> validate_case;
	await_user_approval -.-> HUMAN_REVIEW_REQUIRED;
	await_user_approval -.-> USER_REJECTED;
	await_user_approval -. &nbsp;PREPARE_COMPLAINT_PACKAGE&nbsp; .-> prepare_complaint_package;
	draft_complaint --> validate_citations;
	extract_facts --> retrieve_guidance;
	retrieve_guidance -.-> HUMAN_RESEARCH_REQUIRED;
	retrieve_guidance -. &nbsp;RETRIEVAL_SUFFICIENT&nbsp; .-> draft_complaint;
	retrieve_guidance -. &nbsp;REWRITE_QUERY&nbsp; .-> rewrite_query;
	rewrite_query --> retrieve_guidance;
	validate_case -.-> HUMAN_REVIEW_REQUIRED;
	validate_case -.-> NEEDS_EVIDENCE;
	validate_case -.-> UNSUPPORTED_DISPUTE;
	validate_case -. &nbsp;EVIDENCE_SUFFICIENT&nbsp; .-> extract_facts;
	validate_citations -.-> HUMAN_REVIEW_REQUIRED;
	validate_citations -.-> USER_APPROVAL_REQUIRED;
	validate_citations -. &nbsp;REGENERATE_DRAFT&nbsp; .-> draft_complaint;
	HUMAN_RESEARCH_REQUIRED --> __end__;
	HUMAN_REVIEW_REQUIRED --> __end__;
	UNSUPPORTED_DISPUTE --> __end__;
	USER_REJECTED --> __end__;
	prepare_complaint_package --> __end__;
	await_missing_evidence -. &nbsp;INVALID_EVIDENCE_RESUME&nbsp; .-> await_missing_evidence;
	await_user_approval -. &nbsp;INVALID_APPROVAL&nbsp; .-> await_user_approval;
	classDef default fill:#f2f0ff,line-height:1.2
	classDef first fill-opacity:0
	classDef last fill:#bfb6fc
```

## Persistence and identity

The composition root compiles this graph with the official SQLite checkpointer at the path in
`ADUANMY_CHECKPOINT_DB_PATH`. Each invocation also supplies
`{"configurable": {"thread_id": "..."}}`. The `thread_id` is LangGraph's persistence cursor and
is intentionally not the consumer case's `case_id`; the latter remains inside typed workflow state.
One case currently uses one thread, but the identifiers have different responsibilities and are not
derived from each other.

`NEEDS_EVIDENCE` and `USER_APPROVAL_REQUIRED` are persisted statuses followed by nodes that call
`interrupt()` exactly once. A later process uses the same `thread_id` and
`Command(resume=validated_payload)` to continue. Invalid payloads store a content-free error code
and route to a new interrupt, but two distinct invalid evidence or approval attempts terminate at
`HUMAN_REVIEW_REQUIRED`. Every JSON resume payload has a content-free fingerprint, so replaying the
same payload while a thread is waiting is a no-op. Model and retrieval nodes precede the approval
interrupt, so approval resume does not replay them.

Approval creates a deterministic manual-use-only package whose status is always `not_submitted`.
Rejection ends at `USER_REJECTED`. The runtime checks the latest snapshot before resuming; a command
sent after completion is a no-op, so it cannot create a duplicate package.

## Restart integration-test trace

```text
process 1 / thread-restart-001:
validate_case -> NEEDS_EVIDENCE -> interrupt(missing_evidence)

process 2 / same thread_id:
Command(resume=evidence) -> validate_case -> extract_facts -> retrieve_guidance
-> draft_complaint -> validate_citations -> USER_APPROVAL_REQUIRED
-> interrupt(final_user_approval)

process 3 / same thread_id:
Command(resume=approve) -> prepare_complaint_package -> COMPLAINT_PACKAGE_READY

process 4 / same thread_id:
duplicate Command(resume=approve) -> completed snapshot returned unchanged
```
