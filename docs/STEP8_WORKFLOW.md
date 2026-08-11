# Step 8 Bounded Corrective RAG Workflow

This diagram is generated from the compiled graph returned by `build_dispute_workflow`. A unit test
compares this checked-in Mermaid block with `graph.get_graph().draw_mermaid()` so route changes
cannot silently leave the architecture documentation stale.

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
	HUMAN_RESEARCH_REQUIRED(HUMAN_RESEARCH_REQUIRED)
	HUMAN_REVIEW_REQUIRED(HUMAN_REVIEW_REQUIRED)
	USER_APPROVAL_REQUIRED(USER_APPROVAL_REQUIRED)
	__end__([<p>__end__</p>]):::last
	__start__ --> validate_case;
	draft_complaint --> validate_citations;
	extract_facts --> retrieve_guidance;
	retrieve_guidance -.-> HUMAN_RESEARCH_REQUIRED;
	retrieve_guidance -. &nbsp;RETRIEVAL_SUFFICIENT&nbsp; .-> draft_complaint;
	retrieve_guidance -. &nbsp;REWRITE_QUERY&nbsp; .-> rewrite_query;
	rewrite_query --> retrieve_guidance;
	validate_case -.-> NEEDS_EVIDENCE;
	validate_case -. &nbsp;EVIDENCE_SUFFICIENT&nbsp; .-> extract_facts;
	validate_citations -.-> HUMAN_REVIEW_REQUIRED;
	validate_citations -.-> USER_APPROVAL_REQUIRED;
	validate_citations -. &nbsp;REGENERATE_DRAFT&nbsp; .-> draft_complaint;
	HUMAN_RESEARCH_REQUIRED --> __end__;
	HUMAN_REVIEW_REQUIRED --> __end__;
	NEEDS_EVIDENCE --> __end__;
	USER_APPROVAL_REQUIRED --> __end__;
	classDef default fill:#f2f0ff,line-height:1.2
	classDef first fill-opacity:0
	classDef last fill:#bfb6fc
```

The retrieval cycle permits two retrieval attempts total. Weak first retrieval invokes one
structured query rewrite; weak second retrieval ends at `HUMAN_RESEARCH_REQUIRED`. Citation
validation permits two validations total, so one invalid result can regenerate once and a second
failure ends at `HUMAN_REVIEW_REQUIRED`. Valid output ends at `USER_APPROVAL_REQUIRED`, which is a
manual review boundary—not submission authorization. No submission node or external communication
edge exists.

## Deterministic sufficiency signals

Retrieval is sufficient only when all of these independently inspectable signals pass:

- at least one official-source result is available;
- at least one fused score meets the configured threshold;
- context construction reports no metadata/conflict/context abstention; and
- retrieved context covers the configured fraction of normalized query terms.

The language model may rewrite a query or generate a draft, but it never selects a route.

## Example state-transition traces

Successful path:

```text
validate_case -> extract_facts -> retrieve_guidance -> draft_complaint
-> validate_citations -> USER_APPROVAL_REQUIRED
```

Exhausted-retrieval path:

```text
validate_case -> extract_facts -> retrieve_guidance -> rewrite_query
-> retrieve_guidance -> HUMAN_RESEARCH_REQUIRED
```
