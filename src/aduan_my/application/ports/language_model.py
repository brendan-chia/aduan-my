"""Narrow application-owned language-model contract."""

from typing import Protocol

from aduan_my.application.language_model_schemas import (
    DraftCitedComplaintRequest,
    DraftCitedComplaintResponse,
    ExtractDisputeFactsRequest,
    ExtractDisputeFactsResponse,
    GradeEvidenceSupportRequest,
    GradeEvidenceSupportResponse,
    RewriteRetrievalQueryRequest,
    RewriteRetrievalQueryResponse,
)


class LanguageModelPort(Protocol):
    """Only structured language tasks needed by AduanMY's application layer."""

    def extract_dispute_facts(
        self, request: ExtractDisputeFactsRequest
    ) -> ExtractDisputeFactsResponse:
        """Propose facts from untrusted evidence for later user confirmation."""

    def rewrite_retrieval_query(
        self, request: RewriteRetrievalQueryRequest
    ) -> RewriteRetrievalQueryResponse:
        """Rewrite a bounded query without selecting routes or sources."""

    def draft_cited_complaint(
        self, request: DraftCitedComplaintRequest
    ) -> DraftCitedComplaintResponse:
        """Draft from confirmed facts and supplied official-source chunks only."""

    def grade_evidence_support(
        self, request: GradeEvidenceSupportRequest
    ) -> GradeEvidenceSupportResponse:
        """Grade support for one proposed claim using only supplied evidence."""
