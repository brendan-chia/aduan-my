"""Strict evaluation input loading and deterministic report persistence."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from pydantic import ValidationError

from aduan_my.domain.retrieval_evaluation import (
    ModeEvaluation,
    QueryEvaluation,
    RegressionThresholds,
    RetrievalEvaluationDataset,
    RetrievalEvaluationReport,
)
from aduan_my.exceptions import EvaluationFileError


def load_evaluation_dataset(path: Path) -> tuple[RetrievalEvaluationDataset, str]:
    raw = _read_bytes(path)
    try:
        dataset = RetrievalEvaluationDataset.model_validate_json(raw)
    except ValidationError as exc:
        raise EvaluationFileError(f"invalid retrieval evaluation dataset: {exc}") from exc
    canonical = json.dumps(
        dataset.model_dump(mode="json"), sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return dataset, hashlib.sha256(canonical).hexdigest()


def load_regression_thresholds(path: Path) -> RegressionThresholds:
    raw = _read_bytes(path)
    try:
        return RegressionThresholds.model_validate_json(raw)
    except ValidationError as exc:
        raise EvaluationFileError(f"invalid retrieval thresholds: {exc}") from exc


def write_evaluation_reports(
    report: RetrievalEvaluationReport,
    *,
    json_path: Path,
    markdown_path: Path,
) -> None:
    json_text = report.model_dump_json(indent=2) + "\n"
    markdown_text = render_markdown_report(report)
    _write_text(json_path, json_text)
    _write_text(markdown_path, markdown_text)


def render_markdown_report(report: RetrievalEvaluationReport) -> str:
    lines = [
        "# AduanMY retrieval evaluation",
        "",
        f"Dataset: `{report.dataset_version}` (`{report.dataset_sha256}`)",
        "",
        "The figures below are computed from explicit document/chunk relevance judgments. ",
        "Unanswerable questions are excluded from Recall and MRR denominators but included ",
        "in zero-result rate.",
        "",
        "## Overall results",
        "",
        "| Mode | R@1 | R@3 | R@5 | MRR | Zero-result rate |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for mode in report.modes:
        metric = mode.overall
        lines.append(
            f"| {mode.mode.value} | {metric.recall_at_1:.3f} | "
            f"{metric.recall_at_3:.3f} | {metric.recall_at_5:.3f} | "
            f"{metric.mean_reciprocal_rank:.3f} | {metric.zero_result_rate:.3f} |"
        )
    lines.extend(["", "## Results by language", ""])
    for mode in report.modes:
        lines.extend(
            [
                f"### {mode.mode.value}",
                "",
                "| Language | R@1 | R@3 | R@5 | MRR | Zero-result rate |",
                "| --- | ---: | ---: | ---: | ---: | ---: |",
            ]
        )
        for group in mode.by_language:
            metric = group.metrics
            lines.append(
                f"| {group.language.value} | {metric.recall_at_1:.3f} | "
                f"{metric.recall_at_3:.3f} | {metric.recall_at_5:.3f} | "
                f"{metric.mean_reciprocal_rank:.3f} | {metric.zero_result_rate:.3f} |"
            )
        lines.append("")
    dense = _mode(report, "dense")
    hybrid = _mode(report, "hybrid")
    lines.extend(["## Hybrid comparison", ""])
    if (
        hybrid.overall.recall_at_1 < dense.overall.recall_at_1
        or hybrid.overall.mean_reciprocal_rank < dense.overall.mean_reciprocal_rank
    ):
        regressions = [
            query.item_id
            for query in hybrid.queries
            if query.is_answerable
            and _query(dense, query.item_id).first_relevant_rank
            and (
                query.first_relevant_rank is None
                or _rank_is_worse(query, _query(dense, query.item_id))
            )
        ]
        lines.append(
            "Hybrid is worse on at least one headline metric. Exact lexical matches promoted "
            "other chunks through RRF for: " + ", ".join(regressions or ["no single-query shift"])
        )
    else:
        lines.append(
            "Hybrid does not underperform dense-only on Recall@1 or MRR for this fixed dataset."
        )
    lines.extend(["", "## Regression thresholds", ""])
    for check in report.threshold_checks:
        status = "PASS" if check.passed else "FAIL"
        lines.append(
            f"- {status}: `{check.name}` = {check.actual:.3f} (minimum {check.minimum:.3f})"
        )
    lines.extend(
        [
            "",
            "Parameters were fixed before executing this evaluation: "
            f"dense candidates={report.config.dense_candidates}, lexical candidates="
            f"{report.config.lexical_candidates}, final top-k={report.config.final_top_k}, "
            f"RRF k={report.config.rrf_k}. No LLM judge is used.",
            "",
        ]
    )
    return "\n".join(lines)


def _rank_is_worse(hybrid: QueryEvaluation, dense: QueryEvaluation) -> bool:
    return (
        hybrid.first_relevant_rank is not None
        and dense.first_relevant_rank is not None
        and hybrid.first_relevant_rank > dense.first_relevant_rank
    )


def _mode(report: RetrievalEvaluationReport, name: str) -> ModeEvaluation:
    return next(mode for mode in report.modes if mode.mode.value == name)


def _query(mode: ModeEvaluation, item_id: str) -> QueryEvaluation:
    return next(query for query in mode.queries if query.item_id == item_id)


def _read_bytes(path: Path) -> bytes:
    try:
        return path.read_bytes()
    except OSError as exc:
        raise EvaluationFileError(f"could not read evaluation file: {path}") from exc


def _write_text(path: Path, content: str) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8", newline="\n")
    except OSError as exc:
        raise EvaluationFileError(f"could not write evaluation report: {path}") from exc
