from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI
from procrastinate.testing import InMemoryConnector

from strategist.tests._support.explore_turns import (
    EXPLORE_PROMPT,
    NO_READING_PROMPT,
    serve_recorded_readings,
)
from strategist.tests.integration.chat._helpers import (
    approval_tool_names,
    approve_card,
    checkpointed,
    post_chat_turn,
    routes,
    run_one_chat_turn,
    turn_modes,
    types,
)

ECHO_PROMPT = "Show me the current strategy. [[arc:echo]]"
REMEMBER_PROMPT = (
    "Please remember for future sessions: I always work with P. falciparum 3D7. "
    "[[arc:remember]]"
)

pytestmark = pytest.mark.usefixtures(
    "patch_app_db_engine", "db_cleaner", "signed_in_to_veupathdb", "app_memory_store"
)


@pytest.fixture(autouse=True)
def recorded_readings(monkeypatch: pytest.MonkeyPatch) -> None:
    serve_recorded_readings(monkeypatch)


async def test_an_explore_arc_in_auto_runs_single_without_route_part(
    app: FastAPI, authed_user_id: UUID, in_memory_jobs: InMemoryConnector
) -> None:
    cid = uuid4()
    chunks = await run_one_chat_turn(
        app=app,
        user_id=authed_user_id,
        connector=in_memory_jobs,
        prompt=EXPLORE_PROMPT,
        conversation_id=cid,
    )
    assert (routes(chunks), approval_tool_names(chunks)) == ([], [])
    assert "data-follow-ups" in types(chunks)
    assert await turn_modes(cid) == [("user", "auto"), ("assistant", "build")]
    assert "data-graph-snapshot" not in types(chunks)


async def _preference_card(
    app: FastAPI, user_id: UUID, connector: InMemoryConnector, cid: UUID
) -> list[dict[str, Any]]:
    asked = await run_one_chat_turn(
        app=app,
        user_id=user_id,
        connector=connector,
        prompt=REMEMBER_PROMPT,
        conversation_id=cid,
        mode="explore",
    )
    assert approval_tool_names(asked) == ["remember"]
    return asked


async def test_a_typed_message_over_a_parked_card_starts_fresh(
    app: FastAPI, authed_user_id: UUID, in_memory_jobs: InMemoryConnector
) -> None:
    cid = uuid4()
    await _preference_card(app, authed_user_id, in_memory_jobs, cid)
    chunks = await run_one_chat_turn(
        app=app,
        user_id=authed_user_id,
        connector=in_memory_jobs,
        prompt=ECHO_PROMPT,
        conversation_id=cid,
        mode="build",
    )
    assert routes(chunks) == []
    assert (await turn_modes(cid))[-1] == ("assistant", "build")
    assert [(await checkpointed(cid)).pending_approval] == [None]


async def test_an_answered_card_resumes_single(
    app: FastAPI, authed_user_id: UUID, in_memory_jobs: InMemoryConnector
) -> None:
    cid = uuid4()
    asked = await _preference_card(app, authed_user_id, in_memory_jobs, cid)
    chunks = await post_chat_turn(
        app=app,
        user_id=authed_user_id,
        connector=in_memory_jobs,
        body=approve_card(cid, asked, mode="explore"),
    )
    assert (routes(chunks), approval_tool_names(chunks)) == ([], [])
    assert "data-follow-ups" in types(chunks)
    assert (await turn_modes(cid))[-1] == ("assistant", "build")


async def test_every_turn_routes_to_build_with_no_route_chunk(
    app: FastAPI, authed_user_id: UUID, in_memory_jobs: InMemoryConnector
) -> None:
    cid = uuid4()
    first = await run_one_chat_turn(
        app=app,
        user_id=authed_user_id,
        connector=in_memory_jobs,
        prompt=NO_READING_PROMPT,
        conversation_id=cid,
    )
    second = await run_one_chat_turn(
        app=app,
        user_id=authed_user_id,
        connector=in_memory_jobs,
        prompt=ECHO_PROMPT,
        conversation_id=cid,
    )
    assert (routes(first), routes(second)) == ([], [])
    assert await turn_modes(cid) == [
        ("user", "auto"),
        ("assistant", "build"),
        ("user", "auto"),
        ("assistant", "build"),
    ]
