"""Unified AduanMY command-line entry point."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from tempfile import TemporaryDirectory

from aduan_my.adapters.checkpointing.sqlite import (
    inspect_thread_checkpoints,
    open_sqlite_checkpointer,
)
from aduan_my.adapters.evaluation_files import (
    load_evaluation_dataset,
    load_regression_thresholds,
    write_evaluation_reports,
)
from aduan_my.adapters.ingestion.chunk_file import load_chunks_jsonl
from aduan_my.adapters.llm.fake import DeterministicFakeLanguageModel
from aduan_my.adapters.retrieval import (
    BM25LexicalIndex,
    FastEmbedAdapter,
    QdrantLocalVectorIndex,
)
from aduan_my.adapters.retrieval.fastembed_embedder import (
    DEFAULT_EMBEDDING_DIMENSION,
    DEFAULT_MODEL_NAME,
)
from aduan_my.application.evaluate_retrieval import evaluate_retrieval
from aduan_my.application.hybrid_retrieval import HybridRetriever
from aduan_my.application.index_guidance import index_guidance_chunks
from aduan_my.config import load_config
from aduan_my.demo_scenarios import (
    SyntheticScenarioRetriever,
    all_synthetic_scenarios,
)
from aduan_my.domain.retrieval import HybridRetrievalConfig, RetrievalFilters
from aduan_my.exceptions import AduanMYError
from aduan_my.index_cli import (
    DEFAULT_COLLECTION_NAME,
    DEFAULT_MODEL_CACHE_PATH,
    DEFAULT_STORAGE_PATH,
)
from aduan_my.workflow.graph import build_dispute_workflow
from aduan_my.workflow.path_coverage import (
    build_graph_path_coverage,
    write_graph_path_coverage,
)
from aduan_my.workflow.runtime import resume_workflow, start_workflow

DEFAULT_CHUNKS_PATH = Path("var/retrieval/chunks.jsonl")
DEFAULT_DATASET_PATH = Path("data/evaluation/retrieval_questions.json")
DEFAULT_THRESHOLDS_PATH = Path("data/evaluation/retrieval_thresholds.json")
DEFAULT_JSON_REPORT_PATH = Path("reports/retrieval_evaluation.json")
DEFAULT_MARKDOWN_REPORT_PATH = Path("reports/retrieval_evaluation.md")
DEFAULT_GRAPH_JSON_REPORT_PATH = Path("reports/graph_path_coverage.json")
DEFAULT_GRAPH_MARKDOWN_REPORT_PATH = Path("reports/graph_path_coverage.md")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="aduanmy")
    commands = parser.add_subparsers(dest="command", required=True)
    evaluate = commands.add_parser(
        "evaluate-retrieval",
        help="evaluate dense, lexical, and hybrid retrieval without an LLM judge",
    )
    evaluate.add_argument("--chunks", type=Path, default=DEFAULT_CHUNKS_PATH)
    evaluate.add_argument("--dataset", type=Path, default=DEFAULT_DATASET_PATH)
    evaluate.add_argument("--thresholds", type=Path, default=DEFAULT_THRESHOLDS_PATH)
    evaluate.add_argument("--json-report", type=Path, default=DEFAULT_JSON_REPORT_PATH)
    evaluate.add_argument("--markdown-report", type=Path, default=DEFAULT_MARKDOWN_REPORT_PATH)
    evaluate.add_argument("--storage", type=Path, default=DEFAULT_STORAGE_PATH)
    evaluate.add_argument("--model-cache", type=Path, default=DEFAULT_MODEL_CACHE_PATH)
    evaluate.add_argument("--collection", default=DEFAULT_COLLECTION_NAME)
    evaluate.add_argument("--model", default=DEFAULT_MODEL_NAME)
    evaluate.add_argument("--dimension", type=int, default=DEFAULT_EMBEDDING_DIMENSION)
    evaluate.add_argument("--dense-candidates", type=int, default=20)
    evaluate.add_argument("--lexical-candidates", type=int, default=20)
    evaluate.add_argument("--top-k", type=int, default=5)
    evaluate.add_argument("--rrf-k", type=int, default=60)
    evaluate.add_argument("--local-files-only", action="store_true")
    inspect = commands.add_parser(
        "inspect-checkpoints",
        help="show content-free checkpoint metadata for one LangGraph thread",
    )
    inspect.add_argument("--thread-id", required=True)
    inspect.add_argument("--limit", type=int, default=20)
    commands.add_parser(
        "demo",
        help="run the three clean-start synthetic scenarios with fake adapters",
    )
    coverage = commands.add_parser(
        "graph-coverage",
        help="write deterministic compiled-graph route coverage reports",
    )
    coverage.add_argument("--json-report", type=Path, default=DEFAULT_GRAPH_JSON_REPORT_PATH)
    coverage.add_argument(
        "--markdown-report", type=Path, default=DEFAULT_GRAPH_MARKDOWN_REPORT_PATH
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run a selected AduanMY maintenance command."""

    arguments = _parser().parse_args(argv)
    if arguments.command == "evaluate-retrieval":
        return _evaluate(arguments)
    if arguments.command == "inspect-checkpoints":
        return _inspect_checkpoints(arguments)
    if arguments.command == "demo":
        return _demo()
    if arguments.command == "graph-coverage":
        return _graph_coverage(arguments)
    raise AssertionError("argparse accepted an unknown command")


def _evaluate(arguments: argparse.Namespace) -> int:
    index: QdrantLocalVectorIndex | None = None
    try:
        chunks = load_chunks_jsonl(arguments.chunks)
        dataset, dataset_hash = load_evaluation_dataset(arguments.dataset)
        thresholds = load_regression_thresholds(arguments.thresholds)
        config = HybridRetrievalConfig(
            dense_candidates=arguments.dense_candidates,
            lexical_candidates=arguments.lexical_candidates,
            final_top_k=arguments.top_k,
            rrf_k=arguments.rrf_k,
        )
        embedder = FastEmbedAdapter(
            model_name=arguments.model,
            cache_dir=arguments.model_cache,
            expected_dimension=arguments.dimension,
            local_files_only=arguments.local_files_only,
        )
        index = QdrantLocalVectorIndex(
            storage_path=arguments.storage,
            collection_name=arguments.collection,
        )
        index_guidance_chunks(chunks, embedder=embedder, index=index)
        retriever = HybridRetriever(
            embedder=embedder,
            vector_index=index,
            lexical_index=BM25LexicalIndex(chunks),
            config=config,
            filters=RetrievalFilters(),
        )
        report = evaluate_retrieval(
            dataset,
            dataset_sha256=dataset_hash,
            retriever=retriever,
            config=config,
            thresholds=thresholds,
        )
        write_evaluation_reports(
            report,
            json_path=arguments.json_report,
            markdown_path=arguments.markdown_report,
        )
    except (AduanMYError, ValueError) as exc:
        print(f"Retrieval evaluation failed: {exc}", file=sys.stderr)
        return 2
    finally:
        if index is not None:
            index.close()
    print(report.model_dump_json(indent=2))
    return 0 if report.regression_passed else 1


def _inspect_checkpoints(arguments: argparse.Namespace) -> int:
    if arguments.limit <= 0:
        print("Checkpoint inspection failed: --limit must be greater than zero", file=sys.stderr)
        return 2
    try:
        config = load_config()
        with open_sqlite_checkpointer(config.checkpoint_db_path) as checkpointer:
            checkpoints = inspect_thread_checkpoints(
                checkpointer,
                thread_id=arguments.thread_id,
                limit=arguments.limit,
            )
    except (AduanMYError, OSError, ValueError) as exc:
        print(f"Checkpoint inspection failed: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(checkpoints, ensure_ascii=False, indent=2))
    return 0


def _demo() -> int:
    """Run a fresh fake-only demonstration without retaining a checkpoint file."""

    final_outcomes: list[tuple[str, str, str]] = []
    with TemporaryDirectory(prefix="aduanmy-demo-") as temporary_directory:
        checkpoint_path = Path(temporary_directory) / "demo.sqlite3"
        with open_sqlite_checkpointer(checkpoint_path) as checkpointer:
            graph = build_dispute_workflow(
                retriever=SyntheticScenarioRetriever(),
                language_model=DeterministicFakeLanguageModel(),
                checkpointer=checkpointer,
            )
            for scenario in all_synthetic_scenarios():
                thread_id = f"demo-{scenario.scenario_id}"
                started = start_workflow(graph, scenario.initial_state(), thread_id=thread_id)
                if started.state["outcome"] != scenario.expected_initial_outcome:
                    raise RuntimeError(
                        f"{scenario.scenario_id} started at {started.state['outcome']}"
                    )
                final = started
                if scenario.scenario_id == "refused-refund-success":
                    final = resume_workflow(
                        graph,
                        thread_id=thread_id,
                        resume_payload={"decision": "approve"},
                    )
                elif scenario.scenario_id == "non-delivery-resume":
                    final = resume_workflow(
                        graph,
                        thread_id=thread_id,
                        resume_payload={
                            "evidence": [
                                {
                                    "evidence_id": "synthetic-non-delivery-status-001",
                                    "text": "Synthetic carrier status: not delivered.",
                                }
                            ],
                            "confirmed_facts": [
                                {
                                    "name": "delivery_status",
                                    "value": "not delivered",
                                    "evidence_ids": ["synthetic-non-delivery-status-001"],
                                }
                            ],
                        },
                    )
                    if final.state["outcome"] != "USER_APPROVAL_REQUIRED":
                        raise RuntimeError(
                            f"{scenario.scenario_id} did not reach approval: "
                            f"{final.state['outcome']}"
                        )
                    final = resume_workflow(
                        graph,
                        thread_id=thread_id,
                        resume_payload={"decision": "approve"},
                    )
                final_outcomes.append(
                    (scenario.scenario_id, started.state["outcome"], final.state["outcome"])
                )

    for scenario_id, initial, final_outcome in final_outcomes:
        print(f"PASS {scenario_id}: initial={initial}; final={final_outcome}")
    print("PASS clean-start synthetic demo: fake model, temporary SQLite, no submission")
    return 0


def _graph_coverage(arguments: argparse.Namespace) -> int:
    """Compile the graph with fake dependencies and write edge coverage artifacts."""

    try:
        with (
            TemporaryDirectory(prefix="aduanmy-graph-coverage-") as temporary_directory,
            open_sqlite_checkpointer(Path(temporary_directory) / "coverage.sqlite3") as saver,
        ):
            graph = build_dispute_workflow(
                retriever=SyntheticScenarioRetriever(),
                language_model=DeterministicFakeLanguageModel(),
                checkpointer=saver,
            )
            report = build_graph_path_coverage(graph)
        write_graph_path_coverage(
            report,
            json_path=arguments.json_report,
            markdown_path=arguments.markdown_report,
        )
    except (AduanMYError, OSError, ValueError) as exc:
        print(f"Graph coverage failed: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["all_declared_edges_covered"] is True else 1
