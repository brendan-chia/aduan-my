# Step 7 Linear LangGraph Workflow

This diagram is generated from the compiled graph returned by `build_dispute_workflow`. A unit test
compares this checked-in Mermaid block with `graph.get_graph().draw_mermaid()` so topology changes
cannot silently leave the documentation stale.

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
	draft_complaint(draft_complaint)
	validate_citations(validate_citations)
	__end__([<p>__end__</p>]):::last
	__start__ --> validate_case;
	draft_complaint --> validate_citations;
	extract_facts --> retrieve_guidance;
	retrieve_guidance --> draft_complaint;
	validate_case --> extract_facts;
	validate_citations --> __end__;
	classDef default fill:#f2f0ff,line-height:1.2
	classDef first fill-opacity:0
	classDef last fill:#bfb6fc
```

There are deliberately no branches, retries, checkpointers, interrupts, tools, or submission nodes
in this graph. Controlled retrieval or generation abstention is recorded in state; later nodes run
as explicit no-op/skipped stages so the linear mechanics remain visible.
