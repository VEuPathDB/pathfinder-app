"""Golden-snapshot test for one full chat turn's SSE stream.

Posts a fixed prompt to ``POST /api/v1/chat`` with the mock LLM provider,
drains the in-memory procrastinate worker so the turn finishes, parses the
streamed response into the ordered list of typed chunks, redacts volatile
fields (ids/timestamps/UUIDs) and token counts, and compares the result against a checked-in
fixture. Any reorder/drop/add/reshape in the LangGraph dispatcher pipeline
fails this test loudly.

Re-record with::

    STRATEGIST_RECORD_GOLDEN=1 uv run pytest \\
        src/strategist/tests/integration/chat/test_chat_sse_golden.py -v
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from fastapi import FastAPI
from procrastinate.testing import InMemoryConnector

from strategist.tests.integration.chat._helpers import redact, run_one_chat_turn

_FIXTURE_PATH = Path(__file__).parent / "_fixtures" / "chat_sse_golden_simple_turn.json"

_PROMPT = "hi"
_COUNTED = "<COUNTED>"
_TOKEN_FIELDS = frozenset({"totalTokens", "tokens", "contextTokens"})

# The full set of chunk ``type`` values the dispatcher is allowed to emit on
# this turn. Any chunk type outside this set indicates new behavior the
# golden must explicitly cover - re-record the fixture and update this set.
_ALLOWED_CHUNK_TYPES: frozenset[str] = frozenset(
    {
        "start",
        "finish",
        "done",
        "start-step",
        "finish-step",
        "text-start",
        "text-delta",
        "text-end",
        "tool-input-start",
        "tool-input-delta",
        "tool-input-available",
        "tool-output-available",
        "data-tool-summary",
        "data-work-lines",
        "data-follow-ups",
        "data-turn-usage",
        "data-lead-usage",
        "data-turn-status",
        "data-turn-route",
        "data-conversation-title",
        "message-metadata",
    }
)


def _counted(field: str, value: Any) -> Any:
    if field not in _TOKEN_FIELDS:
        return value
    match value:
        case int() as count if count >= 0:
            return _COUNTED
        case _:
            pytest.fail(f"{field} is not a token count: {value!r}")


def _tokens_counted(chunk: dict[str, Any]) -> dict[str, Any]:
    match chunk:
        case {"data": dict() as data}:
            counted = {field: _counted(field, value) for field, value in data.items()}
            return {**chunk, "data": counted}
        case _:
            return chunk


def _load_fixture() -> list[dict[str, Any]]:
    raw = json.loads(_FIXTURE_PATH.read_text())
    if not isinstance(raw, list):
        msg = f"fixture root must be a list, got {type(raw).__name__}"
        raise TypeError(msg)
    return raw


def _save_fixture(chunks: list[dict[str, Any]]) -> None:
    _FIXTURE_PATH.parent.mkdir(parents=True, exist_ok=True)
    _FIXTURE_PATH.write_text(
        json.dumps(chunks, indent=2, sort_keys=True) + "\n",
    )


def _diff_message(
    actual: list[dict[str, Any]],
    expected: list[dict[str, Any]],
) -> str:
    actual_json = json.dumps(actual, indent=2, sort_keys=True)
    expected_json = json.dumps(expected, indent=2, sort_keys=True)
    return (
        "SSE golden mismatch.\n"
        f"--- expected ({_FIXTURE_PATH}) ---\n{expected_json}\n"
        f"--- actual ---\n{actual_json}\n"
        "\nIf the change is intentional, re-record the fixture:\n"
        "  STRATEGIST_RECORD_GOLDEN=1 uv run pytest "
        "src/strategist/tests/integration/chat/test_chat_sse_golden.py -v"
    )


async def test_chat_sse_golden_snapshot_simple_turn(
    app: FastAPI,
    patch_app_db_engine: None,
    db_cleaner: None,
    authed_user_id: UUID,
    in_memory_jobs: InMemoryConnector,
    signed_in_to_veupathdb: None,
) -> None:
    """One simple-turn SSE stream, frozen as a golden chunk list."""
    del patch_app_db_engine, db_cleaner, signed_in_to_veupathdb
    raw_chunks = await run_one_chat_turn(
        app=app,
        user_id=authed_user_id,
        connector=in_memory_jobs,
        prompt=_PROMPT,
    )
    chunks = [_tokens_counted(redact(chunk)) for chunk in raw_chunks]

    if os.environ.get("STRATEGIST_RECORD_GOLDEN") == "1":
        _save_fixture(chunks)
        return

    if not _FIXTURE_PATH.is_file():
        msg = (
            f"golden fixture missing at {_FIXTURE_PATH}. "
            "Re-record with: STRATEGIST_RECORD_GOLDEN=1 uv run pytest "
            "src/strategist/tests/integration/chat/test_chat_sse_golden.py -v"
        )
        raise AssertionError(msg)

    expected = _load_fixture()

    types = [c.get("type") for c in chunks]
    unknown = [t for t in types if t not in _ALLOWED_CHUNK_TYPES]
    assert unknown == [], (
        f"chunks emitted unknown type(s) {unknown}; "
        f"add to _ALLOWED_CHUNK_TYPES or fix the dispatcher. all types={types}"
    )
    assert types.count("start") == 1
    assert types.count("done") == 1
    # The dispatcher announces the queued job before the worker opens the turn.
    assert types[0] == "data-turn-status"
    assert chunks[0]["data"]["label"] == "Queued"
    assert types[1] == "start"
    assert types[-1] == "done"
    # The title is written at one defined point, so the fixture can pin it.
    assert types[-3:] == ["data-conversation-title", "finish", "done"]

    assert chunks == expected, _diff_message(chunks, expected)
