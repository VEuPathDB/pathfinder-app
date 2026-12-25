from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI
from procrastinate.testing import InMemoryConnector

from strategist.tests._support.explore_turns import serve_recorded_readings
from strategist.tests.integration.chat._helpers import run_one_chat_turn
from strategist.tests.integration.chat.conftest import recorded_site_reads
from strategist.tests.integration.http.conftest import client_for

__all__ = ["recorded_site_reads"]

pytestmark = pytest.mark.usefixtures(
    "patch_app_db_engine", "db_cleaner", "signed_in_to_veupathdb", "app_memory_store"
)


async def _detail(app: FastAPI, user_id: UUID, conversation_id: UUID) -> Any:
    async with client_for(app, user_id) as client:
        return (await client.get(f"/api/v1/conversations/{conversation_id}")).json()


async def test_a_new_thread_reads_auto(
    app: FastAPI, authed_user_id: UUID, in_memory_jobs: InMemoryConnector
) -> None:
    conversation_id = uuid4()
    await run_one_chat_turn(
        app=app,
        user_id=authed_user_id,
        connector=in_memory_jobs,
        prompt="Hello there.",
        conversation_id=conversation_id,
    )
    detail = await _detail(app, authed_user_id, conversation_id)
    assert detail["mode"] == "auto"


async def test_a_legacy_mode_request_still_reports_auto(
    app: FastAPI,
    authed_user_id: UUID,
    in_memory_jobs: InMemoryConnector,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    serve_recorded_readings(monkeypatch)
    conversation_id = uuid4()
    await run_one_chat_turn(
        app=app,
        user_id=authed_user_id,
        connector=in_memory_jobs,
        prompt="Which stages express these genes? [[arc:explore]]",
        conversation_id=conversation_id,
        mode="explore",
    )
    detail = await _detail(app, authed_user_id, conversation_id)
    assert detail["mode"] == "auto"


async def test_the_list_carries_no_mode(
    app: FastAPI, authed_user_id: UUID, in_memory_jobs: InMemoryConnector
) -> None:
    await run_one_chat_turn(
        app=app,
        user_id=authed_user_id,
        connector=in_memory_jobs,
        prompt="Hello there.",
        mode="explore",
    )
    async with client_for(app, authed_user_id) as client:
        rows = (await client.get("/api/v1/conversations")).json()
    assert [row["mode"] for row in rows] == [None]
