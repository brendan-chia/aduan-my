"""Durable SQLite stop/restart/resume tests using only deterministic fakes."""

import json
from pathlib import Path

import pytest
from tests.fakes.workflow import (
    StaticHybridRetriever,
    workflow_initial_state,
    workflow_retrieval_result,
)

from aduan_my.adapters.checkpointing.sqlite import (
    inspect_thread_checkpoints,
    open_sqlite_checkpointer,
)
from aduan_my.adapters.llm.fake import DeterministicFakeLanguageModel
from aduan_my.adapters.llm.prompting import LanguageModelTask
from aduan_my.main_cli import main
from aduan_my.workflow.graph import build_dispute_workflow
from aduan_my.workflow.runtime import WorkflowRunResult, resume_workflow, start_workflow
from aduan_my.workflow.state import JsonValue, validate_workflow_state

pytestmark = pytest.mark.integration


def interrupt_payload(result: WorkflowRunResult) -> dict[str, JsonValue]:
    """Narrow one JSON interrupt value for readable assertions."""

    payload = result.interrupts[0]
    assert isinstance(payload, dict)
    return payload


def test_case_survives_restart_then_approval_packages_exactly_once(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    database = tmp_path / "restart-resume.sqlite3"
    thread_id = "thread-restart-001"
    initial = validate_workflow_state(
        {**workflow_initial_state(), "evidence": [], "confirmed_facts": []}
    )
    assert initial["case_id"] != thread_id

    first_model = DeterministicFakeLanguageModel()
    with open_sqlite_checkpointer(database) as saver:
        first_graph = build_dispute_workflow(
            retriever=StaticHybridRetriever((workflow_retrieval_result(),)),
            language_model=first_model,
            checkpointer=saver,
        )
        missing = start_workflow(first_graph, initial, thread_id=thread_id)
        assert missing.state["outcome"] == "NEEDS_EVIDENCE"
        assert missing.next_nodes == ("await_missing_evidence",)
        assert interrupt_payload(missing)["interrupt_type"] == "missing_evidence"
        assert first_model.call_count(LanguageModelTask.EXTRACT_DISPUTE_FACTS) == 0

    evidence_resume: JsonValue = {
        "evidence": [
            {
                "evidence_id": "synthetic-resumed-evidence-1",
                "text": "Synthetic order is still undelivered.",
            }
        ],
        "confirmed_facts": [
            {
                "name": "delivery_status",
                "value": "Synthetic order is still undelivered.",
                "evidence_ids": ["synthetic-resumed-evidence-1"],
            }
        ],
    }
    second_model = DeterministicFakeLanguageModel()
    with open_sqlite_checkpointer(database) as saver:
        second_graph = build_dispute_workflow(
            retriever=StaticHybridRetriever((workflow_retrieval_result(),)),
            language_model=second_model,
            checkpointer=saver,
        )
        approval = resume_workflow(
            second_graph,
            thread_id=thread_id,
            resume_payload=evidence_resume,
        )
        assert approval.state["outcome"] == "USER_APPROVAL_REQUIRED"
        assert approval.next_nodes == ("await_user_approval",)
        assert interrupt_payload(approval)["interrupt_type"] == "final_user_approval"
        assert second_model.call_count(LanguageModelTask.EXTRACT_DISPUTE_FACTS) == 1
        assert second_model.call_count(LanguageModelTask.DRAFT_CITED_COMPLAINT) == 1

    approval_resume: JsonValue = {"decision": "approve"}
    third_model = DeterministicFakeLanguageModel()
    with open_sqlite_checkpointer(database) as saver:
        third_retriever = StaticHybridRetriever((workflow_retrieval_result(),))
        third_graph = build_dispute_workflow(
            retriever=third_retriever,
            language_model=third_model,
            checkpointer=saver,
        )
        packaged = resume_workflow(
            third_graph,
            thread_id=thread_id,
            resume_payload=approval_resume,
        )
        assert packaged.completed is True
        assert packaged.state["outcome"] == "COMPLAINT_PACKAGE_READY"
        package = packaged.state["complaint_package"]
        assert package is not None
        assert package["submission_status"] == "not_submitted"
        assert third_retriever.calls == []
        assert third_model.call_count(LanguageModelTask.EXTRACT_DISPUTE_FACTS) == 0
        assert third_model.call_count(LanguageModelTask.DRAFT_CITED_COMPLAINT) == 0

    fourth_model = DeterministicFakeLanguageModel()
    with open_sqlite_checkpointer(database) as saver:
        fourth_graph = build_dispute_workflow(
            retriever=StaticHybridRetriever((workflow_retrieval_result(),)),
            language_model=fourth_model,
            checkpointer=saver,
        )
        duplicate = resume_workflow(
            fourth_graph,
            thread_id=thread_id,
            resume_payload=approval_resume,
        )
        assert duplicate.state["complaint_package"] == package
        assert [event["node"] for event in duplicate.state["events"]].count(
            "prepare_complaint_package"
        ) == 1
        assert fourth_model.call_count(LanguageModelTask.DRAFT_CITED_COMPLAINT) == 0
        summaries = inspect_thread_checkpoints(saver, thread_id=thread_id, limit=100)
        assert any(item["outcome"] == "NEEDS_EVIDENCE" for item in summaries)
        assert any(item["outcome"] == "USER_APPROVAL_REQUIRED" for item in summaries)
        assert summaries[0]["outcome"] == "COMPLAINT_PACKAGE_READY"
        assert "Synthetic order is still undelivered" not in str(summaries)

    monkeypatch.setenv("ADUANMY_CHECKPOINT_DB_PATH", str(database))
    assert main(["inspect-checkpoints", "--thread-id", thread_id, "--limit", "5"]) == 0
    inspected = json.loads(capsys.readouterr().out)
    assert inspected[0]["outcome"] == "COMPLAINT_PACKAGE_READY"
    assert "Synthetic order is still undelivered" not in str(inspected)


def test_rejection_after_restart_is_terminal_and_never_packages(tmp_path: Path) -> None:
    database = tmp_path / "rejection.sqlite3"
    thread_id = "thread-rejection-001"

    with open_sqlite_checkpointer(database) as saver:
        graph = build_dispute_workflow(
            retriever=StaticHybridRetriever((workflow_retrieval_result(),)),
            language_model=DeterministicFakeLanguageModel(),
            checkpointer=saver,
        )
        approval = start_workflow(graph, workflow_initial_state(), thread_id=thread_id)
        assert approval.state["outcome"] == "USER_APPROVAL_REQUIRED"

    resumed_model = DeterministicFakeLanguageModel()
    with open_sqlite_checkpointer(database) as saver:
        restarted_graph = build_dispute_workflow(
            retriever=StaticHybridRetriever((workflow_retrieval_result(),)),
            language_model=resumed_model,
            checkpointer=saver,
        )
        rejected = resume_workflow(
            restarted_graph,
            thread_id=thread_id,
            resume_payload={"decision": "reject"},
        )
        assert rejected.completed is True
        assert rejected.state["outcome"] == "USER_REJECTED"
        assert rejected.state["complaint_package"] is None
        assert resumed_model.call_count(LanguageModelTask.DRAFT_CITED_COMPLAINT) == 0


def test_invalid_resume_payload_reinterrupts_without_model_calls(tmp_path: Path) -> None:
    database = tmp_path / "invalid-resume.sqlite3"
    thread_id = "thread-invalid-001"
    initial = validate_workflow_state(
        {**workflow_initial_state(), "evidence": [], "confirmed_facts": []}
    )
    model = DeterministicFakeLanguageModel()

    with open_sqlite_checkpointer(database) as saver:
        graph = build_dispute_workflow(
            retriever=StaticHybridRetriever((workflow_retrieval_result(),)),
            language_model=model,
            checkpointer=saver,
        )
        start_workflow(graph, initial, thread_id=thread_id)
        invalid = resume_workflow(graph, thread_id=thread_id, resume_payload={"evidence": []})

        assert invalid.interrupted is True
        assert invalid.state["resume_error"] == "invalid_evidence_resume_payload"
        assert invalid.next_nodes == ("await_missing_evidence",)
        assert model.call_count(LanguageModelTask.EXTRACT_DISPUTE_FACTS) == 0
