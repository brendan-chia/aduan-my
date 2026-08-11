"""Heading-aware deterministic chunk-boundary tests."""

import pytest

from aduan_my.domain.official_sources import ParsedPage
from aduan_my.domain.source_chunking import ChunkingConfig, chunk_pages


def test_chunks_respect_headings_and_controlled_overlap() -> None:
    pages = (
        ParsedPage(
            page_number=1,
            text=(
                "# First section\n"
                "one two three four five six seven eight nine\n"
                "# Second section\n"
                "alpha beta gamma delta epsilon zeta"
            ),
        ),
    )
    chunks = chunk_pages(pages, ChunkingConfig(max_words=5, overlap_words=2))

    assert [chunk.ordinal for chunk in chunks] == [0, 1, 2, 3, 4]
    assert [chunk.section_heading for chunk in chunks[:3]] == ["First section"] * 3
    assert [chunk.section_heading for chunk in chunks[3:]] == ["Second section"] * 2
    assert chunks[0].text.split()[-2:] == chunks[1].text.split()[:2]
    assert chunks[1].text.split()[-2:] == chunks[2].text.split()[:2]
    assert all(len(chunk.text.split()) <= 5 for chunk in chunks)
    assert all(chunk.page_number == 1 for chunk in chunks)


def test_chunks_never_cross_page_boundaries() -> None:
    pages = (
        ParsedPage(page_number=1, text="page one has several synthetic words"),
        ParsedPage(page_number=2, text="page two has other synthetic words"),
    )
    chunks = chunk_pages(pages, ChunkingConfig(max_words=20, overlap_words=3))
    assert [chunk.page_number for chunk in chunks] == [1, 2]


@pytest.mark.parametrize(
    ("max_words", "overlap_words"),
    [(0, 0), (5, -1), (5, 5), (5, 6)],
)
def test_invalid_chunk_configuration_is_rejected(max_words: int, overlap_words: int) -> None:
    with pytest.raises(ValueError):
        ChunkingConfig(max_words=max_words, overlap_words=overlap_words)
