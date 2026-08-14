"""Explainable NetworkX relationships for validated dispute evidence.

This module deliberately owns the NetworkX object at the application-service
boundary.  Workflow state receives only :class:`EvidenceGraphSummary`, and
the execution graph never depends on NetworkX for routing.
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from datetime import UTC, date, datetime, time
from enum import StrEnum
from itertools import combinations, pairwise
from typing import Literal

import networkx as nx
from pydantic import Field, model_validator

from aduan_my.application.language_model_schemas import (
    ConfirmedFact,
    EvidenceText,
    LanguageModelSchema,
)
from aduan_my.domain.enums import ClaimType, EvidenceKind, EvidenceStatus
from aduan_my.domain.evidence import (
    EvidenceItem,
    ExtractedClaim,
    MerchantStatement,
    SourceRule,
    TimelineEvent,
)
from aduan_my.domain.identifiers import normalize_content, stable_id

type GraphAttributeValue = str | int | float | bool | tuple[str, ...] | None
type RelationshipInput = EvidenceGraphRelationshipProposal | Mapping[str, object]
type TypedEvidenceGraph = nx.MultiDiGraph[str, dict[str, object], dict[str, object]]


class EvidenceGraphNodeType(StrEnum):
    """Closed node vocabulary for the evidence relationship graph."""

    CLAIM = "Claim"
    EVIDENCE_ITEM = "EvidenceItem"
    TIMELINE_EVENT = "TimelineEvent"
    MERCHANT_STATEMENT = "MerchantStatement"
    SOURCE_RULE = "SourceRule"


class EvidenceGraphEdgeType(StrEnum):
    """Closed relationship vocabulary for the evidence relationship graph."""

    SUPPORTS = "SUPPORTS"
    CONTRADICTS = "CONTRADICTS"
    PRECEDES = "PRECEDES"
    REQUIRES = "REQUIRES"
    DERIVED_FROM = "DERIVED_FROM"


class EvidenceGraphProvenance(LanguageModelSchema):
    """Auditable origin information required on every graph edge."""

    origin: Literal["deterministic", "llm"]
    rationale: str = Field(min_length=1, max_length=1_000)
    rule_id: str | None = None
    source_rule_id: str | None = None
    evidence_ids: tuple[str, ...] = Field(default=(), max_length=50)
    model_name: str | None = None

    @model_validator(mode="after")
    def validate_origin_fields(self) -> EvidenceGraphProvenance:
        if len(self.evidence_ids) != len(set(self.evidence_ids)):
            raise ValueError("edge provenance evidence_ids must be unique")
        if self.origin == "deterministic" and not (self.rule_id or self.source_rule_id):
            raise ValueError("deterministic edge provenance requires a rule_id")
        if self.origin == "llm" and not self.model_name:
            raise ValueError("llm edge provenance requires a model_name")
        return self


class EvidenceGraphRelationshipProposal(LanguageModelSchema):
    """Schema-validated relationship proposed by an LLM."""

    source_node_id: str = Field(min_length=1, max_length=200)
    target_node_id: str = Field(min_length=1, max_length=200)
    edge_type: EvidenceGraphEdgeType
    provenance: EvidenceGraphProvenance

    @model_validator(mode="after")
    def require_llm_provenance(self) -> EvidenceGraphRelationshipProposal:
        if self.provenance.origin != "llm":
            raise ValueError("relationship proposals must have llm provenance")
        if self.source_node_id == self.target_node_id:
            raise ValueError("relationship proposals cannot connect a node to itself")
        return self


class EvidenceGraphNode(LanguageModelSchema):
    """JSON-safe view of one NetworkX node."""

    node_id: str = Field(min_length=1, max_length=200)
    node_type: EvidenceGraphNodeType
    attributes: dict[str, GraphAttributeValue]


class EvidenceGraphEdge(LanguageModelSchema):
    """JSON-safe view of one NetworkX edge."""

    edge_id: str = Field(min_length=1, max_length=200)
    source_node_id: str = Field(min_length=1, max_length=200)
    target_node_id: str = Field(min_length=1, max_length=200)
    edge_type: EvidenceGraphEdgeType
    provenance: EvidenceGraphProvenance


class EvidenceGraphSummary(LanguageModelSchema):
    """Small primitive summary safe to place in LangGraph state."""

    schema_version: int = 1
    node_count: int = Field(ge=0)
    edge_count: int = Field(ge=0)
    node_counts: dict[str, int]
    edge_counts: dict[str, int]
    timeline_event_ids: tuple[str, ...] = ()
    unsupported_claim_ids: tuple[str, ...] = ()
    conflicting_claim_ids: tuple[str, ...] = ()
    conflicting_merchant_statement_ids: tuple[str, ...] = ()
    missing_rule_requirements: tuple[str, ...] = ()

    @classmethod
    def empty(cls) -> EvidenceGraphSummary:
        """Return the deterministic empty summary used by initial state."""

        return cls(
            node_count=0,
            edge_count=0,
            node_counts={},
            edge_counts={},
        )


class EvidenceGraphExport(LanguageModelSchema):
    """Deterministic, complete primitive export of the relationship graph."""

    schema_version: int = 1
    nodes: tuple[EvidenceGraphNode, ...]
    edges: tuple[EvidenceGraphEdge, ...]
    timeline_events: tuple[TimelineEvent, ...]
    summary: EvidenceGraphSummary


_DATE_CLAIM_TYPES = frozenset(
    {
        ClaimType.ORDER_DATE,
        ClaimType.PROMISED_DELIVERY_DATE,
        ClaimType.REFUND_REQUEST_DATE,
    }
)
_DATE_DESCRIPTIONS = {
    ClaimType.ORDER_DATE: "Order date",
    ClaimType.PROMISED_DELIVERY_DATE: "Promised delivery date",
    ClaimType.REFUND_REQUEST_DATE: "Refund request date",
}
_MERCHANT_EVIDENCE_KINDS = frozenset(
    {EvidenceKind.MERCHANT_CONVERSATION, EvidenceKind.MERCHANT_RESPONSE}
)


def extract_timeline_events(
    claims: Sequence[ExtractedClaim],
    existing_events: Sequence[TimelineEvent] = (),
) -> tuple[TimelineEvent, ...]:
    """Combine validated events with strictly parseable date claims.

    Only ISO dates and timezone-aware ISO timestamps are converted.  Other
    wording remains a claim and is not silently interpreted as a date.
    """

    events_by_id: dict[str, TimelineEvent] = {}
    for event in existing_events:
        _deduplicate_by_id(events_by_id, event.event_id, event)

    for claim in claims:
        if claim.claim_type not in _DATE_CLAIM_TYPES:
            continue
        occurred_at = _parse_claim_datetime(claim.original_value)
        if occurred_at is None:
            continue
        description = f"{_DATE_DESCRIPTIONS[claim.claim_type]}: {claim.original_value}"
        event = TimelineEvent(
            occurred_at=occurred_at,
            description=description,
            evidence_ids=(claim.evidence_id,),
        )
        _deduplicate_by_id(events_by_id, event.event_id, event)

    return tuple(sorted(events_by_id.values(), key=lambda item: (item.occurred_at, item.event_id)))


def build_evidence_relationship_graph(
    *,
    evidence: Sequence[EvidenceItem],
    claims: Sequence[ExtractedClaim] = (),
    timeline_events: Sequence[TimelineEvent] = (),
    merchant_statements: Sequence[MerchantStatement] = (),
    source_rules: Sequence[SourceRule] = (),
    proposed_relationships: Sequence[RelationshipInput] = (),
) -> EvidenceRelationshipGraph:
    """Build an explainable graph from validated structured records."""

    return EvidenceRelationshipGraph.from_structured_evidence(
        evidence=evidence,
        claims=claims,
        timeline_events=timeline_events,
        merchant_statements=merchant_statements,
        source_rules=source_rules,
        proposed_relationships=proposed_relationships,
    )


build_evidence_graph = build_evidence_relationship_graph


class EvidenceRelationshipGraph:
    """Application-owned wrapper around a transient NetworkX multigraph."""

    def __init__(self) -> None:
        self._graph: TypedEvidenceGraph = nx.MultiDiGraph()
        self._nodes: dict[str, EvidenceGraphNode] = {}
        self._edges: dict[str, EvidenceGraphEdge] = {}
        self._timeline_events: tuple[TimelineEvent, ...] = ()
        self._missing_rule_requirements: set[str] = set()

    @classmethod
    def from_structured_evidence(
        cls,
        *,
        evidence: Sequence[EvidenceItem],
        claims: Sequence[ExtractedClaim] = (),
        timeline_events: Sequence[TimelineEvent] = (),
        merchant_statements: Sequence[MerchantStatement] = (),
        source_rules: Sequence[SourceRule] = (),
        proposed_relationships: Sequence[RelationshipInput] = (),
    ) -> EvidenceRelationshipGraph:
        """Construct nodes and deterministic relationships before LLM proposals."""

        result = cls()
        evidence_by_id = _deduplicate_records(evidence, lambda item: item.evidence_id)
        claims_by_id = _deduplicate_records(claims, lambda item: item.claim_id)
        rules_by_id = _deduplicate_records(source_rules, lambda item: item.rule_id)
        statements_by_id = _deduplicate_records(merchant_statements, lambda item: item.statement_id)
        for item in evidence_by_id.values():
            result._add_node(
                EvidenceGraphNode(
                    node_id=item.evidence_id,
                    node_type=EvidenceGraphNodeType.EVIDENCE_ITEM,
                    attributes=_evidence_attributes(item),
                )
            )

        for claim in claims_by_id.values():
            result._require_evidence_reference(claim.evidence_id, claim.claim_id)
            result._add_node(
                EvidenceGraphNode(
                    node_id=claim.claim_id,
                    node_type=EvidenceGraphNodeType.CLAIM,
                    attributes=_claim_attributes(claim),
                )
            )

        extracted_events = extract_timeline_events(tuple(claims_by_id.values()), timeline_events)
        result._timeline_events = extracted_events
        for event in extracted_events:
            result._require_evidence_references(event.evidence_ids, event.event_id)
            result._add_node(
                EvidenceGraphNode(
                    node_id=event.event_id,
                    node_type=EvidenceGraphNodeType.TIMELINE_EVENT,
                    attributes=_timeline_attributes(event),
                )
            )

        for evidence_item in evidence_by_id.values():
            if evidence_item.kind not in _MERCHANT_EVIDENCE_KINDS:
                continue
            statement = MerchantStatement(
                evidence_id=evidence_item.evidence_id,
                status=evidence_item.status,
                statement=evidence_item.original_text,
                normalized_statement=evidence_item.normalized_text,
                observed_at=evidence_item.observed_at,
            )
            statements_by_id.setdefault(statement.statement_id, statement)
        for statement in statements_by_id.values():
            result._require_evidence_reference(statement.evidence_id, statement.statement_id)
            result._add_node(
                EvidenceGraphNode(
                    node_id=statement.statement_id,
                    node_type=EvidenceGraphNodeType.MERCHANT_STATEMENT,
                    attributes=_merchant_statement_attributes(statement),
                )
            )

        for rule in rules_by_id.values():
            result._add_node(
                EvidenceGraphNode(
                    node_id=rule.rule_id,
                    node_type=EvidenceGraphNodeType.SOURCE_RULE,
                    attributes=_source_rule_attributes(rule),
                )
            )

        result._add_deterministic_relationships(
            evidence=tuple(evidence_by_id.values()),
            claims=tuple(claims_by_id.values()),
            timeline_events=extracted_events,
            merchant_statements=tuple(statements_by_id.values()),
            source_rules=tuple(rules_by_id.values()),
        )
        result.add_proposed_relationships(proposed_relationships)
        return result

    @property
    def graph(self) -> TypedEvidenceGraph:
        """Expose the transient NetworkX graph to application services/tests."""

        return self._graph

    @property
    def networkx_graph(self) -> TypedEvidenceGraph:
        """Explicitly named alias that documents the graph implementation."""

        return self._graph

    @property
    def nodes(self) -> tuple[EvidenceGraphNode, ...]:
        """Return stable node views in export order."""

        return tuple(self._nodes[node_id] for node_id in sorted(self._nodes))

    @property
    def edges(self) -> tuple[EvidenceGraphEdge, ...]:
        """Return stable edge views in export order."""

        return tuple(self._edges[edge_id] for edge_id in sorted(self._edges))

    @property
    def timeline_events(self) -> tuple[TimelineEvent, ...]:
        """Return extracted events in chronological order."""

        return self._timeline_events

    def timeline(self) -> tuple[TimelineEvent, ...]:
        """Return the graph's chronological event projection."""

        return self._timeline_events

    def add_proposed_relationships(self, proposals: Iterable[RelationshipInput]) -> None:
        """Validate and accept LLM relationship proposals with known endpoints."""

        for proposal_input in proposals:
            proposal = EvidenceGraphRelationshipProposal.model_validate(proposal_input)
            self._require_node_reference(proposal.source_node_id)
            self._require_node_reference(proposal.target_node_id)
            self._validate_edge_shape(
                proposal.source_node_id,
                proposal.target_node_id,
                proposal.edge_type,
            )
            self._validate_provenance_evidence(proposal.provenance)
            self._add_edge(
                source_node_id=proposal.source_node_id,
                target_node_id=proposal.target_node_id,
                edge_type=proposal.edge_type,
                provenance=proposal.provenance,
            )

    def summary(self) -> EvidenceGraphSummary:
        """Summarize relationships without returning the live graph object."""

        supported_claims = {
            edge.target_node_id
            for edge in self._edges.values()
            if edge.edge_type is EvidenceGraphEdgeType.SUPPORTS
            and self._nodes[edge.target_node_id].node_type is EvidenceGraphNodeType.CLAIM
        }
        claim_ids = {
            node.node_id
            for node in self._nodes.values()
            if node.node_type is EvidenceGraphNodeType.CLAIM
        }
        conflicting_claim_ids: set[str] = set()
        conflicting_statement_ids: set[str] = set()
        for edge in self._edges.values():
            if edge.edge_type is not EvidenceGraphEdgeType.CONTRADICTS:
                continue
            source_type = self._nodes[edge.source_node_id].node_type
            target_type = self._nodes[edge.target_node_id].node_type
            if (
                source_type is EvidenceGraphNodeType.CLAIM
                and target_type is EvidenceGraphNodeType.CLAIM
            ):
                conflicting_claim_ids.update((edge.source_node_id, edge.target_node_id))
            if (
                source_type is EvidenceGraphNodeType.MERCHANT_STATEMENT
                and target_type is EvidenceGraphNodeType.MERCHANT_STATEMENT
            ):
                conflicting_statement_ids.update((edge.source_node_id, edge.target_node_id))

        node_counts = Counter(node.node_type.value for node in self._nodes.values())
        edge_counts = Counter(edge.edge_type.value for edge in self._edges.values())
        return EvidenceGraphSummary(
            node_count=len(self._nodes),
            edge_count=len(self._edges),
            node_counts=dict(sorted(node_counts.items())),
            edge_counts=dict(sorted(edge_counts.items())),
            timeline_event_ids=tuple(event.event_id for event in self._timeline_events),
            unsupported_claim_ids=tuple(sorted(claim_ids - supported_claims)),
            conflicting_claim_ids=tuple(sorted(conflicting_claim_ids)),
            conflicting_merchant_statement_ids=tuple(sorted(conflicting_statement_ids)),
            missing_rule_requirements=tuple(sorted(self._missing_rule_requirements)),
        )

    def summarize(self) -> EvidenceGraphSummary:
        """Alias for callers that prefer a verb-named summary method."""

        return self.summary()

    def export(self) -> EvidenceGraphExport:
        """Return a complete deterministic structured export."""

        return EvidenceGraphExport(
            nodes=self.nodes,
            edges=self.edges,
            timeline_events=self._timeline_events,
            summary=self.summary(),
        )

    def export_dict(self) -> dict[str, object]:
        """Return the export as JSON-compatible primitive values."""

        return self.export().model_dump(mode="json")

    def export_json(self) -> str:
        """Serialize the graph with stable key and node/edge ordering."""

        return json.dumps(
            self.export_dict(),
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )

    def _add_deterministic_relationships(
        self,
        *,
        evidence: Sequence[EvidenceItem],
        claims: Sequence[ExtractedClaim],
        timeline_events: Sequence[TimelineEvent],
        merchant_statements: Sequence[MerchantStatement],
        source_rules: Sequence[SourceRule],
    ) -> None:
        statement_by_evidence = {item.evidence_id: item for item in merchant_statements}
        claim_by_type: dict[ClaimType, list[ExtractedClaim]] = defaultdict(list)
        for claim in claims:
            claim_by_type[claim.claim_type].append(claim)
            self._add_edge(
                source_node_id=claim.claim_id,
                target_node_id=claim.evidence_id,
                edge_type=EvidenceGraphEdgeType.DERIVED_FROM,
                provenance=_deterministic_provenance(
                    rule_id="claim_derived_from_evidence",
                    rationale="The claim explicitly cites this evidence item.",
                    evidence_ids=(claim.evidence_id,),
                ),
            )
            if claim.status is EvidenceStatus.CONFIRMED:
                self._add_edge(
                    source_node_id=claim.evidence_id,
                    target_node_id=claim.claim_id,
                    edge_type=EvidenceGraphEdgeType.SUPPORTS,
                    provenance=_deterministic_provenance(
                        rule_id="confirmed_evidence_supports_claim",
                        rationale="A confirmed claim is supported by its cited evidence.",
                        evidence_ids=(claim.evidence_id,),
                    ),
                )
                statement = statement_by_evidence.get(claim.evidence_id)
                if claim.claim_type is ClaimType.MERCHANT_RESPONSE and statement is not None:
                    self._add_edge(
                        source_node_id=statement.statement_id,
                        target_node_id=claim.claim_id,
                        edge_type=EvidenceGraphEdgeType.SUPPORTS,
                        provenance=_deterministic_provenance(
                            rule_id="merchant_statement_supports_claim",
                            rationale=(
                                "The confirmed merchant-response claim is linked to the merchant "
                                "statement."
                            ),
                            evidence_ids=(claim.evidence_id,),
                        ),
                    )

        for event in timeline_events:
            for evidence_id in event.evidence_ids:
                self._add_edge(
                    source_node_id=event.event_id,
                    target_node_id=evidence_id,
                    edge_type=EvidenceGraphEdgeType.DERIVED_FROM,
                    provenance=_deterministic_provenance(
                        rule_id="timeline_event_derived_from_evidence",
                        rationale="The timeline event cites the evidence that established it.",
                        evidence_ids=(evidence_id,),
                    ),
                )

        for statement in merchant_statements:
            self._add_edge(
                source_node_id=statement.statement_id,
                target_node_id=statement.evidence_id,
                edge_type=EvidenceGraphEdgeType.DERIVED_FROM,
                provenance=_deterministic_provenance(
                    rule_id="merchant_statement_derived_from_evidence",
                    rationale="The merchant statement preserves the wording of its evidence item.",
                    evidence_ids=(statement.evidence_id,),
                ),
            )

        ordered_events = sorted(timeline_events, key=lambda item: (item.occurred_at, item.event_id))
        for earlier, later in pairwise(ordered_events):
            if earlier.occurred_at >= later.occurred_at:
                continue
            self._add_edge(
                source_node_id=earlier.event_id,
                target_node_id=later.event_id,
                edge_type=EvidenceGraphEdgeType.PRECEDES,
                provenance=_deterministic_provenance(
                    rule_id="timeline_chronological_order",
                    rationale="The earlier dated event precedes the later dated event.",
                    evidence_ids=tuple(sorted(set(earlier.evidence_ids + later.evidence_ids))),
                ),
            )

        for claim_group in claim_by_type.values():
            for left, right in combinations(sorted(claim_group, key=lambda item: item.claim_id), 2):
                if left.normalized_value == right.normalized_value:
                    continue
                self._add_symmetric_edge(
                    left.claim_id,
                    right.claim_id,
                    EvidenceGraphEdgeType.CONTRADICTS,
                    _deterministic_provenance(
                        rule_id="same_claim_type_different_value",
                        rationale="Claims of the same type contain different normalized values.",
                        evidence_ids=tuple(sorted({left.evidence_id, right.evidence_id})),
                    ),
                )
                if left.claim_type is ClaimType.MERCHANT_RESPONSE:
                    left_statement = statement_by_evidence.get(left.evidence_id)
                    right_statement = statement_by_evidence.get(right.evidence_id)
                    if left_statement is not None and right_statement is not None:
                        self._add_symmetric_edge(
                            left_statement.statement_id,
                            right_statement.statement_id,
                            EvidenceGraphEdgeType.CONTRADICTS,
                            _deterministic_provenance(
                                rule_id="merchant_response_values_conflict",
                                rationale="Merchant-response claims disagree after normalization.",
                                evidence_ids=tuple(sorted({left.evidence_id, right.evidence_id})),
                            ),
                        )

        evidence_by_kind = defaultdict(list)
        for item in evidence:
            evidence_by_kind[item.kind].append(item)
        for rule in source_rules:
            for claim_type in rule.required_claim_types:
                claim_matches = claim_by_type.get(claim_type, [])
                if not claim_matches:
                    self._missing_rule_requirements.add(
                        f"{rule.rule_id}:claim_type:{claim_type.value}"
                    )
                for claim in claim_matches:
                    self._add_edge(
                        source_node_id=rule.rule_id,
                        target_node_id=claim.claim_id,
                        edge_type=EvidenceGraphEdgeType.REQUIRES,
                        provenance=_deterministic_provenance(
                            rule_id="source_rule_requires_claim",
                            source_rule_id=rule.rule_id,
                            rationale="The source rule declares this claim type as required.",
                        ),
                    )
            for evidence_kind in rule.required_evidence_kinds:
                evidence_matches = evidence_by_kind.get(evidence_kind, [])
                if not evidence_matches:
                    self._missing_rule_requirements.add(
                        f"{rule.rule_id}:evidence_kind:{evidence_kind.value}"
                    )
                for evidence_item in evidence_matches:
                    self._add_edge(
                        source_node_id=rule.rule_id,
                        target_node_id=evidence_item.evidence_id,
                        edge_type=EvidenceGraphEdgeType.REQUIRES,
                        provenance=_deterministic_provenance(
                            rule_id="source_rule_requires_evidence",
                            source_rule_id=rule.rule_id,
                            rationale="The source rule declares this evidence kind as required.",
                        ),
                    )

    def _add_symmetric_edge(
        self,
        left_node_id: str,
        right_node_id: str,
        edge_type: EvidenceGraphEdgeType,
        provenance: EvidenceGraphProvenance,
    ) -> None:
        self._add_edge(
            source_node_id=left_node_id,
            target_node_id=right_node_id,
            edge_type=edge_type,
            provenance=provenance,
        )
        self._add_edge(
            source_node_id=right_node_id,
            target_node_id=left_node_id,
            edge_type=edge_type,
            provenance=provenance,
        )

    def _add_node(self, node: EvidenceGraphNode) -> None:
        existing = self._nodes.get(node.node_id)
        if existing is not None:
            if existing != node:
                raise ValueError(f"conflicting graph node ID: {node.node_id}")
            return
        self._nodes[node.node_id] = node
        self._graph.add_node(
            node.node_id,
            node_type=node.node_type.value,
            attributes=node.attributes,
        )

    def _add_edge(
        self,
        *,
        source_node_id: str,
        target_node_id: str,
        edge_type: EvidenceGraphEdgeType,
        provenance: EvidenceGraphProvenance,
    ) -> None:
        self._require_node_reference(source_node_id)
        self._require_node_reference(target_node_id)
        self._validate_edge_shape(source_node_id, target_node_id, edge_type)
        self._validate_provenance_evidence(provenance)
        edge_id = stable_id("edge", edge_type, source_node_id, target_node_id)
        edge = EvidenceGraphEdge(
            edge_id=edge_id,
            source_node_id=source_node_id,
            target_node_id=target_node_id,
            edge_type=edge_type,
            provenance=provenance,
        )
        existing = self._edges.get(edge_id)
        if existing is not None:
            if existing.provenance.origin == "deterministic" or existing == edge:
                return
            self._graph.remove_edge(source_node_id, target_node_id, key=edge_id)
        self._edges[edge_id] = edge
        self._graph.add_edge(
            source_node_id,
            target_node_id,
            key=edge_id,
            edge_id=edge_id,
            edge_type=edge_type.value,
            provenance=provenance.model_dump(mode="json"),
        )

    def _validate_edge_shape(
        self,
        source_node_id: str,
        target_node_id: str,
        edge_type: EvidenceGraphEdgeType,
    ) -> None:
        source_type = self._nodes[source_node_id].node_type
        target_type = self._nodes[target_node_id].node_type
        allowed = {
            EvidenceGraphEdgeType.SUPPORTS: {
                (EvidenceGraphNodeType.EVIDENCE_ITEM, EvidenceGraphNodeType.CLAIM),
                (EvidenceGraphNodeType.MERCHANT_STATEMENT, EvidenceGraphNodeType.CLAIM),
            },
            EvidenceGraphEdgeType.CONTRADICTS: {
                (EvidenceGraphNodeType.CLAIM, EvidenceGraphNodeType.CLAIM),
                (
                    EvidenceGraphNodeType.MERCHANT_STATEMENT,
                    EvidenceGraphNodeType.MERCHANT_STATEMENT,
                ),
            },
            EvidenceGraphEdgeType.PRECEDES: {
                (EvidenceGraphNodeType.TIMELINE_EVENT, EvidenceGraphNodeType.TIMELINE_EVENT),
            },
            EvidenceGraphEdgeType.REQUIRES: {
                (EvidenceGraphNodeType.SOURCE_RULE, EvidenceGraphNodeType.CLAIM),
                (EvidenceGraphNodeType.SOURCE_RULE, EvidenceGraphNodeType.EVIDENCE_ITEM),
            },
            EvidenceGraphEdgeType.DERIVED_FROM: {
                (EvidenceGraphNodeType.CLAIM, EvidenceGraphNodeType.EVIDENCE_ITEM),
                (EvidenceGraphNodeType.TIMELINE_EVENT, EvidenceGraphNodeType.EVIDENCE_ITEM),
                (
                    EvidenceGraphNodeType.MERCHANT_STATEMENT,
                    EvidenceGraphNodeType.EVIDENCE_ITEM,
                ),
            },
        }
        if (source_type, target_type) not in allowed[edge_type]:
            raise ValueError(
                f"invalid {edge_type.value} endpoints: {source_type.value} -> {target_type.value}"
            )

    def _validate_provenance_evidence(self, provenance: EvidenceGraphProvenance) -> None:
        for evidence_id in provenance.evidence_ids:
            if evidence_id not in self._nodes:
                raise ValueError(f"edge provenance references unknown node: {evidence_id}")
            if self._nodes[evidence_id].node_type is not EvidenceGraphNodeType.EVIDENCE_ITEM:
                raise ValueError(f"edge provenance ID is not an evidence node: {evidence_id}")
        if provenance.source_rule_id is not None:
            self._require_node_reference(provenance.source_rule_id)
            if (
                self._nodes[provenance.source_rule_id].node_type
                is not EvidenceGraphNodeType.SOURCE_RULE
            ):
                raise ValueError("edge provenance source_rule_id is not a source-rule node")

    def _require_node_reference(self, node_id: str) -> None:
        if node_id not in self._nodes:
            raise ValueError(f"relationship references unknown graph node: {node_id}")

    def _require_evidence_reference(self, evidence_id: str, record_id: str) -> None:
        if evidence_id not in self._nodes:
            raise ValueError(f"{record_id} references unknown evidence ID: {evidence_id}")
        if self._nodes[evidence_id].node_type is not EvidenceGraphNodeType.EVIDENCE_ITEM:
            raise ValueError(f"{record_id} references a non-evidence node: {evidence_id}")

    def _require_evidence_references(self, evidence_ids: Sequence[str], record_id: str) -> None:
        for evidence_id in evidence_ids:
            self._require_evidence_reference(evidence_id, record_id)


def summarize_workflow_evidence(
    *,
    evidence: Sequence[EvidenceText],
    confirmed_facts: Sequence[ConfirmedFact],
) -> EvidenceGraphSummary:
    """Adapt current primitive workflow inputs to a graph summary only.

    The workflow's intake IDs are external case references rather than domain
    ``EvidenceItem`` IDs.  This adapter creates validated transient domain
    records, builds the graph, and returns only its summary to the workflow.
    """

    return export_workflow_evidence(
        evidence=evidence,
        confirmed_facts=confirmed_facts,
    ).summary


def export_workflow_evidence(
    *,
    evidence: Sequence[EvidenceText],
    confirmed_facts: Sequence[ConfirmedFact],
) -> EvidenceGraphExport:
    """Return a complete JSON-safe graph projection for a workflow snapshot.

    The live NetworkX object remains inside this application service. The
    returned export is made only of validated primitive/Pydantic records and
    is suitable for a read-only demonstration view.
    """

    evidence_items: list[EvidenceItem] = []
    evidence_id_map: dict[str, str] = {}
    for item in evidence:
        if item.evidence_id in evidence_id_map:
            raise ValueError(f"duplicate workflow evidence ID: {item.evidence_id}")
        domain_item = EvidenceItem(
            kind=EvidenceKind.OTHER,
            status=EvidenceStatus.SUPPLIED,
            provenance=f"workflow-state:{item.evidence_id}",
            original_text=item.text,
            normalized_text=normalize_content(item.text),
        )
        evidence_items.append(domain_item)
        evidence_id_map[item.evidence_id] = domain_item.evidence_id

    claims: list[ExtractedClaim] = []
    merchant_statements: list[MerchantStatement] = []
    for fact in confirmed_facts:
        claim_type = ClaimType(fact.name.value)
        for external_evidence_id in fact.evidence_ids:
            domain_evidence_id = evidence_id_map.get(external_evidence_id)
            if domain_evidence_id is None:
                raise ValueError(
                    f"confirmed fact references unknown workflow evidence: {external_evidence_id}"
                )
            claim = ExtractedClaim(
                evidence_id=domain_evidence_id,
                claim_type=claim_type,
                status=EvidenceStatus.CONFIRMED,
                original_value=fact.value,
                normalized_value=normalize_content(fact.value),
                confidence=1,
            )
            claims.append(claim)
            if claim_type is ClaimType.MERCHANT_RESPONSE:
                merchant_statements.append(
                    MerchantStatement(
                        evidence_id=domain_evidence_id,
                        status=EvidenceStatus.CONFIRMED,
                        statement=fact.value,
                        normalized_statement=normalize_content(fact.value),
                    )
                )

    graph = build_evidence_relationship_graph(
        evidence=evidence_items,
        claims=claims,
        merchant_statements=merchant_statements,
    )
    return graph.export()


def _parse_claim_datetime(value: str) -> datetime | None:
    text = value.strip()
    try:
        parsed_date = date.fromisoformat(text)
        return datetime.combine(parsed_date, time.min, tzinfo=UTC)
    except ValueError:
        pass
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed


def _deduplicate_by_id[T](records: dict[str, T], record_id: str, record: T) -> None:
    existing = records.get(record_id)
    if existing is not None and existing != record:
        raise ValueError(f"conflicting duplicate record ID: {record_id}")
    records[record_id] = record


def _deduplicate_records[T](records: Sequence[T], key: Callable[[T], str]) -> dict[str, T]:
    result: dict[str, T] = {}
    for record in records:
        record_id = key(record)
        _deduplicate_by_id(result, record_id, record)
    return result


def _deterministic_provenance(
    *,
    rule_id: str,
    rationale: str,
    evidence_ids: tuple[str, ...] = (),
    source_rule_id: str | None = None,
) -> EvidenceGraphProvenance:
    return EvidenceGraphProvenance(
        origin="deterministic",
        rule_id=rule_id,
        source_rule_id=source_rule_id,
        rationale=rationale,
        evidence_ids=evidence_ids,
    )


def _evidence_attributes(item: EvidenceItem) -> dict[str, GraphAttributeValue]:
    return {
        "evidence_id": item.evidence_id,
        "kind": item.kind.value,
        "status": item.status.value,
        "provenance": item.provenance,
        "original_text": item.original_text,
        "normalized_text": item.normalized_text,
        "page": item.page,
        "location": item.location,
        "observed_at": item.observed_at.isoformat() if item.observed_at else None,
    }


def _claim_attributes(item: ExtractedClaim) -> dict[str, GraphAttributeValue]:
    return {
        "claim_id": item.claim_id,
        "claim_type": item.claim_type.value,
        "status": item.status.value,
        "original_value": item.original_value,
        "normalized_value": item.normalized_value,
        "confidence": str(item.confidence),
        "monetary_amount": str(item.monetary_amount) if item.monetary_amount else None,
        "currency": item.currency,
        "evidence_ids": (item.evidence_id,),
    }


def _timeline_attributes(item: TimelineEvent) -> dict[str, GraphAttributeValue]:
    return {
        "event_id": item.event_id,
        "occurred_at": item.occurred_at.isoformat(),
        "description": item.description,
        "evidence_ids": item.evidence_ids,
    }


def _merchant_statement_attributes(item: MerchantStatement) -> dict[str, GraphAttributeValue]:
    return {
        "statement_id": item.statement_id,
        "evidence_id": item.evidence_id,
        "status": item.status.value,
        "statement": item.statement,
        "normalized_statement": item.normalized_statement,
        "observed_at": item.observed_at.isoformat() if item.observed_at else None,
    }


def _source_rule_attributes(item: SourceRule) -> dict[str, GraphAttributeValue]:
    return {
        "rule_id": item.rule_id,
        "title": item.title,
        "description": item.description,
        "required_claim_types": tuple(value.value for value in item.required_claim_types),
        "required_evidence_kinds": tuple(value.value for value in item.required_evidence_kinds),
        "source_chunk_ids": item.source_chunk_ids,
    }
