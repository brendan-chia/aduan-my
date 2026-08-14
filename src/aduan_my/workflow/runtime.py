"""Thread-scoped invocation helpers for durable interrupt/resume workflows."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import cast

from langchain_core.runnables import RunnableConfig
from langgraph.types import Command
from pydantic import TypeAdapter

from aduan_my.exceptions import WorkflowResumeError
from aduan_my.workflow.graph import DisputeWorkflowGraph
from aduan_my.workflow.resume import resume_payload_fingerprint
from aduan_my.workflow.state import DisputeWorkflowState, JsonValue, validate_workflow_state

_JSON_VALUE_ADAPTER: TypeAdapter[JsonValue] = TypeAdapter(JsonValue)
_LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class WorkflowRunResult:
    """Latest persisted state plus content-safe interrupt diagnostics."""

    state: DisputeWorkflowState
    next_nodes: tuple[str, ...]
    interrupts: tuple[JsonValue, ...]

    @property
    def interrupted(self) -> bool:
        return bool(self.interrupts)

    @property
    def completed(self) -> bool:
        return not self.next_nodes


def thread_config(thread_id: str) -> RunnableConfig:
    """Build LangGraph config while keeping thread identity outside case state."""

    normalized = thread_id.strip()
    if not normalized or len(normalized) > 200:
        raise WorkflowResumeError("thread_id must contain between 1 and 200 characters")
    return {"configurable": {"thread_id": normalized}}


def _snapshot_result(graph: DisputeWorkflowGraph, config: RunnableConfig) -> WorkflowRunResult:
    snapshot = graph.get_state(config)
    values = validate_workflow_state(snapshot.values)
    interrupt_values = tuple(
        _JSON_VALUE_ADAPTER.validate_python(item.value) for item in snapshot.interrupts
    )
    return WorkflowRunResult(
        state=values,
        next_nodes=tuple(snapshot.next),
        interrupts=interrupt_values,
    )


def start_workflow(
    graph: DisputeWorkflowGraph,
    state: DisputeWorkflowState,
    *,
    thread_id: str,
) -> WorkflowRunResult:
    """Start a new durable thread and return its latest checkpoint."""

    config = thread_config(thread_id)
    current = graph.get_state(config)
    if current.values:
        result = _snapshot_result(graph, config)
        _LOGGER.info("workflow_start_reused outcome=%s", result.state["outcome"])
        return result
    graph.invoke(state, config=config)
    result = _snapshot_result(graph, config)
    _LOGGER.info("workflow_started outcome=%s", result.state["outcome"])
    return result


def inspect_workflow(
    graph: DisputeWorkflowGraph,
    *,
    thread_id: str,
) -> WorkflowRunResult:
    """Load one persisted thread without invoking or mutating the workflow."""

    config = thread_config(thread_id)
    current = graph.get_state(config)
    if not current.values:
        raise WorkflowResumeError("no checkpoint exists for thread_id")
    return _snapshot_result(graph, config)


def resume_workflow(
    graph: DisputeWorkflowGraph,
    *,
    thread_id: str,
    resume_payload: JsonValue,
) -> WorkflowRunResult:
    """Resume one interrupt, treating commands after completion as safe no-ops."""

    config = thread_config(thread_id)
    current = graph.get_state(config)
    if not current.values:
        raise WorkflowResumeError("no checkpoint exists for thread_id")
    if not current.next:
        result = _snapshot_result(graph, config)
        _LOGGER.info("workflow_duplicate_resume_ignored outcome=%s", result.state["outcome"])
        return result
    if not current.interrupts:
        raise WorkflowResumeError("thread is not waiting for human input")
    validated_payload = _JSON_VALUE_ADAPTER.validate_python(resume_payload)
    fingerprint = resume_payload_fingerprint(validated_payload)
    current_state = validate_workflow_state(current.values)
    if fingerprint in current_state["processed_resume_fingerprints"]:
        result = _snapshot_result(graph, config)
        _LOGGER.info("workflow_duplicate_resume_ignored outcome=%s", result.state["outcome"])
        return result
    graph.invoke(cast(Command[object], Command(resume=validated_payload)), config=config)
    result = _snapshot_result(graph, config)
    _LOGGER.info("workflow_resumed outcome=%s", result.state["outcome"])
    return result
