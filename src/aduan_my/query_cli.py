"""CLI composition root for local dense, lexical, and hybrid retrieval."""

import argparse
import sys
from collections.abc import Sequence
from datetime import date
from pathlib import Path

from aduan_my.adapters.ingestion.chunk_file import load_chunks_jsonl
from aduan_my.adapters.retrieval import (
    BM25LexicalIndex,
    FastEmbedAdapter,
    QdrantLocalVectorIndex,
)
from aduan_my.adapters.retrieval.fastembed_embedder import (
    DEFAULT_EMBEDDING_DIMENSION,
    DEFAULT_MODEL_NAME,
)
from aduan_my.application.hybrid_retrieval import HybridRetriever
from aduan_my.domain.retrieval import HybridRetrievalConfig, RetrievalFilters, RetrievalMode
from aduan_my.exceptions import AduanMYError
from aduan_my.index_cli import (
    DEFAULT_COLLECTION_NAME,
    DEFAULT_MODEL_CACHE_PATH,
    DEFAULT_STORAGE_PATH,
)
from aduan_my.main_cli import DEFAULT_CHUNKS_PATH


def _iso_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("date must use YYYY-MM-DD") from exc


def _argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="aduanmy-query",
        description="Query local dense, BM25, or hybrid retrieval with ranking diagnostics.",
    )
    parser.add_argument("--query", required=True)
    parser.add_argument("--mode", choices=tuple(RetrievalMode), default=RetrievalMode.HYBRID)
    parser.add_argument("--chunks", type=Path, default=DEFAULT_CHUNKS_PATH)
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--dense-candidates", type=int, default=20)
    parser.add_argument("--lexical-candidates", type=int, default=20)
    parser.add_argument("--rrf-k", type=int, default=60)
    parser.add_argument("--jurisdiction")
    parser.add_argument("--document-type")
    parser.add_argument("--effective-date-from", type=_iso_date)
    parser.add_argument("--effective-date-to", type=_iso_date)
    parser.add_argument("--storage", type=Path, default=DEFAULT_STORAGE_PATH)
    parser.add_argument("--model-cache", type=Path, default=DEFAULT_MODEL_CACHE_PATH)
    parser.add_argument("--collection", default=DEFAULT_COLLECTION_NAME)
    parser.add_argument("--model", default=DEFAULT_MODEL_NAME)
    parser.add_argument("--dimension", type=int, default=DEFAULT_EMBEDDING_DIMENSION)
    parser.add_argument("--local-files-only", action="store_true")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Query local retrieval and print cited results with deterministic debug fields."""

    arguments = _argument_parser().parse_args(argv)
    index: QdrantLocalVectorIndex | None = None
    try:
        filters = RetrievalFilters(
            jurisdiction=arguments.jurisdiction,
            document_type=arguments.document_type,
            effective_date_from=arguments.effective_date_from,
            effective_date_to=arguments.effective_date_to,
        )
        chunks = load_chunks_jsonl(arguments.chunks)
        config = HybridRetrievalConfig(
            dense_candidates=arguments.dense_candidates,
            lexical_candidates=arguments.lexical_candidates,
            final_top_k=arguments.top_k,
            rrf_k=arguments.rrf_k,
        )
        embedder = FastEmbedAdapter(
            model_name=arguments.model,
            cache_dir=arguments.model_cache,
            expected_dimension=arguments.dimension,
            local_files_only=arguments.local_files_only,
        )
        index = QdrantLocalVectorIndex(
            storage_path=arguments.storage,
            collection_name=arguments.collection,
        )
        retriever = HybridRetriever(
            embedder=embedder,
            vector_index=index,
            lexical_index=BM25LexicalIndex(chunks),
            config=config,
            filters=filters,
        )
        results = retriever.retrieve(arguments.query, RetrievalMode(arguments.mode))
    except (AduanMYError, ValueError) as exc:
        print(f"Query failed: {exc}", file=sys.stderr)
        return 2
    finally:
        if index is not None:
            index.close()

    for result in results:
        print(result.model_dump_json())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
