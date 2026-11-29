"""The conversation EDA PATCH route refuses what it does not take."""

from __future__ import annotations

from uuid import UUID, uuid4

import httpx
import pytest
from assistant_core.persistence.models import Conversation
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from strategist.platform.identity import STRATEGIST_ASSISTANT_ID
from strategist.tests.integration.http._conversation_eda import thread
from strategist.tests.integration.http.conftest import (
    first_frame_client_for,
    make_user,
)

pytestmark = pytest.mark.asyncio

__all__ = ["thread"]


async def test_an_action_outside_the_union_is_a_422(
    thread: tuple[httpx.AsyncClient, UUID],
) -> None:
    client, conversation_id = thread
    response = await client.patch(
        f"/api/v1/conversations/{conversation_id}/eda",
        json={"action": "rename"},
    )
    assert response.status_code == 422


async def test_a_body_that_names_no_action_is_a_422(
    thread: tuple[httpx.AsyncClient, UUID],
) -> None:
    client, conversation_id = thread
    response = await client.patch(
        f"/api/v1/conversations/{conversation_id}/eda",
        json={"filters": []},
    )
    assert response.status_code == 422


async def test_another_users_thread_is_not_readable(
    app: FastAPI,
    patch_app_db_engine: None,
    session_maker: async_sessionmaker[AsyncSession],
    db_cleaner: None,
    signed_in_to_veupathdb: None,
) -> None:
    del patch_app_db_engine, db_cleaner, signed_in_to_veupathdb
    async with session_maker() as session:
        owner = await make_user(session)
        other = await make_user(session)
        conversation = Conversation(
            assistant_id=STRATEGIST_ASSISTANT_ID, id=uuid4(), user_id=owner.id
        )
        session.add(conversation)
        await session.commit()
    async with first_frame_client_for(app, other.id, wdk_token="t") as client:
        read = await client.get(f"/api/v1/conversations/{conversation.id}/eda")
        written = await client.patch(
            f"/api/v1/conversations/{conversation.id}/eda",
            json={"action": "unbind"},
        )
    assert read.status_code == 404
    assert written.status_code == 404
