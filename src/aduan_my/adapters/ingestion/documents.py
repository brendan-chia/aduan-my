"""UTF-8 text, Markdown, and text-based PDF parsing."""

from pathlib import Path

from pypdf import PdfReader

from aduan_my.domain.official_sources import (
    SUPPORTED_SOURCE_SUFFIXES,
    IngestionStatus,
    ParsedDocument,
    ParsedPage,
)
from aduan_my.domain.text_normalization import normalize_source_text

_TEXT_SUFFIXES = frozenset({".txt", ".md", ".markdown"})


class LocalDocumentParser:
    """Parse supported local source snapshots without OCR or silent page loss."""

    def parse(self, source_path: Path) -> ParsedDocument:
        suffix = source_path.suffix.casefold()
        if suffix not in SUPPORTED_SOURCE_SUFFIXES:
            return ParsedDocument(
                status=IngestionStatus.UNSUPPORTED_FILE_TYPE,
                messages=(f"unsupported file type: {suffix or '<none>'}",),
            )
        if suffix in _TEXT_SUFFIXES:
            return self._parse_text(source_path)
        return self._parse_pdf(source_path)

    def _parse_text(self, source_path: Path) -> ParsedDocument:
        try:
            text = normalize_source_text(source_path.read_text(encoding="utf-8"))
        except UnicodeDecodeError:
            return ParsedDocument(
                status=IngestionStatus.PARSE_FAILED,
                messages=("text source is not valid UTF-8",),
            )
        except OSError:
            return ParsedDocument(
                status=IngestionStatus.PARSE_FAILED,
                messages=("text source could not be read",),
            )
        if not text:
            return ParsedDocument(
                status=IngestionStatus.EMPTY_DOCUMENT,
                messages=("text source contains no content",),
            )
        return ParsedDocument(
            status=IngestionStatus.SUCCESS,
            pages=(ParsedPage(page_number=None, text=text),),
        )

    def _parse_pdf(self, source_path: Path) -> ParsedDocument:
        try:
            reader = PdfReader(source_path)
        except Exception:
            return ParsedDocument(
                status=IngestionStatus.PARSE_FAILED,
                messages=("PDF could not be parsed",),
            )

        pages: list[ParsedPage] = []
        failed = False
        empty = False
        for page_number, page in enumerate(reader.pages, start=1):
            try:
                extracted = page.extract_text() or ""
            except Exception:
                failed = True
                pages.append(
                    ParsedPage(
                        page_number=page_number,
                        text="",
                        warning=f"page {page_number} text extraction failed",
                    )
                )
                continue
            text = normalize_source_text(extracted)
            warning = None
            if not text:
                empty = True
                warning = f"page {page_number} has no extractable text"
            pages.append(ParsedPage(page_number=page_number, text=text, warning=warning))

        messages = tuple(page.warning for page in pages if page.warning is not None)
        if failed:
            return ParsedDocument(
                status=IngestionStatus.PAGE_EXTRACTION_FAILED,
                pages=tuple(pages),
                messages=messages,
            )
        if not pages or all(not page.text for page in pages):
            return ParsedDocument(
                status=IngestionStatus.UNSUPPORTED_SCANNED_PDF,
                pages=tuple(pages),
                messages=messages or ("PDF has no extractable text; OCR is not supported",),
            )
        return ParsedDocument(
            status=IngestionStatus.PARTIAL_TEXT if empty else IngestionStatus.SUCCESS,
            pages=tuple(pages),
            messages=messages,
        )
