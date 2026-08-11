"""Opt-in real FastEmbed and Qdrant Local Mode smoke test.

This test downloads approximately 220 MB of model weights on its first run.
"""

from pathlib import Path

import pytest
from tests.fakes.chunks import synthetic_chunk

from aduan_my.adapters.retrieval import FastEmbedAdapter, QdrantLocalVectorIndex
from aduan_my.application.index_guidance import index_guidance_chunks
from aduan_my.application.retrieve_guidance import retrieve_guidance
from aduan_my.domain.retrieval import RetrievalFilters

pytestmark = pytest.mark.integration


def test_real_multilingual_dense_retrieval(tmp_path: Path) -> None:
    delivery = synthetic_chunk(
        (
            "The ordered parcel was not delivered. Keep the promised delivery date and tracking "
            "status. Barang pesanan tidak sampai. Simpan tarikh penghantaran dan status penjejakan."
        ),
        document_version="real-delivery-v1",
        ordinal=0,
        url="https://synthetic.example.gov.my/delivery",
    )
    refund = synthetic_chunk(
        (
            "The buyer requested a refund but the merchant refused. Pembeli meminta bayaran balik "
            "tetapi penjual menolak permintaan itu."
        ),
        document_version="real-refund-v1",
        ordinal=0,
        url="https://synthetic.example.gov.my/refund",
    )
    embedder = FastEmbedAdapter(cache_dir=Path("var/retrieval/models"))
    index = QdrantLocalVectorIndex(
        storage_path=tmp_path / "qdrant",
        collection_name="integration_guidance",
    )
    try:
        report = index_guidance_chunks((delivery, refund), embedder=embedder, index=index)
        assert report.point_count == 2

        english = retrieve_guidance(
            "The merchant rejected my request to return the payment",
            top_k=1,
            filters=RetrievalFilters(jurisdiction="Malaysia"),
            embedder=embedder,
            index=index,
        )
        bahasa = retrieve_guidance(
            "Barang pesanan saya tidak sampai dan tiada status penghantaran",
            top_k=1,
            filters=RetrievalFilters(jurisdiction="Malaysia"),
            embedder=embedder,
            index=index,
        )
        assert english[0].citation.chunk_id == refund.chunk_id
        assert bahasa[0].citation.chunk_id == delivery.chunk_id
    finally:
        index.close()
