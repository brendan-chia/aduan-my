"""Primitive state construction and JSON round-trip tests."""

import json

import pytest
from pydantic import ValidationError
from tests.fakes.workflow import workflow_initial_state

from aduan_my.workflow.state import (
    validate_workflow_state,
    workflow_state_from_json,
    workflow_state_to_json,
)


def test_workflow_state_round_trips_through_json() -> None:
    state = workflow_initial_state()

    payload = workflow_state_to_json(state)
    restored = workflow_state_from_json(payload)

    assert restored == state
    decoded = json.loads(payload)
    assert decoded["case_id"] == "SYNTH-WORKFLOW-001"
    assert decoded["draft"] is None
    assert decoded["evidence_graph_summary"]["node_count"] == 0


def test_workflow_state_rejects_arbitrary_python_objects() -> None:
    invalid: dict[str, object] = dict(workflow_initial_state())
    invalid["draft"] = {"provider_client": object()}

    with pytest.raises(ValidationError):
        validate_workflow_state(invalid)
