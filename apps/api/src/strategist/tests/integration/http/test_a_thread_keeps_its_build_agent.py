from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4

import pytest
from assistant_core.persistence.models import Conversation
from assistant_core.platform import db
from fastapi import FastAPI
from procrastinate.testing import InMemoryConnector

from strategist.platform.config import get_settings
from strategist.platform.identity import STRATEGIST_ASSISTANT_ID
from strategist.tests.integration.chat._helpers import run_one_chat_turn
from strategist.tests.integration.chat.conftest import recorded_site_reads
from strategist.tests.integration.http.conftest import client_for

__all__ = ["recorded_site_reads"]

pytestmark = pytest.mark.usefixtures(
    "patch_app_db_engine", "db_cleaner", "signed_in_to_veupathdb", "app_memory_store"
)


async def _build_agent(app: FastAPI, user_id: UUID, conversation_id: UUID) -> Any:
    async with client_for(app, user_id) as client:
        detail = await client.get(f"/api/v1/conversations/{conversation_id}")
    return detail.json()["buildAgent"]


async def _message(
    app: FastAPI, user_id: UUID, jobs: InMemoryConnector, conversation_id: UUID
) -> None:
    await run_one_chat_turn(
        app=app,
        user_id=user_id,
        connector=jobs,
        prompt="Hello there.",
        conversation_id=conversation_id,
    )


async def test_a_thread_created_by_its_first_message_keeps_the_setting_it_met(
    app: FastAPI,
    authed_user_id: UUID,
    in_memory_jobs: InMemoryConnector,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(get_settings(), "build_agent", "single")
    conversation_id = uuid4()
    await _message(app, authed_user_id, in_memory_jobs, conversation_id)
    monkeypatch.setattr(get_settings(), "build_agent", "pipeline")
    await _message(app, authed_user_id, in_memory_jobs, conversation_id)
    assert await _build_agent(app, authed_user_id, conversation_id) == "single"


async def test_a_thread_begun_before_its_first_message_takes_the_setting(
    app: FastAPI,
    authed_user_id: UUID,
    in_memory_jobs: InMemoryConnector,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(get_settings(), "build_agent", "single")
    conversation_id = uuid4()
    async with client_for(app, authed_user_id) as client:
        begun = await client.post(
            f"/api/v1/conversations/{conversation_id}/begin",
            json={"siteId": "plasmodb"},
        )
    assert begun.json()["isNew"] is True
    await _message(app, authed_user_id, in_memory_jobs, conversation_id)
    assert await _build_agent(app, authed_user_id, conversation_id) == "single"


async def test_a_thread_with_no_kept_mode_stays_on_the_pipeline(
    app: FastAPI,
    authed_user_id: UUID,
    in_memory_jobs: InMemoryConnector,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    conversation_id = uuid4()
    async with db.async_session_factory() as session:
        session.add(
            Conversation(
                id=conversation_id,
                user_id=authed_user_id,
                site_id="plasmodb",
                assistant_id=STRATEGIST_ASSISTANT_ID,
                name="kinases",
            )
        )
        await session.commit()
    monkeypatch.setattr(get_settings(), "build_agent", "single")
    await _message(app, authed_user_id, in_memory_jobs, conversation_id)
    assert await _build_agent(app, authed_user_id, conversation_id) == "pipeline"
