"""Bounded, explicit intake for synthetic evidence uploads."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal

from aduan_my.application.ports.source_loading import DocumentTextExtractor
from aduan_my.domain.official_sources import (
    SUPPORTED_SOURCE_SUFFIXES,
    IngestionStatus,
    ParsedPage,
)

UploadIssueCode = Literal[
    "blank_filename",
    "path_traversal",
    "empty_upload",
    "duplicate_upload",
    "malformed_evidence",
    "oversized_file",
    "too_many_files",
    "unsupported_file_type",
    "unsupported_scanned_pdf",
]


@dataclass(frozen=True, slots=True)
class UploadedEvidence:
    """One untrusted upload received from the delivery adapter."""

    filename: str
    content: bytes
    evidence_id: str | None = None


@dataclass(frozen=True, slots=True)
class EvidenceUploadIssue:
    """A safe, user-facing explanation for why one upload was not accepted."""

    filename: str
    code: UploadIssueCode
    message: str


@dataclass(frozen=True, slots=True)
class ParsedEvidence:
    """Accepted text plus page-aware extraction diagnostics."""

    evidence_id: str
    filename: str
    text: str
    status: IngestionStatus
    pages: tuple[ParsedPage, ...]
    messages: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class EvidenceInspection:
    """All accepted uploads and all rejected uploads from one inspection."""

    accepted: tuple[ParsedEvidence, ...]
    issues: tuple[EvidenceUploadIssue, ...]


_ACCEPTED_STATUSES = frozenset({IngestionStatus.SUCCESS, IngestionStatus.PARTIAL_TEXT})
_MAX_UPLOAD_COUNT = 50


def inspect_evidence_uploads(
    uploads: tuple[UploadedEvidence, ...],
    *,
    extractor: DocumentTextExtractor,
    max_bytes: int,
) -> EvidenceInspection:
    """Validate and text-extract uploads without silently dropping failures.

    The parser is deliberately passed in through an application-owned protocol.
    The service writes each item to a short-lived temporary path because the
    existing parser has a page-aware path-based contract. No upload path is
    retained after this function returns.
    """

    if max_bytes <= 0:
        raise ValueError("max_bytes must be greater than zero")

    accepted: list[ParsedEvidence] = []
    issues: list[EvidenceUploadIssue] = []
    seen_ids: set[str] = set()
    if len(uploads) > _MAX_UPLOAD_COUNT:
        return EvidenceInspection(
            accepted=(),
            issues=(
                EvidenceUploadIssue(
                    filename="<upload batch>",
                    code="too_many_files",
                    message="Upload no more than 50 synthetic evidence files at once.",
                ),
            ),
        )

    for upload in uploads:
        raw_filename = upload.filename.strip()
        if "/" in raw_filename or "\\" in raw_filename or Path(raw_filename).is_absolute():
            issues.append(
                EvidenceUploadIssue(
                    filename="<unsafe filename>",
                    code="path_traversal",
                    message="Upload filenames must be plain names without directory paths.",
                )
            )
            continue
        filename = raw_filename
        if not filename:
            issues.append(
                EvidenceUploadIssue(
                    filename="<unnamed upload>",
                    code="blank_filename",
                    message="The evidence file has no usable filename.",
                )
            )
            continue
        if not upload.content:
            issues.append(
                EvidenceUploadIssue(
                    filename=filename,
                    code="empty_upload",
                    message="The evidence upload is empty; nothing was inferred from it.",
                )
            )
            continue
        if len(upload.content) > max_bytes:
            issues.append(
                EvidenceUploadIssue(
                    filename=filename,
                    code="oversized_file",
                    message=(
                        f"This file is larger than the configured {max_bytes:,}-byte limit. "
                        "Use a smaller synthetic text-based file."
                    ),
                )
            )
            continue

        suffix = Path(filename).suffix.casefold()
        if suffix not in SUPPORTED_SOURCE_SUFFIXES:
            issues.append(
                EvidenceUploadIssue(
                    filename=filename,
                    code="unsupported_file_type",
                    message="Only text-based PDF, TXT, MD, and Markdown evidence is supported.",
                )
            )
            continue

        evidence_id = (upload.evidence_id or _stable_evidence_id(filename, upload.content)).strip()
        if not evidence_id.strip() or len(evidence_id) > 100:
            issues.append(
                EvidenceUploadIssue(
                    filename=filename,
                    code="malformed_evidence",
                    message="The evidence ID must contain between 1 and 100 characters.",
                )
            )
            continue
        if evidence_id in seen_ids:
            issues.append(
                EvidenceUploadIssue(
                    filename=filename,
                    code="duplicate_upload",
                    message="This evidence ID is already present in the upload batch.",
                )
            )
            continue
        seen_ids.add(evidence_id)

        parsed = _parse_upload(
            upload.content,
            filename=filename,
            extractor=extractor,
        )
        if parsed is None:
            issues.append(
                EvidenceUploadIssue(
                    filename=filename,
                    code="malformed_evidence",
                    message=(
                        "The file could not be read as valid synthetic evidence. "
                        "Check its encoding or PDF structure."
                    ),
                )
            )
            continue
        if parsed.status is IngestionStatus.UNSUPPORTED_SCANNED_PDF:
            issues.append(
                EvidenceUploadIssue(
                    filename=filename,
                    code="unsupported_scanned_pdf",
                    message=(
                        "This PDF has no extractable text. OCR and image-only PDFs are outside "
                        "the MVP; upload a text-based PDF or synthetic text file."
                    ),
                )
            )
            continue
        if parsed.status not in _ACCEPTED_STATUSES:
            issues.append(
                EvidenceUploadIssue(
                    filename=filename,
                    code="malformed_evidence",
                    message=(
                        "The file did not produce usable text. Nothing was inferred from it; "
                        "please correct the synthetic evidence and try again."
                    ),
                )
            )
            continue
        if len(parsed.text) > 100_000:
            issues.append(
                EvidenceUploadIssue(
                    filename=filename,
                    code="oversized_file",
                    message="Extracted evidence text exceeds the 100,000-character schema limit.",
                )
            )
            continue
        if not parsed.text.strip():
            issues.append(
                EvidenceUploadIssue(
                    filename=filename,
                    code="malformed_evidence",
                    message="The file produced no usable text; nothing was inferred from it.",
                )
            )
            continue
        accepted.append(
            ParsedEvidence(
                evidence_id=evidence_id,
                filename=parsed.filename,
                text=parsed.text,
                status=parsed.status,
                pages=parsed.pages,
                messages=parsed.messages,
            )
        )

    return EvidenceInspection(accepted=tuple(accepted), issues=tuple(issues))


def _stable_evidence_id(filename: str, content: bytes) -> str:
    digest = hashlib.sha256(filename.encode("utf-8") + b"\0" + content).hexdigest()
    return f"synthetic-evidence-{digest[:24]}"


def _parse_upload(
    content: bytes,
    *,
    filename: str,
    extractor: DocumentTextExtractor,
) -> ParsedEvidence | None:
    suffix = Path(filename).suffix.casefold()
    try:
        with TemporaryDirectory(prefix="aduanmy-upload-") as temporary_directory:
            path = Path(temporary_directory) / f"evidence{suffix}"
            path.write_bytes(content)
            parsed = extractor.parse(path)
    except Exception:
        return None

    text = "\n\n".join(page.text for page in parsed.pages if page.text.strip())
    return ParsedEvidence(
        evidence_id="",
        filename=filename,
        text=text,
        status=parsed.status,
        pages=parsed.pages,
        messages=parsed.messages,
    )
