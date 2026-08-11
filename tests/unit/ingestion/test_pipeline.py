"""End-to-end deterministic ingestion tests over synthetic local fixtures."""

import json
from pathlib import Path

from aduan_my.adapters.ingestion import JsonSourceManifestLoader, LocalDocumentParser
from aduan_my.adapters.ingestion.reporting import write_chunks_jsonl
from aduan_my.application.ingest_sources import ingest_official_sources
from aduan_my.cli import main
from aduan_my.domain.official_sources import IngestionResult, IngestionStatus
from aduan_my.domain.source_chunking import ChunkingConfig


def _write_source_manifest(root: Path, text: str) -> Path:
    documents = root / "documents"
    documents.mkdir()
    (documents / "source.md").write_text(text, encoding="utf-8")
    manifest = {
        "schema_version": 1,
        "corpus_version": "test-corpus-v1",
        "sources": [
            {
                "source_key": "synthetic_source",
                "relative_path": "documents/source.md",
                "source_title": "Synthetic Official-Style Fixture",
                "official_url": "https://synthetic.example.gov.my/source",
                "jurisdiction": "Malaysia",
                "document_type": "educational_guidance",
                "effective_date": "2026-01-15",
                "retrieval_date": "2026-07-31",
                "source_version": "fixture-v1",
            }
        ],
    }
    manifest_path = root / "sources.json"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    return manifest_path


def _run(manifest_path: Path) -> IngestionResult:
    return ingest_official_sources(
        manifest_path,
        loader=JsonSourceManifestLoader(),
        parser=LocalDocumentParser(),
        chunking=ChunkingConfig(max_words=8, overlap_words=2),
    )


def test_metadata_is_preserved_and_second_run_is_identical(tmp_path: Path) -> None:
    manifest_path = _write_source_manifest(
        tmp_path,
        "# Records\none two three four five six seven eight nine ten eleven\n"
        "# Review\nalpha beta gamma delta",
    )
    first = _run(manifest_path)
    second = _run(manifest_path)

    assert first.model_dump_json() == second.model_dump_json()
    assert first.documents[0].status is IngestionStatus.SUCCESS
    assert [chunk.ordinal for chunk in first.chunks] == list(range(len(first.chunks)))
    assert len({chunk.chunk_id for chunk in first.chunks}) == len(first.chunks)
    chunk = first.chunks[0]
    assert chunk.source_title == "Synthetic Official-Style Fixture"
    assert str(chunk.official_url) == "https://synthetic.example.gov.my/source"
    assert chunk.jurisdiction == "Malaysia"
    assert chunk.document_type == "educational_guidance"
    assert chunk.effective_date is not None
    assert chunk.retrieval_date.isoformat() == "2026-07-31"
    assert chunk.page_number is None
    assert chunk.section_heading == "Records"
    assert len(chunk.content_sha256) == 64


def test_changed_source_content_changes_hashes_and_ids(tmp_path: Path) -> None:
    manifest_path = _write_source_manifest(tmp_path, "# Records\noriginal synthetic words")
    first = _run(manifest_path)
    source_path = tmp_path / "documents" / "source.md"
    source_path.write_text("# Records\nchanged synthetic words", encoding="utf-8")
    changed = _run(manifest_path)

    assert first.documents[0].document_content_sha256 != (
        changed.documents[0].document_content_sha256
    )
    assert first.chunks[0].content_sha256 != changed.chunks[0].content_sha256
    assert first.chunks[0].document_id != changed.chunks[0].document_id
    assert first.chunks[0].chunk_id != changed.chunks[0].chunk_id


def test_jsonl_output_is_deterministic_and_contains_required_metadata(tmp_path: Path) -> None:
    manifest_path = _write_source_manifest(tmp_path, "# Records\none two three four five")
    result = _run(manifest_path)
    first_output = tmp_path / "first.jsonl"
    second_output = tmp_path / "second.jsonl"
    write_chunks_jsonl(result, first_output)
    write_chunks_jsonl(result, second_output)
    assert first_output.read_bytes() == second_output.read_bytes()

    record = json.loads(first_output.read_text(encoding="utf-8").splitlines()[0])
    required = {
        "chunk_id",
        "document_id",
        "source_title",
        "official_url",
        "jurisdiction",
        "document_type",
        "effective_date",
        "retrieval_date",
        "page_number",
        "section_heading",
        "content_sha256",
        "text",
    }
    assert required <= record.keys()


def test_cli_writes_jsonl_chunks(tmp_path: Path) -> None:
    manifest_path = _write_source_manifest(tmp_path, "# Records\none two three four five")
    output = tmp_path / "chunks.jsonl"
    exit_code = main(
        [
            "--manifest",
            str(manifest_path),
            "--output",
            str(output),
            "--max-words",
            "4",
            "--overlap-words",
            "1",
        ]
    )
    assert exit_code == 0
    assert len(output.read_text(encoding="utf-8").splitlines()) == 2
