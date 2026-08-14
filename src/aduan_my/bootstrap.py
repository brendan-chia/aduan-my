"""Composition roots for explicitly constructed application dependencies."""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from aduan_my.adapters.checkpointing.sqlite import open_sqlite_checkpointer
from aduan_my.adapters.ingestion import LocalDocumentParser
from aduan_my.adapters.ingestion.chunk_file import load_chunks_jsonl
from aduan_my.adapters.llm.fake import DeterministicFakeLanguageModel
from aduan_my.adapters.llm.ollama import OllamaLanguageModel
from aduan_my.adapters.retrieval import (
    BM25LexicalIndex,
    FastEmbedAdapter,
    QdrantLocalVectorIndex,
)
from aduan_my.adapters.retrieval.fastembed_embedder import (
    DEFAULT_EMBEDDING_DIMENSION,
    DEFAULT_MODEL_NAME,
)
from aduan_my.application.grounded_rag_models import GroundedRagConfig
from aduan_my.application.hybrid_retrieval import HybridRetriever
from aduan_my.application.ports.language_model import LanguageModelPort
from aduan_my.application.ports.retrieval import HybridRetrievalPort
from aduan_my.application.streamlit_facade import DemoFacade
from aduan_my.config import AppConfig
from aduan_my.domain.retrieval import (
    HybridRetrievalConfig,
    HybridRetrievalResult,
    RetrievalFilters,
    RetrievalMode,
)
from aduan_my.exceptions import AduanMYError, ConfigurationError
from aduan_my.workflow.graph import DisputeWorkflowGraph, build_dispute_workflow

DEFAULT_UI_CHUNKS_PATH = Path("var/retrieval/chunks.jsonl")
DEFAULT_UI_STORAGE_PATH = Path("var/retrieval/qdrant")
DEFAULT_UI_MODEL_CACHE_PATH = Path("var/retrieval/models")
DEFAULT_UI_COLLECTION_NAME = "aduanmy_official_guidance"


def build_language_model(config: AppConfig) -> LanguageModelPort:
    """Construct the configured LLM adapter without a service locator or singleton."""

    if config.language_model_provider == "fake":
        return DeterministicFakeLanguageModel(
            max_repair_attempts=config.language_model_repair_attempts
        )
    if config.language_model_provider != "ollama":
        raise ConfigurationError("ADUANMY_LANGUAGE_MODEL_PROVIDER must be fake or ollama")
    return OllamaLanguageModel(
        base_url=config.ollama_base_url,
        api_key=config.ollama_api_key,
        model_name=config.ollama_model,
        timeout_seconds=config.ollama_timeout_seconds,
        max_repair_attempts=config.language_model_repair_attempts,
    )


@contextmanager
def open_durable_workflow(
    *,
    config: AppConfig,
    retriever: HybridRetrievalPort,
    language_model: LanguageModelPort,
    rag_config: GroundedRagConfig | None = None,
) -> Iterator[DisputeWorkflowGraph]:
    """Compose a graph against the configured durable SQLite checkpoint file."""

    with open_sqlite_checkpointer(config.checkpoint_db_path) as checkpointer:
        yield build_dispute_workflow(
            retriever=retriever,
            language_model=language_model,
            checkpointer=checkpointer,
            rag_config=rag_config,
        )


class _EmptyHybridRetriever:
    """Safe fallback that lets the UI explain an unprepared local index."""

    def retrieve(
        self, query: str, mode: RetrievalMode = RetrievalMode.HYBRID
    ) -> tuple[HybridRetrievalResult, ...]:
        del query, mode
        return ()


@contextmanager
def open_streamlit_facade(*, config: AppConfig) -> Iterator[DemoFacade]:
    """Compose the local demo facade for one Streamlit render pass."""

    index: QdrantLocalVectorIndex | None = None
    language_model: LanguageModelPort | None = None
    retriever: HybridRetrievalPort = _EmptyHybridRetriever()
    retrieval_setup_message: str | None = None
    try:
        try:
            chunks = load_chunks_jsonl(DEFAULT_UI_CHUNKS_PATH)
            embedder = FastEmbedAdapter(
                model_name=DEFAULT_MODEL_NAME,
                cache_dir=DEFAULT_UI_MODEL_CACHE_PATH,
                expected_dimension=DEFAULT_EMBEDDING_DIMENSION,
                local_files_only=True,
            )
            index = QdrantLocalVectorIndex(
                storage_path=DEFAULT_UI_STORAGE_PATH,
                collection_name=DEFAULT_UI_COLLECTION_NAME,
            )
            retriever = HybridRetriever(
                embedder=embedder,
                vector_index=index,
                lexical_index=BM25LexicalIndex(chunks),
                config=HybridRetrievalConfig(),
                filters=RetrievalFilters(jurisdiction="Malaysia"),
            )
        except (AduanMYError, OSError, ValueError) as exc:
            if index is not None:
                index.close()
                index = None
            retrieval_setup_message = (
                "The local official-source index is not ready. The interface is still available, "
                "but retrieval will stop safely until the ingestion/index commands are run."
            )
            del exc

        language_model = build_language_model(config)
        with open_sqlite_checkpointer(config.checkpoint_db_path) as checkpointer:
            workflow = build_dispute_workflow(
                retriever=retriever,
                language_model=language_model,
                checkpointer=checkpointer,
            )
            yield DemoFacade(
                workflow=workflow,
                document_extractor=LocalDocumentParser(),
                max_evidence_bytes=config.max_evidence_bytes,
                retrieval_setup_message=retrieval_setup_message,
            )
    finally:
        if index is not None:
            index.close()
        if isinstance(language_model, OllamaLanguageModel):
            language_model.close()
