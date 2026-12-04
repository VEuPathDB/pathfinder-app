"""A Build reply streams into the event log in deltas, and the snapshot of the
finished turn reduces to exactly one visible reply text."""

from __future__ import annotations

from uuid import UUID, uuid4

import httpx
import pytest
from assistant_core.conversation.ui_message_reducer import reduce_chunks
from fastapi import FastAPI
from procrastinate.testing import InMemoryConnector

from strategist.domain.withdrawn_text import is_withdrawn
from strategist.platform.security import create_user_token
from strategist.tests._support.explore_turns import serve_recorded_readings
from strategist.tests.integration.chat._helpers import run_one_chat_turn
from strategist_scripted.models.single_arcs import SINGLE_ECHO

pytestmark = pytest.mark.usefixtures(
    "patch_app_db_engine", "db_cleaner", "signed_in_to_veupathdb", "app_memory_store"
)


@pytest.fixture(autouse=True)
def recorded_readings(monkeypatch: pytest.MonkeyPatch) -> None:
    serve_recorded_readings(monkeypatch)


_PROMPT = "what does the signal peptide step of this strategy keep [[arc:echo]]"


async def test_a_finished_turn_shows_one_streamed_reply(
    app: FastAPI, authed_user_id: UUID, in_memory_jobs: InMemoryConnector
) -> None:
    conversation_id = uuid4()
    streamed = await run_one_chat_turn(
        app=app,
        user_id=authed_user_id,
        connector=in_memory_jobs,
        prompt=_PROMPT,
        conversation_id=conversation_id,
        mode="build",
    )
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
        cookies={"Authorization": create_user_token(authed_user_id)},
        headers={"X-Requested-With": "XMLHttpRequest"},
    ) as client:
        snapshot = await client.get(
            f"/api/v1/conversations/{conversation_id}/events/snapshot"
        )
    chunks = snapshot.json()["chunks"]
    reply = reduce_chunks(
        [c for c in chunks if c["type"] != "user-message"], "assistant"
    )
    visible = [
        part["text"]
        for part in reply["parts"]
        if part["type"] == "text" and not is_withdrawn(part.get("providerMetadata"))
    ]

    deltas = [c for c in streamed if c["type"] == "text-delta"]
    kinds = [c["type"] for c in streamed]
    last_step = len(kinds) - kinds[::-1].index("start-step") - 1
    step_end = len(kinds) - kinds[::-1].index("finish-step") - 1
    written_in_its_step = last_step < kinds.index("text-delta") < step_end
    assert (written_in_its_step, len({c["id"] for c in deltas})) == (True, 1)
    assert visible == ["".join(c["delta"] for c in deltas)]
    assert visible == [SINGLE_ECHO]
