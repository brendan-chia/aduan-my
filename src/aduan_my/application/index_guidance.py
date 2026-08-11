"""Framework-independent service for embedding and indexing official chunks."""

from collections import defaultdict
from collections.abc import Sequence

from aduan_my.application.ports.retrieval import EmbeddingPort, VectorIndexPort
from aduan_my.domain.identifiers import stable_id
from aduan_my.domain.official_sources import OfficialSourceChunk
from aduan_my.domain.retrieval import IndexingReport, StoredVector
from aduan_my.exceptions import ChunkFileError, EmbeddingError


def source_identity(chunk: OfficialSourceChunk) -> str:
    """Identify a logical source independently of its changing document version."""

    return stable_id(
        "source_identity",
        str(chunk.official_url),
        chunk.jurisdiction,
        chunk.document_type,
    )


def embedding_text(chunk: OfficialSourceChunk) -> str:
    """Include a retained section heading in the passage representation."""

    if chunk.section_heading is None:
        return chunk.text
    return f"{chunk.section_heading}\n{chunk.text}"


def index_guidance_chunks(
    chunks: Sequence[OfficialSourceChunk],
    *,
    embedder: EmbeddingPort,
    index: VectorIndexPort,
) -> IndexingReport:
    """Embed chunks, replace old source versions, and idempotently upsert points."""

    chunk_ids = [chunk.chunk_id for chunk in chunks]
    if len(chunk_ids) != len(set(chunk_ids)):
        raise ChunkFileError("chunk input contains duplicate chunk IDs")

    index.ensure_collection(embedder.dimension)
    if not chunks:
        return IndexingReport(
            collection_name=index.collection_name,
            model_name=embedder.model_name,
            embedding_dimension=embedder.dimension,
            input_chunks=0,
            indexed_points=0,
            deleted_points=0,
            point_count=index.point_count(),
        )

    vectors = embedder.embed_documents([embedding_text(chunk) for chunk in chunks])
    if len(vectors) != len(chunks):
        raise EmbeddingError("embedding adapter returned the wrong number of vectors")
    for vector in vectors:
        if len(vector) != embedder.dimension:
            raise EmbeddingError(
                f"embedding dimension {len(vector)} does not match configured dimension "
                f"{embedder.dimension}"
            )

    grouped: dict[str, list[StoredVector]] = defaultdict(list)
    for chunk, vector in zip(chunks, vectors, strict=True):
        identity = source_identity(chunk)
        grouped[identity].append(StoredVector(source_identity=identity, vector=vector, chunk=chunk))

    indexed_points = 0
    deleted_points = 0
    for identity, records in grouped.items():
        document_ids = {record.chunk.document_id for record in records}
        if len(document_ids) != 1:
            raise ChunkFileError(
                "one JSONL input cannot contain multiple document versions for the same source"
            )
        mutation = index.replace_source(
            source_identity=identity,
            document_id=document_ids.pop(),
            records=records,
        )
        indexed_points += mutation.upserted_points
        deleted_points += mutation.deleted_points

    return IndexingReport(
        collection_name=index.collection_name,
        model_name=embedder.model_name,
        embedding_dimension=embedder.dimension,
        input_chunks=len(chunks),
        indexed_points=indexed_points,
        deleted_points=deleted_points,
        point_count=index.point_count(),
    )
