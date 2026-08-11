"""Deterministic JSONL output and human-readable ingestion summaries."""

import os
import tempfile
from pathlib import Path

from aduan_my.domain.official_sources import IngestionResult
from aduan_my.exceptions import IngestionWriteError


def write_chunks_jsonl(result: IngestionResult, output_path: Path) -> None:
    """Atomically replace a JSONL artifact using deterministic chunk order."""

    try:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporary_name = tempfile.mkstemp(
            prefix=f".{output_path.name}.",
            suffix=".tmp",
            dir=output_path.parent,
            text=True,
        )
        temporary_path = Path(temporary_name)
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as output:
                for chunk in result.chunks:
                    output.write(chunk.model_dump_json())
                    output.write("\n")
            temporary_path.replace(output_path)
        except Exception:
            temporary_path.unlink(missing_ok=True)
            raise
    except OSError as exc:
        raise IngestionWriteError(f"could not write ingestion output: {output_path}") from exc


def ingestion_summary(result: IngestionResult) -> str:
    """Render statuses without exposing source content."""

    lines = [
        f"Corpus: {result.corpus_version}",
        f"Documents: {len(result.documents)}",
        f"Chunks: {len(result.chunks)}",
    ]
    lines.extend(
        f"- {document.source_key}: {document.status.value} ({document.chunk_count} chunks)"
        for document in result.documents
    )
    return "\n".join(lines)
