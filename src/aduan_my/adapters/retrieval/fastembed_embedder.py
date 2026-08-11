"""FastEmbed implementation of the application-owned embedding port."""

from collections.abc import Sequence
from pathlib import Path
from typing import Any

from fastembed import TextEmbedding

from aduan_my.exceptions import EmbeddingDimensionMismatchError, EmbeddingError

DEFAULT_MODEL_NAME = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
DEFAULT_EMBEDDING_DIMENSION = 384


class FastEmbedAdapter:
    """Generate local multilingual passage/query vectors without leaking NumPy values."""

    def __init__(
        self,
        *,
        model_name: str = DEFAULT_MODEL_NAME,
        cache_dir: Path,
        expected_dimension: int = DEFAULT_EMBEDDING_DIMENSION,
        local_files_only: bool = False,
    ) -> None:
        supported = self._supported_model(model_name)
        actual_dimension = int(supported["dim"])
        if actual_dimension != expected_dimension:
            raise EmbeddingDimensionMismatchError(
                f"configured embedding dimension {expected_dimension} does not match "
                f"model dimension {actual_dimension}"
            )
        self._model_name = model_name
        self._dimension = expected_dimension
        self._model = TextEmbedding(
            model_name=model_name,
            cache_dir=str(cache_dir),
            lazy_load=True,
            local_files_only=local_files_only,
        )

    @staticmethod
    def _supported_model(model_name: str) -> dict[str, Any]:
        for model in TextEmbedding.list_supported_models():
            if model.get("model") == model_name:
                return model
        raise EmbeddingError(f"FastEmbed does not support configured model: {model_name}")

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def dimension(self) -> int:
        return self._dimension

    def embed_documents(self, texts: Sequence[str]) -> tuple[tuple[float, ...], ...]:
        if any(not text.strip() for text in texts):
            raise EmbeddingError("documents for embedding must not be blank")
        try:
            embeddings = self._model.passage_embed(list(texts))
            return tuple(tuple(float(value) for value in embedding) for embedding in embeddings)
        except Exception as exc:
            raise EmbeddingError("FastEmbed failed to embed source chunks") from exc

    def embed_query(self, text: str) -> tuple[float, ...]:
        if not text.strip():
            raise EmbeddingError("query for embedding must not be blank")
        try:
            embedding = next(iter(self._model.query_embed(text)))
            return tuple(float(value) for value in embedding)
        except Exception as exc:
            raise EmbeddingError("FastEmbed failed to embed the query") from exc
