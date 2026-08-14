"""Deterministic evidence-relationship graph tests."""

import json
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from pydantic import ValidationError

from aduan_my.application.evidence_graph import (
    EvidenceGraphEdgeType,
    EvidenceGraphNodeType,
    build_evidence_relationship_graph,
)
from aduan_my.domain import (
    ClaimType,
    EvidenceItem,
    EvidenceKind,
    EvidenceStatus,
    ExtractedClaim,
    SourceRule,
)
from aduan_my.domain.identifiers import normalize_content

NOW = datetime(2026, 8, 1, 9, 0, tzinfo=UTC)


def evidence(
    text: str,
    *,
    kind: EvidenceKind = EvidenceKind.ORDER_DOCUMENT,
    observed_at: datetime | None = NOW,
) -> EvidenceItem:
    return EvidenceItem(
        kind=kind,
        status=EvidenceStatus.CONFIRMED,
        provenance="synthetic graph fixture",
        original_text=text,
        normalized_text=normalize_content(text),
        observed_at=observed_at,
    )


def claim(item: EvidenceItem, value: str, claim_type: ClaimType) -> ExtractedClaim:
    return ExtractedClaim(
        evidence_id=item.evidence_id,
        claim_type=claim_type,
        status=EvidenceStatus.CONFIRMED,
        original_value=value,
        normalized_value=normalize_content(value),
        confidence=Decimal("0.95"),
    )


def test_confirmed_claim_has_supporting_and_derived_relationships() -> None:
    item = evidence("Synthetic order SYN-001 was not delivered.")
    extracted = claim(item, "not delivered", ClaimType.DELIVERY_STATUS)

    graph = build_evidence_relationship_graph(evidence=(item,), claims=(extracted,))

    assert graph.graph.has_edge(item.evidence_id, extracted.claim_id)
    assert graph.graph.has_edge(extracted.claim_id, item.evidence_id)
    assert {edge.edge_type for edge in graph.edges} == {
        EvidenceGraphEdgeType.SUPPORTS,
        EvidenceGraphEdgeType.DERIVED_FROM,
    }
    assert graph.summary().unsupported_claim_ids == ()
    assert all(edge.provenance.origin == "deterministic" for edge in graph.edges)


def test_different_values_for_same_claim_type_are_direct_contradictions() -> None:
    first_evidence = evidence("The order date was 2026-08-01.")
    second_evidence = evidence("The order date was 2026-08-02.")
    first_claim = claim(first_evidence, "2026-08-01", ClaimType.ORDER_DATE)
    second_claim = claim(second_evidence, "2026-08-02", ClaimType.ORDER_DATE)

    graph = build_evidence_relationship_graph(
        evidence=(first_evidence, second_evidence),
        claims=(first_claim, second_claim),
    )

    contradiction_edges = [
        edge for edge in graph.edges if edge.edge_type is EvidenceGraphEdgeType.CONTRADICTS
    ]
    assert len(contradiction_edges) == 2
    assert set(graph.summary().conflicting_claim_ids) == {
        first_claim.claim_id,
        second_claim.claim_id,
    }


def test_missing_llm_provenance_is_rejected_before_relationship_acceptance() -> None:
    item = evidence("Synthetic order evidence.")
    extracted = claim(item, "order-1", ClaimType.ORDER_REFERENCE).model_copy(
        update={"status": EvidenceStatus.SUPPLIED}
    )
    graph = build_evidence_relationship_graph(evidence=(item,), claims=(extracted,))

    with pytest.raises(ValidationError, match="provenance"):
        graph.add_proposed_relationships(
            (
                {
                    "source_node_id": item.evidence_id,
                    "target_node_id": extracted.claim_id,
                    "edge_type": "SUPPORTS",
                },
            )
        )


def test_llm_relationship_is_accepted_only_as_a_validated_proposal() -> None:
    item = evidence("Synthetic order evidence.")
    extracted = claim(item, "order-1", ClaimType.ORDER_REFERENCE).model_copy(
        update={"status": EvidenceStatus.SUPPLIED}
    )
    graph = build_evidence_relationship_graph(evidence=(item,), claims=(extracted,))

    graph.add_proposed_relationships(
        (
            {
                "source_node_id": item.evidence_id,
                "target_node_id": extracted.claim_id,
                "edge_type": "SUPPORTS",
                "provenance": {
                    "origin": "llm",
                    "model_name": "qwen2.5:1.5b",
                    "rationale": "The evidence states the proposed order reference.",
                },
            },
        )
    )

    assert graph.summary().unsupported_claim_ids == ()
    assert any(edge.provenance.origin == "llm" for edge in graph.edges)


def test_duplicate_evidence_is_idempotently_deduplicated() -> None:
    item = evidence("One synthetic evidence item.")

    graph = build_evidence_relationship_graph(evidence=(item, item))

    assert graph.graph.number_of_nodes() == 1
    assert graph.summary().node_counts == {EvidenceGraphNodeType.EVIDENCE_ITEM.value: 1}


def test_conflicting_dates_create_timeline_and_precedence_relationship() -> None:
    first_evidence = evidence("Order date: 2026-08-01.")
    second_evidence = evidence("Refund request date: 2026-08-03.")
    first_claim = claim(first_evidence, "2026-08-01", ClaimType.ORDER_DATE)
    second_claim = claim(second_evidence, "2026-08-03", ClaimType.REFUND_REQUEST_DATE)

    graph = build_evidence_relationship_graph(
        evidence=(first_evidence, second_evidence),
        claims=(first_claim, second_claim),
    )

    assert len(graph.timeline()) == 2
    assert any(edge.edge_type is EvidenceGraphEdgeType.PRECEDES for edge in graph.edges)
    assert tuple(event.occurred_at for event in graph.timeline()) == tuple(
        sorted(event.occurred_at for event in graph.timeline())
    )


def test_conflicting_merchant_statements_are_summarized() -> None:
    first_evidence = evidence("Merchant says refund approved.", kind=EvidenceKind.MERCHANT_RESPONSE)
    second_evidence = evidence(
        "Merchant says refund rejected.", kind=EvidenceKind.MERCHANT_RESPONSE
    )
    first_claim = claim(first_evidence, "refund approved", ClaimType.MERCHANT_RESPONSE)
    second_claim = claim(second_evidence, "refund rejected", ClaimType.MERCHANT_RESPONSE)

    graph = build_evidence_relationship_graph(
        evidence=(first_evidence, second_evidence),
        claims=(first_claim, second_claim),
    )

    assert len(graph.summary().conflicting_merchant_statement_ids) == 2
    assert graph.summary().node_counts[EvidenceGraphNodeType.MERCHANT_STATEMENT.value] == 2


def test_graph_export_is_deterministic_and_contains_provenance() -> None:
    first_evidence = evidence("Order date: 2026-08-01.")
    second_evidence = evidence("Delivery status: not delivered.")
    first_claim = claim(first_evidence, "2026-08-01", ClaimType.ORDER_DATE)
    second_claim = claim(second_evidence, "not delivered", ClaimType.DELIVERY_STATUS)
    rule = SourceRule(
        title="Non-delivery evidence",
        description="A delivery status is required.",
        required_claim_types=(ClaimType.DELIVERY_STATUS,),
    )

    first = build_evidence_relationship_graph(
        evidence=(first_evidence, second_evidence),
        claims=(first_claim, second_claim),
        source_rules=(rule,),
    ).export_json()
    second = build_evidence_relationship_graph(
        evidence=(second_evidence, first_evidence),
        claims=(second_claim, first_claim),
        source_rules=(rule,),
    ).export_json()

    assert first == second
    exported = json.loads(first)
    assert exported["edges"]
    assert all("provenance" in edge for edge in exported["edges"])
    assert any(
        edge["edge_type"] == EvidenceGraphEdgeType.REQUIRES.value for edge in exported["edges"]
    )
    assert exported["summary"]["missing_rule_requirements"] == []
