"""Deterministic graph-edge coverage witnesses for the final hardening report."""

from __future__ import annotations

import json
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path

from aduan_my.workflow.graph import DisputeWorkflowGraph


@dataclass(frozen=True, slots=True)
class GraphPathWitness:
    """One named route witness expressed as compiled-graph node IDs."""

    name: str
    nodes: tuple[str, ...]


GRAPH_PATH_WITNESSES: tuple[GraphPathWitness, ...] = (
    GraphPathWitness(
        "successful_refused_refund",
        (
            "__start__",
            "validate_case",
            "extract_facts",
            "retrieve_guidance",
            "draft_complaint",
            "validate_citations",
            "USER_APPROVAL_REQUIRED",
            "await_user_approval",
            "prepare_complaint_package",
            "__end__",
        ),
    ),
    GraphPathWitness(
        "incomplete_non_delivery_resume",
        (
            "__start__",
            "validate_case",
            "NEEDS_EVIDENCE",
            "await_missing_evidence",
            "validate_case",
            "extract_facts",
            "retrieve_guidance",
            "draft_complaint",
            "validate_citations",
            "USER_APPROVAL_REQUIRED",
            "await_user_approval",
            "prepare_complaint_package",
            "__end__",
        ),
    ),
    GraphPathWitness(
        "contradictory_claim_human_review",
        ("__start__", "validate_case", "HUMAN_REVIEW_REQUIRED", "__end__"),
    ),
    GraphPathWitness(
        "unsupported_dispute_boundary",
        ("__start__", "validate_case", "UNSUPPORTED_DISPUTE", "__end__"),
    ),
    GraphPathWitness(
        "weak_retrieval_then_success_and_rejection",
        (
            "__start__",
            "validate_case",
            "extract_facts",
            "retrieve_guidance",
            "rewrite_query",
            "retrieve_guidance",
            "draft_complaint",
            "validate_citations",
            "USER_APPROVAL_REQUIRED",
            "await_user_approval",
            "USER_REJECTED",
            "__end__",
        ),
    ),
    GraphPathWitness(
        "weak_retrieval_exhaustion",
        (
            "__start__",
            "validate_case",
            "extract_facts",
            "retrieve_guidance",
            "rewrite_query",
            "retrieve_guidance",
            "HUMAN_RESEARCH_REQUIRED",
            "__end__",
        ),
    ),
    GraphPathWitness(
        "citation_regeneration_then_success",
        (
            "__start__",
            "validate_case",
            "extract_facts",
            "retrieve_guidance",
            "draft_complaint",
            "validate_citations",
            "draft_complaint",
            "validate_citations",
            "USER_APPROVAL_REQUIRED",
            "await_user_approval",
            "prepare_complaint_package",
            "__end__",
        ),
    ),
    GraphPathWitness(
        "citation_exhaustion",
        (
            "__start__",
            "validate_case",
            "extract_facts",
            "retrieve_guidance",
            "draft_complaint",
            "validate_citations",
            "draft_complaint",
            "validate_citations",
            "HUMAN_REVIEW_REQUIRED",
            "__end__",
        ),
    ),
    GraphPathWitness(
        "invalid_evidence_resume_exhaustion",
        (
            "__start__",
            "validate_case",
            "NEEDS_EVIDENCE",
            "await_missing_evidence",
            "await_missing_evidence",
            "HUMAN_REVIEW_REQUIRED",
            "__end__",
        ),
    ),
    GraphPathWitness(
        "invalid_approval_resume_exhaustion",
        (
            "__start__",
            "validate_case",
            "extract_facts",
            "retrieve_guidance",
            "draft_complaint",
            "validate_citations",
            "USER_APPROVAL_REQUIRED",
            "await_user_approval",
            "await_user_approval",
            "HUMAN_REVIEW_REQUIRED",
            "__end__",
        ),
    ),
)


def build_graph_path_coverage(
    graph: DisputeWorkflowGraph,
    witnesses: tuple[GraphPathWitness, ...] = GRAPH_PATH_WITNESSES,
) -> dict[str, object]:
    """Compare named route witnesses with every edge in the compiled graph."""

    declared_edges = tuple(
        sorted({(str(edge.source), str(edge.target)) for edge in graph.get_graph().edges})
    )
    declared_edge_set = set(declared_edges)
    witnesses_by_edge: dict[tuple[str, str], set[str]] = {}
    invalid_witness_edges: list[dict[str, str]] = []
    for witness in witnesses:
        for source, target in pairwise(witness.nodes):
            edge = (source, target)
            if edge not in declared_edge_set:
                invalid_witness_edges.append(
                    {"witness": witness.name, "source": source, "target": target}
                )
                continue
            witnesses_by_edge.setdefault(edge, set()).add(witness.name)

    edge_rows = tuple(
        {
            "source": source,
            "target": target,
            "witnesses": sorted(witnesses_by_edge.get((source, target), set())),
        }
        for source, target in declared_edges
    )
    covered_count = sum(bool(row["witnesses"]) for row in edge_rows)
    declared_count = len(declared_edges)
    return {
        "schema_version": 1,
        "declared_edge_count": declared_count,
        "covered_edge_count": covered_count,
        "coverage_ratio": covered_count / declared_count if declared_count else 1.0,
        "all_declared_edges_covered": covered_count == declared_count and not invalid_witness_edges,
        "edges": edge_rows,
        "invalid_witness_edges": invalid_witness_edges,
        "witnesses": [
            {"name": witness.name, "nodes": list(witness.nodes)} for witness in witnesses
        ],
    }


def render_graph_path_coverage(report: dict[str, object]) -> str:
    """Render the machine-readable route coverage report for maintainers."""

    declared = report["declared_edge_count"]
    covered = report["covered_edge_count"]
    ratio_value = report["coverage_ratio"]
    ratio = float(ratio_value) if isinstance(ratio_value, int | float) else 0.0
    lines = [
        "# AduanMY graph path coverage",
        "",
        f"Declared compiled-graph edges: **{declared}**",
        f"Edges covered by named witnesses: **{covered}**",
        f"Coverage: **{ratio:.1%}**",
        "",
        "This is route/edge coverage, not Python statement coverage. Witness paths are exercised "
        "by the offline route and end-to-end tests; no provider or network call is required.",
        "",
        "## Edge witnesses",
        "",
        "| Source | Target | Witnesses |",
        "| --- | --- | --- |",
    ]
    edges = report["edges"]
    if isinstance(edges, list | tuple):
        for edge in edges:
            if not isinstance(edge, dict):
                continue
            witnesses = edge.get("witnesses", [])
            witness_text = ", ".join(str(value) for value in witnesses) if witnesses else "MISSING"
            lines.append(f"| `{edge.get('source')}` | `{edge.get('target')}` | {witness_text} |")
    lines.extend(
        (
            "",
            "A report with less than 100% coverage or any invalid witness edge fails the CLI gate.",
            "",
        )
    )
    return "\n".join(lines)


def write_graph_path_coverage(
    report: dict[str, object], *, json_path: Path, markdown_path: Path
) -> None:
    """Write both graph-coverage artifacts with stable JSON formatting."""

    json_path.parent.mkdir(parents=True, exist_ok=True)
    markdown_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    markdown_path.write_text(render_graph_path_coverage(report), encoding="utf-8")
