"""Composition root for explicitly constructed application dependencies."""

from collections.abc import Iterator
from contextlib import contextmanager

from aduan_my.adapters.checkpointing.sqlite import open_sqlite_checkpointer
from aduan_my.adapters.llm.fake import DeterministicFakeLanguageModel
from aduan_my.adapters.llm.gemini import GeminiLanguageModel
from aduan_my.application.grounded_rag_models import GroundedRagConfig
from aduan_my.application.ports.language_model import LanguageModelPort
from aduan_my.application.ports.retrieval import HybridRetrievalPort
from aduan_my.config import AppConfig
from aduan_my.exceptions import ConfigurationError
from aduan_my.workflow.graph import DisputeWorkflowGraph, build_dispute_workflow


def build_language_model(config: AppConfig) -> LanguageModelPort:
    """Construct the configured LLM adapter without a service locator or singleton."""

    if config.language_model_provider == "fake":
        return DeterministicFakeLanguageModel(
            max_repair_attempts=config.language_model_repair_attempts
        )
    if config.gemini_api_key is None:
        raise ConfigurationError(
            "GEMINI_API_KEY is required when ADUANMY_LANGUAGE_MODEL_PROVIDER=gemini"
        )
    return GeminiLanguageModel(
        api_key=config.gemini_api_key,
        model_name=config.gemini_model,
        timeout_seconds=config.gemini_timeout_seconds,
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
