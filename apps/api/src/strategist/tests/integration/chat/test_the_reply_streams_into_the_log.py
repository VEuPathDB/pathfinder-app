"""A Lead reply streams into the event log in several deltas, the call the Lead
answered with is logged without its prose, and the snapshot of the finished turn
reduces to exactly one visible reply text."""

from __future__ import annotations

from uuid import UUID, uuid4

import httpx
from assistant_core.conversation.ui_message_reducer import reduce_chunks
from fastapi import FastAPI
from procrastinate.testing import InMemoryConnector

from strategist.ai.lead.lead_agent import LEAD_ANSWER_TOOL
from strategist.domain.withdrawn_text import is_withdrawn
from strategist.platform.security import create_user_token
from strategist.tests.integration.chat._helpers import run_one_chat_turn

_PROMPT = "what does the signal peptide step of this strategy keep"


async def test_a_finished_turn_shows_one_streamed_reply(
    app: FastAPI,
    patch_app_db_engine: None,
    db_cleaner: None,
    authed_user_id: UUID,
    in_memory_jobs: InMemoryConnector,
    signed_in_to_veupathdb: None,
) -> None:
    del patch_app_db_engine, db_cleaner, signed_in_to_veupathdb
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
    [call_id] = {
        c["toolCallId"] for c in chunks if c.get("toolName") == LEAD_ANSWER_TOOL
    }
    answered = [
        (c["type"], c.get("input"))
        for c in chunks
        if c.get("toolCallId") == call_id and c["type"].startswith("tool-")
    ]
    written_in_its_step = kinds.index("text-delta") < kinds.index("finish-step")
    assert (written_in_its_step, len({c["id"] for c in deltas}), answered) == (
        True,
        1,
        [
            ("tool-input-start", None),
            ("tool-input-available", {"nextState": "await_user", "askedQuestions": []}),
            ("tool-output-available", None),
        ],
    )
    assert visible == ["".join(c["delta"] for c in deltas)]
    assert _PROMPT in visible[0]
