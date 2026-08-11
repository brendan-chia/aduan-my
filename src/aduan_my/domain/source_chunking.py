"""Deterministic heading-aware word chunking with bounded overlap."""

from __future__ import annotations

import re
from dataclasses import dataclass

from aduan_my.domain.official_sources import ChunkDraft, ParsedPage
from aduan_my.domain.text_normalization import normalize_source_text

_MARKDOWN_HEADING = re.compile(r"^#{1,6}\s+(.+?)\s*#*$")


@dataclass(frozen=True, slots=True)
class ChunkingConfig:
    max_words: int = 120
    overlap_words: int = 20
    policy_version: str = "heading_words_v1"

    def __post_init__(self) -> None:
        if self.max_words <= 0:
            raise ValueError("max_words must be greater than zero")
        if self.overlap_words < 0 or self.overlap_words >= self.max_words:
            raise ValueError("overlap_words must be non-negative and smaller than max_words")
        if not self.policy_version.strip():
            raise ValueError("policy_version must not be blank")


def _is_plain_text_heading(line: str) -> bool:
    letters = [character for character in line if character.isalpha()]
    return bool(letters) and len(line) <= 100 and line.upper() == line


def _sections(text: str) -> tuple[tuple[str | None, str], ...]:
    sections: list[tuple[str | None, str]] = []
    heading: str | None = None
    body_lines: list[str] = []
    for line in text.splitlines():
        match = _MARKDOWN_HEADING.fullmatch(line)
        next_heading = match.group(1).strip() if match else None
        if next_heading is None and _is_plain_text_heading(line):
            next_heading = line.strip()
        if next_heading is not None:
            body = normalize_source_text("\n".join(body_lines))
            if body:
                sections.append((heading, body))
            heading = next_heading
            body_lines = []
        else:
            body_lines.append(line)
    body = normalize_source_text("\n".join(body_lines))
    if body:
        sections.append((heading, body))
    return tuple(sections)


def chunk_pages(
    pages: tuple[ParsedPage, ...], config: ChunkingConfig | None = None
) -> tuple[ChunkDraft, ...]:
    """Chunk each page/section independently and preserve deterministic order."""

    selected_config = config or ChunkingConfig()
    chunks: list[ChunkDraft] = []
    ordinal = 0
    step = selected_config.max_words - selected_config.overlap_words
    for page in pages:
        for heading, body in _sections(page.text):
            words = body.split()
            for start in range(0, len(words), step):
                selected = words[start : start + selected_config.max_words]
                if not selected:
                    continue
                chunks.append(
                    ChunkDraft(
                        ordinal=ordinal,
                        page_number=page.page_number,
                        section_heading=heading,
                        text=" ".join(selected),
                    )
                )
                ordinal += 1
                if start + selected_config.max_words >= len(words):
                    break
    return tuple(chunks)
