"""Framework-independent dense retrieval service."""

from aduan_my.application.ports.retrieval import EmbeddingPort, VectorIndexPort
from aduan_my.domain.retrieval import CitationMetadata, RetrievalFilters, RetrievalResult
from aduan_my.exceptions import EmbeddingError


def retrieve_guidance(
    query: str,
    *,
    top_k: int,
    filters: RetrievalFilters,
    embedder: EmbeddingPort,
    index: VectorIndexPort,
) -> tuple[RetrievalResult, ...]:
    """Embed a query and retrieve only text paired with complete citation metadata."""

    if not query.strip():
        raise ValueError("query must not be blank")
    if not 1 <= top_k <= 50:
        raise ValueError("top_k must be between 1 and 50")

    index.ensure_collection(embedder.dimension)
    vector = embedder.embed_query(query)
    if len(vector) != embedder.dimension:
        raise EmbeddingError(
            f"query embedding dimension {len(vector)} does not match configured dimension "
            f"{embedder.dimension}"
        )
    matches = index.search(vector, top_k=top_k, filters=filters)
    return tuple(
        RetrievalResult(
            score=match.score,
            text=match.chunk.text,
            citation=CitationMetadata.from_chunk(match.chunk),
        )
        for match in matches
    )
