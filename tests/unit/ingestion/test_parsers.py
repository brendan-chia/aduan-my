"""Local text and PDF parser tests using synthetic content only."""

from pathlib import Path
from typing import NoReturn

import pytest
from pypdf import PdfWriter
from pypdf.generic import ContentStream, DecodedStreamObject, DictionaryObject, NameObject

from aduan_my.adapters.ingestion import documents
from aduan_my.adapters.ingestion.documents import LocalDocumentParser
from aduan_my.domain.official_sources import IngestionStatus


def _write_text_pdf(path: Path, text: str) -> None:
    writer = PdfWriter()
    page = writer.add_blank_page(width=612, height=792)
    page[NameObject("/Resources")] = DictionaryObject(
        {
            NameObject("/Font"): DictionaryObject(
                {
                    NameObject("/F1"): DictionaryObject(
                        {
                            NameObject("/Type"): NameObject("/Font"),
                            NameObject("/Subtype"): NameObject("/Type1"),
                            NameObject("/BaseFont"): NameObject("/Helvetica"),
                        }
                    )
                }
            )
        }
    )
    stream = DecodedStreamObject()
    escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream.set_data(f"BT /F1 12 Tf 72 720 Td ({escaped}) Tj ET".encode("ascii"))
    page.replace_contents(ContentStream(stream, writer))
    writer.write(path)


def test_utf8_text_and_markdown_parse_successfully(tmp_path: Path) -> None:
    parser = LocalDocumentParser()
    for suffix in (".txt", ".md", ".markdown"):
        source = tmp_path / f"source{suffix}"
        source.write_text("# Heading\r\n\r\nSynthetic   text", encoding="utf-8")
        parsed = parser.parse(source)
        assert parsed.status is IngestionStatus.SUCCESS
        assert parsed.pages[0].text == "# Heading\n\nSynthetic text"
        assert parsed.pages[0].page_number is None


def test_text_pdf_preserves_page_number_and_extracts_text(tmp_path: Path) -> None:
    source = tmp_path / "synthetic.pdf"
    _write_text_pdf(source, "Synthetic PDF guidance")
    parsed = LocalDocumentParser().parse(source)
    assert parsed.status is IngestionStatus.SUCCESS
    assert parsed.pages[0].page_number == 1
    assert "Synthetic PDF guidance" in parsed.pages[0].text


def test_blank_pdf_is_explicitly_unsupported_scanned_pdf(tmp_path: Path) -> None:
    source = tmp_path / "blank.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    writer.write(source)
    parsed = LocalDocumentParser().parse(source)
    assert parsed.status is IngestionStatus.UNSUPPORTED_SCANNED_PDF
    assert parsed.pages[0].warning == "page 1 has no extractable text"


def test_empty_text_and_invalid_utf8_are_explicit_failures(tmp_path: Path) -> None:
    empty = tmp_path / "empty.txt"
    empty.write_text(" \n\n", encoding="utf-8")
    invalid = tmp_path / "invalid.md"
    invalid.write_bytes(b"\xff\xfe")
    parser = LocalDocumentParser()
    assert parser.parse(empty).status is IngestionStatus.EMPTY_DOCUMENT
    assert parser.parse(invalid).status is IngestionStatus.PARSE_FAILED


def test_unsupported_file_type_is_not_parsed(tmp_path: Path) -> None:
    source = tmp_path / "source.html"
    source.write_text("Synthetic", encoding="utf-8")
    assert LocalDocumentParser().parse(source).status is IngestionStatus.UNSUPPORTED_FILE_TYPE


def test_failed_pdf_page_is_reported_and_not_silently_discarded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class BrokenPage:
        def extract_text(self) -> NoReturn:
            raise RuntimeError("synthetic extraction failure")

    class FakeReader:
        def __init__(self, _path: Path) -> None:
            self.pages = (BrokenPage(),)

    source = tmp_path / "broken-page.pdf"
    source.write_bytes(b"synthetic placeholder")
    monkeypatch.setattr(documents, "PdfReader", FakeReader)
    parsed = LocalDocumentParser().parse(source)
    assert parsed.status is IngestionStatus.PAGE_EXTRACTION_FAILED
    assert parsed.pages[0].page_number == 1
    assert parsed.pages[0].warning == "page 1 text extraction failed"
