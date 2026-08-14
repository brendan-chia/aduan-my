"""Explicit retrieval, context, generation, verification, and rendering pipeline."""

from __future__ import annotations

import re
from collections.abc import Iterable

from aduan_my.application.grounded_rag_models import (
    AbstentionReason,
    ContextChunk,
    DraftValidationResult,
    GroundedAnswer,
    GroundedClaim,
    GroundedRagConfig,
    GroundedRagRequest,
    GroundedRagResult,
    GroundingContextResult,
    RagOutcome,
)
from aduan_my.application.language_model_schemas import (
    DraftCitedComplaintRequest,
    DraftCitedComplaintResponse,
    RetrievedContent,
)
from aduan_my.application.ports.language_model import LanguageModelPort
from aduan_my.application.ports.retrieval import HybridRetrievalPort
from aduan_my.domain.retrieval import HybridRetrievalResult, RetrievalMode
from aduan_my.exceptions import (
    InvalidCitationTokenError,
    LanguageModelError,
    MissingClaimCitationError,
    UnsafeGeneratedLabelError,
    UnsuppliedCitationError,
)

_CITATION_TOKEN = re.compile(r"^\[SRC-[0-9]{3}\]$")


def construct_context(
    retrieved: tuple[HybridRetrievalResult, ...],
    config: GroundedRagConfig,
) -> tuple[tuple[ContextChunk, ...], bool]:
    """Select a ranked whole-chunk prefix under deterministic count and character budgets."""

    selected: list[ContextChunk] = []
    used_chars = 0
    for candidate in retrieved:
        if len(selected) >= config.max_context_chunks:
            break
        if used_chars + len(candidate.text) > config.max_context_chars:
            break
        token = f"[SRC-{len(selected) + 1:03d}]"
        selected.append(
            ContextChunk(
                citation_token=token,
                text=candidate.text,
                citation=candidate.citation,
                retrieval=candidate.debug,
            )
        )
        used_chars += len(candidate.text)
    context = tuple(selected)
    return context, len(context) < len(retrieved)


def sources_conflict(retrieved: Iterable[HybridRetrievalResult]) -> bool:
    """Detect incompatible versions or metadata for one source without judging prose."""

    hash_by_chunk_id: dict[str, str] = {}
    dates_by_source: dict[tuple[str, str], set[object]] = {}
    for candidate in retrieved:
        citation = candidate.citation
        known_hash = hash_by_chunk_id.setdefault(citation.chunk_id, citation.content_sha256)
        if known_hash != citation.content_sha256:
            return True
        source_identity = (str(citation.official_url), citation.source_title)
        effective_dates = dates_by_source.setdefault(source_identity, set())
        effective_dates.add(citation.effective_date)
        if len(effective_dates) > 1:
            return True
    return False


def _has_stale_source_metadata(
    candidate: HybridRetrievalResult,
    config: GroundedRagConfig,
) -> bool:
    """Reject impossible or below-cutoff source dates before generation."""

    citation = candidate.citation
    if citation.effective_date is not None and citation.effective_date > citation.retrieval_date:
        return True
    if config.minimum_effective_date is None:
        return False
    return (
        citation.effective_date is None or citation.effective_date < config.minimum_effective_date
    )


def verify_generated_claims(
    generated: DraftCitedComplaintResponse,
    context: tuple[ContextChunk, ...],
) -> GroundedAnswer:
    """Resolve every generated claim token against the exact supplied context."""

    if not generated.cited_claims:
        raise MissingClaimCitationError("generation returned no cited claims")
    supplied_tokens = {chunk.citation_token for chunk in context}
    verified: list[GroundedClaim] = []
    for claim in generated.cited_claims:
        if "legal advice" in claim.text.casefold():
            raise UnsafeGeneratedLabelError("generated claim used a prohibited label")
        if not claim.supporting_chunk_ids:
            raise MissingClaimCitationError("generated claim has no citation token")
        for token in claim.supporting_chunk_ids:
            if _CITATION_TOKEN.fullmatch(token) is None:
                raise InvalidCitationTokenError(
                    "generated claim contains an invalid citation token"
                )
            if token not in supplied_tokens:
                raise UnsuppliedCitationError(
                    "generated claim cites context not supplied to the model"
                )
        verified.append(GroundedClaim(text=claim.text, citation_tokens=claim.supporting_chunk_ids))
    return GroundedAnswer(claims=tuple(verified))


def render_grounded_answer(
    answer: GroundedAnswer,
    context: tuple[ContextChunk, ...],
) -> str:
    """Render only verified claims and application-resolved source metadata."""

    lines = ["Educational information grounded in supplied official-source excerpts:", ""]
    for claim in answer.claims:
        lines.append(f"- {claim.text} {' '.join(claim.citation_tokens)}")
    used_tokens = {token for claim in answer.claims for token in claim.citation_tokens}
    lines.extend(("", "Sources:"))
    for chunk in context:
        if chunk.citation_token not in used_tokens:
            continue
        location = (
            f"page {chunk.citation.page_number}"
            if chunk.citation.page_number is not None
            else chunk.citation.section_heading or "location unknown"
        )
        lines.append(
            f"- {chunk.citation_token} {chunk.citation.source_title} — "
            f"{chunk.citation.official_url} ({location})"
        )
    lines.extend(("", "Review the cited source excerpts before relying on this information."))
    return "\n".join(lines)


def _render_abstention(reason: AbstentionReason) -> str:
    return f"Insufficient evidence to produce a grounded answer ({reason.value})."


def retrieve_grounding_context(
    question: str,
    *,
    retriever: HybridRetrievalPort,
    config: GroundedRagConfig,
) -> GroundingContextResult:
    """Retrieve, filter, conflict-check, and bound exact context before generation."""

    retrieved = retriever.retrieve(question, RetrievalMode.HYBRID)
    if not retrieved:
        return GroundingContextResult(
            retrieved_chunks=(),
            context_chunks=(),
            context_truncated=False,
            abstention_reason=AbstentionReason.NO_RESULTS,
        )
    relevant = tuple(
        candidate
        for candidate in retrieved
        if candidate.debug.fused_score >= config.minimum_fused_score
    )
    if not relevant:
        return GroundingContextResult(
            retrieved_chunks=retrieved,
            context_chunks=(),
            context_truncated=False,
            abstention_reason=AbstentionReason.IRRELEVANT_RETRIEVAL,
        )
    current = tuple(
        candidate for candidate in relevant if not _has_stale_source_metadata(candidate, config)
    )
    if not current:
        return GroundingContextResult(
            retrieved_chunks=retrieved,
            context_chunks=(),
            context_truncated=False,
            abstention_reason=AbstentionReason.STALE_SOURCE_METADATA,
        )
    if sources_conflict(current):
        return GroundingContextResult(
            retrieved_chunks=retrieved,
            context_chunks=(),
            context_truncated=False,
            abstention_reason=AbstentionReason.CONFLICTING_SOURCES,
        )
    context, context_truncated = construct_context(current, config)
    return GroundingContextResult(
        retrieved_chunks=retrieved,
        context_chunks=context,
        context_truncated=context_truncated,
        abstention_reason=None if context else AbstentionReason.CONTEXT_LIMIT,
    )


def build_grounded_draft_request(
    request: GroundedRagRequest,
    context: tuple[ContextChunk, ...],
) -> DraftCitedComplaintRequest:
    """Adapt validated workflow data and exact context to the structured LLM task."""

    return DraftCitedComplaintRequest(
        dispute_type=request.dispute_type,
        guidance_question=request.question,
        confirmed_facts=request.confirmed_facts,
        retrieved_content=tuple(
            RetrievedContent(chunk_id=chunk.citation_token, text=chunk.text) for chunk in context
        ),
        requested_resolution=request.requested_resolution,
    )


def validate_and_render_grounded_draft(
    generated: DraftCitedComplaintResponse,
    context: tuple[ContextChunk, ...],
) -> DraftValidationResult:
    """Validate citations and render only verified claims, or return a typed abstention."""

    try:
        answer = verify_generated_claims(generated, context)
    except MissingClaimCitationError:
        reason = AbstentionReason.MISSING_CITATION
    except InvalidCitationTokenError:
        reason = AbstentionReason.INVENTED_CITATION
    except UnsuppliedCitationError:
        reason = AbstentionReason.UNSUPPLIED_CITATION
    except UnsafeGeneratedLabelError:
        reason = AbstentionReason.UNSAFE_GENERATED_LABEL
    else:
        return DraftValidationResult(
            answer=answer,
            rendered_text=render_grounded_answer(answer, context),
            abstention_reason=None,
        )
    return DraftValidationResult(
        answer=None,
        rendered_text=None,
        abstention_reason=reason,
    )


class GroundedRagService:
    """Coordinate explicit RAG stages without workflow or chain frameworks."""

    def __init__(
        self,
        *,
        retriever: HybridRetrievalPort,
        language_model: LanguageModelPort,
        config: GroundedRagConfig | None = None,
    ) -> None:
        self._retriever = retriever
        self._language_model = language_model
        self._config = config or GroundedRagConfig()

    def answer(self, request: GroundedRagRequest) -> GroundedRagResult:
        """Run retrieval through rendering, abstaining whenever grounding cannot be proven."""

        grounding = retrieve_grounding_context(
            request.question,
            retriever=self._retriever,
            config=self._config,
        )
        if grounding.abstention_reason is not None:
            return self._abstain(
                request,
                grounding.retrieved_chunks,
                grounding.context_chunks,
                grounding.context_truncated,
                grounding.abstention_reason,
            )
        generation_request = build_grounded_draft_request(request, grounding.context_chunks)
        try:
            generated = self._language_model.draft_cited_complaint(generation_request)
        except LanguageModelError:
            return self._abstain(
                request,
                grounding.retrieved_chunks,
                grounding.context_chunks,
                grounding.context_truncated,
                AbstentionReason.GENERATION_FAILURE,
            )

        validation = validate_and_render_grounded_draft(generated, grounding.context_chunks)
        if validation.abstention_reason is None:
            if validation.answer is None or validation.rendered_text is None:
                raise RuntimeError("validated draft result is internally inconsistent")
            return GroundedRagResult(
                outcome=RagOutcome.GROUNDED_ANSWER,
                question=request.question,
                retrieved_chunks=grounding.retrieved_chunks,
                context_chunks=grounding.context_chunks,
                context_truncated=grounding.context_truncated,
                answer=validation.answer,
                abstention_reason=None,
                rendered_text=validation.rendered_text,
            )
        return self._abstain(
            request,
            grounding.retrieved_chunks,
            grounding.context_chunks,
            grounding.context_truncated,
            validation.abstention_reason,
        )

    @staticmethod
    def _abstain(
        request: GroundedRagRequest,
        retrieved: tuple[HybridRetrievalResult, ...],
        context: tuple[ContextChunk, ...],
        context_truncated: bool,
        reason: AbstentionReason,
    ) -> GroundedRagResult:
        return GroundedRagResult(
            outcome=RagOutcome.INSUFFICIENT_EVIDENCE,
            question=request.question,
            retrieved_chunks=retrieved,
            context_chunks=context,
            context_truncated=context_truncated,
            answer=None,
            abstention_reason=reason,
            rendered_text=_render_abstention(reason),
        )
