"""Official LangGraph SQLite checkpointer construction and safe inspection."""

from __future__ import annotations

import logging
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver

from aduan_my.workflow.runtime import thread_config

_LOGGER = logging.getLogger(__name__)


class CheckpointSummary(TypedDict):
    """Content-free checkpoint metadata suitable for learning/debugging output."""

    checkpoint_id: str
    timestamp: str
    step: int | None
    source: str | None
    outcome: str | None
    event_node: str | None
    event_status: str | None


@contextmanager
def open_sqlite_checkpointer(path: Path) -> Iterator[SqliteSaver]:
    """Open and initialize a file-backed saver, closing it after graph use."""

    resolved = path.resolve()
    resolved.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(resolved, check_same_thread=False)
    saver = SqliteSaver(connection)
    saver.setup()
    _LOGGER.info("checkpoint_store_opened")
    try:
        yield saver
    finally:
        connection.close()
        _LOGGER.info("checkpoint_store_closed")


def inspect_thread_checkpoints(
    saver: SqliteSaver,
    *,
    thread_id: str,
    limit: int = 20,
) -> list[CheckpointSummary]:
    """Return newest-first checkpoint/status metadata without workflow contents."""

    summaries: list[CheckpointSummary] = []
    for item in saver.list(thread_config(thread_id), limit=limit):
        checkpoint = item.checkpoint
        values = checkpoint.get("channel_values", {})
        outcome_value = values.get("outcome") if isinstance(values, dict) else None
        events_value = values.get("events") if isinstance(values, dict) else None
        last_event = events_value[-1] if isinstance(events_value, list) and events_value else None
        event_node = last_event.get("node") if isinstance(last_event, dict) else None
        event_status = last_event.get("status") if isinstance(last_event, dict) else None
        step_value = item.metadata.get("step")
        source_value = item.metadata.get("source")
        summaries.append(
            CheckpointSummary(
                checkpoint_id=str(checkpoint["id"]),
                timestamp=str(checkpoint["ts"]),
                step=step_value if isinstance(step_value, int) else None,
                source=source_value if isinstance(source_value, str) else None,
                outcome=outcome_value if isinstance(outcome_value, str) else None,
                event_node=event_node if isinstance(event_node, str) else None,
                event_status=event_status if isinstance(event_status, str) else None,
            )
        )
    return summaries
