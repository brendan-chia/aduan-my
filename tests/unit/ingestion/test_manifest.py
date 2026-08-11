"""Source-manifest validation and path confinement tests."""

import json
from pathlib import Path

import pytest

from aduan_my.adapters.ingestion.manifest import JsonSourceManifestLoader
from aduan_my.exceptions import ManifestError, SourcePathError


def _source(relative_path: str = "documents/source.txt") -> dict[str, object]:
    return {
        "source_key": "synthetic_source",
        "relative_path": relative_path,
        "source_title": "Synthetic Source",
        "official_url": "https://synthetic.example.gov.my/source",
        "jurisdiction": "Malaysia",
        "document_type": "educational_guidance",
        "effective_date": None,
        "retrieval_date": "2026-07-31",
        "source_version": "fixture-v1",
    }


def _write_manifest(path: Path, sources: list[dict[str, object]]) -> None:
    path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "corpus_version": "test-v1",
                "sources": sources,
            }
        ),
        encoding="utf-8",
    )


def test_manifest_loads_and_resolves_contained_source(tmp_path: Path) -> None:
    document_dir = tmp_path / "documents"
    document_dir.mkdir()
    source_path = document_dir / "source.txt"
    source_path.write_text("Synthetic content", encoding="utf-8")
    manifest_path = tmp_path / "sources.json"
    _write_manifest(manifest_path, [_source()])

    loader = JsonSourceManifestLoader()
    manifest = loader.load(manifest_path)
    assert manifest.sources[0].effective_date is None
    assert loader.resolve_source(manifest_path, manifest.sources[0]) == source_path.resolve()


@pytest.mark.parametrize(
    "content",
    [
        "{not-json",
        json.dumps({"schema_version": 1, "corpus_version": "test", "sources": [{}]}),
    ],
)
def test_malformed_manifest_is_rejected(tmp_path: Path, content: str) -> None:
    manifest_path = tmp_path / "sources.json"
    manifest_path.write_text(content, encoding="utf-8")
    with pytest.raises(ManifestError, match="manifest"):
        JsonSourceManifestLoader().load(manifest_path)


@pytest.mark.parametrize("relative_path", ["../outside.txt", "C:/outside.txt", "source.exe"])
def test_path_traversal_and_unsupported_types_are_rejected(
    tmp_path: Path, relative_path: str
) -> None:
    manifest_path = tmp_path / "sources.json"
    _write_manifest(manifest_path, [_source(relative_path)])
    with pytest.raises(ManifestError, match="validation failed"):
        JsonSourceManifestLoader().load(manifest_path)


def test_missing_source_is_reported(tmp_path: Path) -> None:
    manifest_path = tmp_path / "sources.json"
    _write_manifest(manifest_path, [_source()])
    loader = JsonSourceManifestLoader()
    manifest = loader.load(manifest_path)
    with pytest.raises(SourcePathError, match="missing"):
        loader.resolve_source(manifest_path, manifest.sources[0])


def test_duplicate_ingestion_entries_are_rejected(tmp_path: Path) -> None:
    duplicate = _source()
    manifest_path = tmp_path / "sources.json"
    _write_manifest(manifest_path, [duplicate, duplicate])
    with pytest.raises(ManifestError, match="duplicate"):
        JsonSourceManifestLoader().load(manifest_path)
