"""CLI composition root for local dense index construction."""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from aduan_my.adapters.ingestion.chunk_file import load_chunks_jsonl
from aduan_my.adapters.retrieval import FastEmbedAdapter, QdrantLocalVectorIndex
from aduan_my.adapters.retrieval.fastembed_embedder import (
    DEFAULT_EMBEDDING_DIMENSION,
    DEFAULT_MODEL_NAME,
)
from aduan_my.application.index_guidance import index_guidance_chunks
from aduan_my.exceptions import AduanMYError

DEFAULT_STORAGE_PATH = Path("var/retrieval/qdrant")
DEFAULT_MODEL_CACHE_PATH = Path("var/retrieval/models")
DEFAULT_COLLECTION_NAME = "aduanmy_official_guidance"


def _argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="aduanmy-index",
        description="Embed Step 2 JSONL chunks and upsert them into Qdrant Local Mode.",
    )
    parser.add_argument("--chunks", required=True, type=Path)
    parser.add_argument("--storage", type=Path, default=DEFAULT_STORAGE_PATH)
    parser.add_argument("--model-cache", type=Path, default=DEFAULT_MODEL_CACHE_PATH)
    parser.add_argument("--collection", default=DEFAULT_COLLECTION_NAME)
    parser.add_argument("--model", default=DEFAULT_MODEL_NAME)
    parser.add_argument("--dimension", type=int, default=DEFAULT_EMBEDDING_DIMENSION)
    parser.add_argument(
        "--local-files-only",
        action="store_true",
        help="Fail instead of downloading model files that are absent from the cache.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Build or update the local dense index."""

    arguments = _argument_parser().parse_args(argv)
    index: QdrantLocalVectorIndex | None = None
    try:
        chunks = load_chunks_jsonl(arguments.chunks)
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
        report = index_guidance_chunks(chunks, embedder=embedder, index=index)
    except (AduanMYError, ValueError) as exc:
        print(f"Indexing failed: {exc}", file=sys.stderr)
        return 2
    finally:
        if index is not None:
            index.close()

    print(report.model_dump_json(indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
