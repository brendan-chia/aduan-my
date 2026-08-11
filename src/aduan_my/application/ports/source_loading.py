"""Ports for reviewed manifest and local document loading."""

from pathlib import Path
from typing import Protocol

from aduan_my.domain.official_sources import ParsedDocument, SourceManifest, SourceManifestEntry


class OfficialSourceLoader(Protocol):
    def load(self, manifest_path: Path) -> SourceManifest:
        """Load and validate a reviewed source manifest."""

    def resolve_source(self, manifest_path: Path, entry: SourceManifestEntry) -> Path:
        """Resolve a source path while enforcing the manifest directory boundary."""


class DocumentTextExtractor(Protocol):
    def parse(self, source_path: Path) -> ParsedDocument:
        """Extract page-aware text or return an explicit controlled status."""
