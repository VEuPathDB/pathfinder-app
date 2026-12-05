"""A Build turn that repeats one read holds each repeat, warns the third and
ends the run on the fourth."""

from __future__ import annotations

from typing import Any
from uuid import UUID

import pytest
from assistant_core.capabilities.repetition_guard import (
    DEFAULT_REPETITION_THRESHOLD,
    REPETITION_MARKER,
)
from fastapi import FastAPI
from procrastinate.testing import InMemoryConnector
from veupathdb_mcp import catalog
from veupathdb_mcp.catalog import RecordTypeInfo

from strategist.tests.integration.chat._helpers import run_one_chat_turn
from strategist_scripted.models.single_arcs import LOOPED_READ, READ_LOOP_ARC

_PROMPT = f"read the record types again and again [[arc:{READ_LOOP_ARC}]]"

pytestmark = pytest.mark.usefixtures(
    "patch_app_db_engine", "signed_in_to_veupathdb", "recorded_record_types"
)


@pytest.fixture
def recorded_record_types(monkeypatch: pytest.MonkeyPatch) -> None:
    async def _record_types(_site_id: str) -> list[RecordTypeInfo]:
        return [RecordTypeInfo(name="transcript", display_name="Gene")]

    monkeypatch.setattr(catalog, "get_record_types", _record_types)


async def _turn(app: FastAPI, user_id: UUID, jobs: InMemoryConnector) -> list[Any]:
    return await run_one_chat_turn(
        app=app, user_id=user_id, connector=jobs, prompt=_PROMPT, mode="build"
    )


def _looped_calls(chunks: list[dict[str, Any]]) -> list[str]:
    return [
        chunk["toolCallId"]
        for chunk in chunks
        if chunk["type"] == "tool-input-available" and chunk["toolName"] == LOOPED_READ
    ]


async def test_the_repeated_read_is_refused_as_corrected(
    app: FastAPI, authed_user_id: UUID, in_memory_jobs: InMemoryConnector
) -> None:
    chunks = await _turn(app, authed_user_id, in_memory_jobs)

    warned = [
        chunk["data"]["status"]
        for chunk in chunks
        if chunk["type"] == "data-tool-summary"
        and REPETITION_MARKER in chunk["data"]["summary"]
    ]
    assert warned[:1] == ["corrected"]


async def test_the_loop_stops_rather_than_spending_the_run_budget(
    app: FastAPI, authed_user_id: UUID, in_memory_jobs: InMemoryConnector
) -> None:
    chunks = await _turn(app, authed_user_id, in_memory_jobs)

    assert len(_looped_calls(chunks)) == DEFAULT_REPETITION_THRESHOLD + 1


async def test_the_stopped_turn_still_answers_the_user(
    app: FastAPI, authed_user_id: UUID, in_memory_jobs: InMemoryConnector
) -> None:
    chunks = await _turn(app, authed_user_id, in_memory_jobs)

    types = [chunk["type"] for chunk in chunks]
    text = "".join(c.get("delta", "") for c in chunks if c["type"] == "text-delta")
    assert "error" not in types
    assert types[-2:] == ["finish", "done"]
    assert text
