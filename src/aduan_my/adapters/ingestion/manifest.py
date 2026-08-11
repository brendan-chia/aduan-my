"""Version-controlled JSON source-manifest loading and path confinement."""

import json
from pathlib import Path

from pydantic import ValidationError

from aduan_my.domain.official_sources import SourceManifest, SourceManifestEntry
from aduan_my.exceptions import ManifestError, SourcePathError


class JsonSourceManifestLoader:
    """Load strict JSON metadata and resolve only manifest-contained files."""

    def load(self, manifest_path: Path) -> SourceManifest:
        if manifest_path.suffix.casefold() != ".json":
            raise ManifestError("source manifest must be a JSON file")
        try:
            raw_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            return SourceManifest.model_validate(raw_manifest)
        except OSError as exc:
            raise ManifestError(f"could not read source manifest: {manifest_path}") from exc
        except json.JSONDecodeError as exc:
            raise ManifestError(f"source manifest is malformed JSON at line {exc.lineno}") from exc
        except ValidationError as exc:
            raise ManifestError(f"source manifest validation failed: {exc}") from exc

    def resolve_source(self, manifest_path: Path, entry: SourceManifestEntry) -> Path:
        try:
            root = manifest_path.resolve(strict=True).parent
            candidate = (root / entry.relative_path).resolve(strict=True)
        except OSError as exc:
            raise SourcePathError(f"source file is missing: {entry.relative_path}") from exc
        if not candidate.is_relative_to(root):
            raise SourcePathError(f"source path escapes manifest directory: {entry.relative_path}")
        if not candidate.is_file():
            raise SourcePathError(f"source path is not a file: {entry.relative_path}")
        return candidate
