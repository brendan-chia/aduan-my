"""Sanitized workflow event creation and logging."""

import logging

from aduan_my.workflow.state import EventStatus, WorkflowEvent

_LOGGER = logging.getLogger(__name__)


def workflow_event(node: str, status: EventStatus) -> WorkflowEvent:
    """Record only node identity and status, never evidence or generated text."""

    _LOGGER.info("workflow_event node=%s status=%s", node, status)
    return WorkflowEvent(node=node, status=status)
