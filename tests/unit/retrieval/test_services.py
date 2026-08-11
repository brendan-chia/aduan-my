"""Offline unit tests for indexing and dense retrieval services."""

from collections.abc import Sequence
from datetime import date

import pytest
from tests.fakes.chunks import synthetic_chunk
from tests.fakes.retrieval import DeterministicEmbeddingFake, InMemoryVectorIndexFake

from aduan_my.application.index_guidance import index_guidance_chunks
from aduan_my.application.retrieve_guidance import retrieve_guidance
from aduan_my.domain.retrieval import RetrievalFilters
from aduan_my.exceptions import EmbeddingDimensionMismatchError, EmbeddingError


def test_english_and_bahasa_melayu_queries_retrieve_expected_fixtures() -> None:
    delivery = synthetic_chunk(
        "Keep the delivery status and proof when an order was not delivered.",
        document_version="delivery-v1",
        ordinal=0,
        url="https://synthetic.example.gov.my/delivery",
    )
    refund = synthetic_chunk(
        "Keep the refund request and the merchant response about returning money.",
        document_version="refund-v1",
        ordinal=0,
        url="https://synthetic.example.gov.my/refund",
    )
    embedder = DeterministicEmbeddingFake()
    index = InMemoryVectorIndexFake()
    index_guidance_chunks((delivery, refund), embedder=embedder, index=index)

    english = retrieve_guidance(
        "Where is my delivery status?",
        top_k=1,
        filters=RetrievalFilters(),
        embedder=embedder,
        index=index,
    )
    bahasa = retrieve_guidance(
        "Apakah bukti permintaan bayaran balik wang?",
        top_k=1,
        filters=RetrievalFilters(),
        embedder=embedder,
        index=index,
    )

    assert english[0].citation.chunk_id == delivery.chunk_id
    assert bahasa[0].citation.chunk_id == refund.chunk_id
    assert english[0].text == delivery.text
    assert english[0].citation.official_url == delivery.official_url


def test_reindex_is_idempotent_and_creates_no_duplicate_points() -> None:
    chunks = (
        synthetic_chunk("Delivery record one", document_version="v1", ordinal=0),
        synthetic_chunk("Delivery record two", document_version="v1", ordinal=1),
    )
    embedder = DeterministicEmbeddingFake()
    index = InMemoryVectorIndexFake()
    first = index_guidance_chunks(chunks, embedder=embedder, index=index)
    second = index_guidance_chunks(chunks, embedder=embedder, index=index)
    assert first.point_count == 2
    assert second.point_count == 2
    assert second.deleted_points == 0


def test_new_document_version_replaces_all_old_points_for_source() -> None:
    old = (
        synthetic_chunk("Old delivery passage", document_version="v1", ordinal=0),
        synthetic_chunk("Second old passage", document_version="v1", ordinal=1),
    )
    new = (synthetic_chunk("New delivery passage", document_version="v2", ordinal=0),)
    embedder = DeterministicEmbeddingFake()
    index = InMemoryVectorIndexFake()
    index_guidance_chunks(old, embedder=embedder, index=index)
    report = index_guidance_chunks(new, embedder=embedder, index=index)
    assert report.deleted_points == 2
    assert report.point_count == 1
    result = retrieve_guidance(
        "delivery",
        top_k=5,
        filters=RetrievalFilters(),
        embedder=embedder,
        index=index,
    )
    assert [item.citation.document_id for item in result] == [new[0].document_id]


def test_metadata_filters_apply_before_top_k_ranking() -> None:
    malaysia_guidance = synthetic_chunk(
        "Refund guidance and records",
        document_version="my-v1",
        ordinal=0,
    )
    singapore_guidance = synthetic_chunk(
        "Refund guidance and records",
        document_version="sg-v1",
        ordinal=0,
        jurisdiction="Singapore",
        url="https://synthetic.example.sg/refund",
    )
    malaysia_notice = synthetic_chunk(
        "Refund notice",
        document_version="notice-v1",
        ordinal=0,
        document_type="notice",
        effective_date=date(2025, 1, 1),
        url="https://synthetic.example.gov.my/notice",
    )
    embedder = DeterministicEmbeddingFake()
    index = InMemoryVectorIndexFake()
    index_guidance_chunks(
        (malaysia_guidance, singapore_guidance, malaysia_notice),
        embedder=embedder,
        index=index,
    )
    result = retrieve_guidance(
        "refund",
        top_k=5,
        filters=RetrievalFilters(
            jurisdiction="Malaysia",
            document_type="educational_guidance",
            effective_date_from=date(2026, 1, 1),
            effective_date_to=date(2026, 12, 31),
        ),
        embedder=embedder,
        index=index,
    )
    assert [item.citation.chunk_id for item in result] == [malaysia_guidance.chunk_id]


def test_collection_dimension_mismatch_fails_before_embedding() -> None:
    with pytest.raises(EmbeddingDimensionMismatchError):
        index_guidance_chunks(
            (synthetic_chunk("Delivery", document_version="v1", ordinal=0),),
            embedder=DeterministicEmbeddingFake(),
            index=InMemoryVectorIndexFake(existing_dimension=3),
        )


def test_wrong_embedding_dimension_is_rejected() -> None:
    class WrongDimensionEmbeddingFake(DeterministicEmbeddingFake):
        def embed_documents(self, texts: Sequence[str]) -> tuple[tuple[float, ...], ...]:
            return tuple((1.0, 0.0, 0.0) for _text in texts)

    with pytest.raises(EmbeddingError, match="dimension"):
        index_guidance_chunks(
            (synthetic_chunk("Delivery", document_version="v1", ordinal=0),),
            embedder=WrongDimensionEmbeddingFake(),
            index=InMemoryVectorIndexFake(),
        )
