"""Offline tests for bounded Streamlit evidence intake."""

from pathlib import Path

from aduan_my.application.evidence_intake import UploadedEvidence, inspect_evidence_uploads
from aduan_my.domain.official_sources import IngestionStatus, ParsedDocument, ParsedPage


class MappingExtractor:
    """Return one deterministic parser result per file suffix."""

    def __init__(self, results: dict[str, ParsedDocument]) -> None:
        self.results = results

    def parse(self, source_path: Path) -> ParsedDocument:
        return self.results[source_path.suffix]


def test_text_upload_is_accepted_with_stable_synthetic_id() -> None:
    extractor = MappingExtractor(
        {
            ".txt": ParsedDocument(
                status=IngestionStatus.SUCCESS,
                pages=(ParsedPage(page_number=None, text="Synthetic order text."),),
            )
        }
    )
    upload = UploadedEvidence(filename="order.txt", content=b"Synthetic order text.")

    first = inspect_evidence_uploads((upload,), extractor=extractor, max_bytes=1_000)
    second = inspect_evidence_uploads((upload,), extractor=extractor, max_bytes=1_000)

    assert first.issues == ()
    assert first.accepted[0].text == "Synthetic order text."
    assert first.accepted[0].evidence_id == second.accepted[0].evidence_id


def test_oversized_scanned_and_malformed_uploads_are_visible() -> None:
    extractor = MappingExtractor(
        {
            ".pdf": ParsedDocument(
                status=IngestionStatus.UNSUPPORTED_SCANNED_PDF,
                messages=("PDF has no extractable text",),
            ),
            ".txt": ParsedDocument(
                status=IngestionStatus.PARSE_FAILED,
                messages=("invalid UTF-8",),
            ),
        }
    )
    inspection = inspect_evidence_uploads(
        (
            UploadedEvidence(filename="large.txt", content=b"12345"),
            UploadedEvidence(filename="scan.pdf", content=b"pdf"),
            UploadedEvidence(filename="broken.txt", content=b"bad"),
            UploadedEvidence(filename="unsupported.exe", content=b"bin"),
        ),
        extractor=extractor,
        max_bytes=4,
    )

    assert inspection.accepted == ()
    assert [issue.code for issue in inspection.issues] == [
        "oversized_file",
        "unsupported_scanned_pdf",
        "malformed_evidence",
        "unsupported_file_type",
    ]
    assert "OCR" in inspection.issues[1].message


def test_partial_text_is_accepted_but_retains_parser_warnings() -> None:
    extractor = MappingExtractor(
        {
            ".pdf": ParsedDocument(
                status=IngestionStatus.PARTIAL_TEXT,
                pages=(
                    ParsedPage(page_number=1, text="Synthetic page one."),
                    ParsedPage(page_number=2, text="", warning="page 2 has no text"),
                ),
                messages=("page 2 has no text",),
            )
        }
    )

    inspection = inspect_evidence_uploads(
        (UploadedEvidence(filename="partial.pdf", content=b"pdf"),),
        extractor=extractor,
        max_bytes=1_000,
    )

    assert inspection.issues == ()
    assert inspection.accepted[0].status is IngestionStatus.PARTIAL_TEXT
    assert inspection.accepted[0].messages == ("page 2 has no text",)
