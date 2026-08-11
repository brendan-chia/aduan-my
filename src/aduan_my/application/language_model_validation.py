"""Deterministic reference checks for structured language-model responses."""

from aduan_my.application.language_model_schemas import (
    DraftCitedComplaintRequest,
    DraftCitedComplaintResponse,
    ExtractDisputeFactsRequest,
    ExtractDisputeFactsResponse,
    GradeEvidenceSupportRequest,
    GradeEvidenceSupportResponse,
)


def validate_extracted_fact_references(
    request: ExtractDisputeFactsRequest,
    response: ExtractDisputeFactsResponse,
) -> None:
    """Reject evidence IDs that were not supplied to extraction."""

    supplied_ids = {item.evidence_id for item in request.evidence}
    returned_ids = {identifier for fact in response.facts for identifier in fact.evidence_ids}
    if not returned_ids <= supplied_ids:
        raise ValueError("extracted facts contain unknown evidence IDs")


def validate_draft_references(
    request: DraftCitedComplaintRequest,
    response: DraftCitedComplaintResponse,
) -> None:
    """Reject invented evidence or chunk identifiers before a draft can leave the port."""

    evidence_ids = {
        identifier for fact in request.confirmed_facts for identifier in fact.evidence_ids
    }
    chunk_ids = {content.chunk_id for content in request.retrieved_content}
    returned_chunk_ids = {
        identifier for claim in response.cited_claims for identifier in claim.supporting_chunk_ids
    }
    if not set(response.evidence_ids) <= evidence_ids:
        raise ValueError("draft contains unknown evidence IDs")
    if not returned_chunk_ids <= chunk_ids:
        raise ValueError("draft contains unknown chunk IDs")


def validate_grade_references(
    request: GradeEvidenceSupportRequest,
    response: GradeEvidenceSupportResponse,
) -> None:
    """Reject support grades that cite evidence outside the supplied set."""

    supplied_ids = {item.evidence_id for item in request.supplied_evidence}
    if not set(response.supporting_evidence_ids) <= supplied_ids:
        raise ValueError("support grade contains unknown evidence IDs")
