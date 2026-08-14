"""Offline checks for the generated compiled-graph route report."""

from langgraph.checkpoint.memory import InMemorySaver
from tests.fakes.workflow import StaticHybridRetriever, workflow_retrieval_result

from aduan_my.adapters.llm.fake import DeterministicFakeLanguageModel
from aduan_my.workflow.graph import build_dispute_workflow
from aduan_my.workflow.path_coverage import build_graph_path_coverage


def test_every_compiled_graph_edge_has_a_valid_route_witness() -> None:
    graph = build_dispute_workflow(
        retriever=StaticHybridRetriever((workflow_retrieval_result(),)),
        language_model=DeterministicFakeLanguageModel(),
        checkpointer=InMemorySaver(),
    )

    report = build_graph_path_coverage(graph)

    assert report["all_declared_edges_covered"] is True
    assert report["declared_edge_count"] == report["covered_edge_count"]
    assert report["invalid_witness_edges"] == []
