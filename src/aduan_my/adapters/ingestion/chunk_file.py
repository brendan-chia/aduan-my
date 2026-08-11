"""Strict loading of deterministic JSONL chunks produced by Step 2."""

from pathlib import Path

from pydantic import ValidationError

from aduan_my.domain.official_sources import OfficialSourceChunk
from aduan_my.exceptions import ChunkFileError


def load_chunks_jsonl(path: Path) -> tuple[OfficialSourceChunk, ...]:
    """Load ordered chunks and reject malformed or conflicting duplicate records."""

    chunks: list[OfficialSourceChunk] = []
    seen: dict[str, OfficialSourceChunk] = {}
    try:
        with path.open("r", encoding="utf-8") as source:
            for line_number, line in enumerate(source, start=1):
                if not line.strip():
                    continue
                try:
                    chunk = OfficialSourceChunk.model_validate_json(line)
                except ValidationError as exc:
                    raise ChunkFileError(
                        f"invalid chunk JSONL record at line {line_number}: {exc}"
                    ) from exc
                previous = seen.get(chunk.chunk_id)
                if previous is not None:
                    if previous != chunk:
                        raise ChunkFileError(
                            f"conflicting duplicate chunk ID at line {line_number}"
                        )
                    continue
                seen[chunk.chunk_id] = chunk
                chunks.append(chunk)
    except OSError as exc:
        raise ChunkFileError(f"could not read chunk JSONL: {path}") from exc
    if not chunks:
        raise ChunkFileError("chunk JSONL contains no records")
    return tuple(chunks)
