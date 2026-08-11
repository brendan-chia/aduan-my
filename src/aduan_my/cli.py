"""Command-line composition root for maintainer-operated source ingestion."""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from aduan_my.adapters.ingestion import JsonSourceManifestLoader, LocalDocumentParser
from aduan_my.adapters.ingestion.reporting import ingestion_summary, write_chunks_jsonl
from aduan_my.application.ingest_sources import ingest_official_sources
from aduan_my.domain.official_sources import IngestionStatus
from aduan_my.domain.source_chunking import ChunkingConfig
from aduan_my.exceptions import AduanMYError


def _argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="aduanmy-ingest",
        description="Ingest reviewed local official-source snapshots into deterministic JSONL.",
    )
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--max-words", type=int, default=120)
    parser.add_argument("--overlap-words", type=int, default=20)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run ingestion and return a process exit status."""

    arguments = _argument_parser().parse_args(argv)
    try:
        result = ingest_official_sources(
            arguments.manifest,
            loader=JsonSourceManifestLoader(),
            parser=LocalDocumentParser(),
            chunking=ChunkingConfig(
                max_words=arguments.max_words,
                overlap_words=arguments.overlap_words,
            ),
        )
        write_chunks_jsonl(result, arguments.output)
    except (AduanMYError, ValueError) as exc:
        print(f"Ingestion failed: {exc}", file=sys.stderr)
        return 2

    print(ingestion_summary(result))
    successful_statuses = {IngestionStatus.SUCCESS, IngestionStatus.PARTIAL_TEXT}
    return 0 if all(item.status in successful_statuses for item in result.documents) else 1


if __name__ == "__main__":
    raise SystemExit(main())
