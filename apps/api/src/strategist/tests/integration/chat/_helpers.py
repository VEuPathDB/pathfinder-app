"""Helpers for the chat turn integration tests.

Three responsibilities only:
- drive one turn against ``/api/v1/chat`` (request body, wait for the
  deferred job, run it);
- parse the raw SSE response body emitted by ``/api/v1/chat`` into a list
  of typed chunk dicts (one per ``data:`` line, ``[DONE]`` excluded);
- redact volatile fields (ids, timestamps, UUIDs) so the snapshot stays
  stable across runs.
"""

from __future__ import annotations

import asyncio
import json
import re
from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

import httpx
from assistant_core.conversation.checkpointer import lifespan_checkpointer
from assistant_core.persistence.repositories.message import MessagesRepository
from assistant_core.platform.db import async_session_factory
from fastapi import FastAPI
from langchain_core.runnables import RunnableConfig
from procrastinate.testing import InMemoryConnector

from strategist.ai.graph.state import PipelineState
from strategist.assistants.registry import get_assistant_registry
from strategist.domain.modes import ThreadMode
from strategist.jobs.app import procrastinate_app
from strategist.platform.config import get_settings
from strategist.platform.identity import STRATEGIST_ASSISTANT_ID
from strategist.platform.security import create_user_token

_CHAT_TURN_TASK = "chat_turn:run"

# A ceiling on a hung turn, not a budget for a fast one. The mock provider
# answers in under a second, so a wait near this bound is a deadlock.
_DEADLOCK_CEILING_SECONDS = 120.0

_VOLATILE_KEYS: frozenset[str] = frozenset(
    {
        "id",
        "run_id",
        "runId",
        "chat_id",
        "chatId",
        "message_id",
        "messageId",
        "step_id",
        "stepId",
        "task_id",
        "taskId",
        "tool_call_id",
        "toolCallId",
        "callIds",
        "trace_id",
        "traceId",
        "created_at",
        "createdAt",
        "updated_at",
        "updatedAt",
        "started_at",
        "startedAt",
        "finished_at",
        "finishedAt",
        "timestamp",
    }
)

_REDACTED = "<REDACTED>"

_UUID4_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$",
    re.IGNORECASE,
)
_GENERIC_UUID_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$",
    re.IGNORECASE,
)


def chat_post_body(
    conversation_id: UUID, prompt: str, *, mode: ThreadMode = "auto"
) -> dict[str, Any]:
    """Build the ``POST /api/v1/chat`` body for one user message."""
    message_id = str(uuid4())
    return {
        "trigger": "submit-message",
        "id": message_id,
        "messages": [
            {
                "id": message_id,
                "role": "user",
                "parts": [{"type": "text", "text": prompt}],
            },
        ],
        "conversationId": str(conversation_id),
        "siteId": "plasmodb",
        "mode": mode,
    }


def chat_turn_jobs(connector: InMemoryConnector) -> list[dict[str, Any]]:
    """Return the deferred chat-turn jobs, oldest first."""
    return [
        job for job in connector.jobs.values() if job["task_name"] == _CHAT_TURN_TASK
    ]


async def wait_until_chat_turn_deferred(
    connector: InMemoryConnector,
    after: int = 0,
) -> None:
    """Wait for a chat-turn job beyond the ones already queued.

    A conversation's second turn passes the count it observed before the
    request, so it waits for its own job rather than the previous turn's.
    """
    while True:
        if len(chat_turn_jobs(connector)) > after:
            return
        await asyncio.sleep(0.02)


async def run_deferred_chat_turns() -> None:
    """Run every queued chat turn to completion, then return."""
    async with procrastinate_app.open_async():
        await procrastinate_app.run_worker_async(
            queues=["chat_turn"],
            wait=False,
            listen_notify=False,
            install_signal_handlers=False,
        )


async def post_chat_turn(
    *,
    app: FastAPI,
    user_id: UUID,
    connector: InMemoryConnector,
    body: dict[str, Any],
) -> list[dict[str, Any]]:
    queued = len(chat_turn_jobs(connector))
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
        cookies={"Authorization": create_user_token(user_id)},
        headers={"X-Requested-With": "XMLHttpRequest"},
    ) as client:
        post_task = asyncio.create_task(
            client.post("/api/v1/chat", json=body, timeout=30.0),
        )
        await asyncio.wait_for(
            wait_until_chat_turn_deferred(connector, after=queued),
            timeout=_DEADLOCK_CEILING_SECONDS,
        )
        await run_deferred_chat_turns()
        response = await asyncio.wait_for(
            post_task,
            timeout=_DEADLOCK_CEILING_SECONDS,
        )
    if response.status_code != 200:
        msg = f"chat returned {response.status_code}; body={response.text[:500]!r}"
        raise AssertionError(msg)
    return parse_sse_body(response.text)


async def run_one_chat_turn(
    *,
    app: FastAPI,
    user_id: UUID,
    connector: InMemoryConnector,
    prompt: str,
    conversation_id: UUID | None = None,
    mode: ThreadMode = "auto",
) -> list[dict[str, Any]]:
    """Post one prompt, run the deferred turn, and return its SSE chunks.

    ``conversation_id`` names the thread to continue; a new one opens without it.
    """
    thread_id = conversation_id or uuid4()
    return await post_chat_turn(
        app=app,
        user_id=user_id,
        connector=connector,
        body=chat_post_body(thread_id, prompt, mode=mode),
    )


def _approved_call(
    asked: list[dict[str, Any]], *, approved: bool = True
) -> dict[str, Any]:
    request = next(c for c in asked if c["type"] == "tool-approval-request")
    call = next(
        c
        for c in asked
        if c["type"] == "tool-input-available"
        and c["toolCallId"] == request["toolCallId"]
    )
    return {
        "type": f"tool-{call['toolName']}",
        "toolCallId": call["toolCallId"],
        "state": "approval-responded",
        "input": call["input"],
        "approval": {"id": request["approvalId"], "approved": approved},
    }


def _assistant_reply(
    conversation_id: UUID, parts: list[dict[str, Any]], *, mode: ThreadMode
) -> dict[str, Any]:
    message_id = str(uuid4())
    return {
        "trigger": "submit-message",
        "id": message_id,
        "messages": [{"id": message_id, "role": "assistant", "parts": parts}],
        "conversationId": str(conversation_id),
        "siteId": "plasmodb",
        "mode": mode,
    }


def approve_card(
    conversation_id: UUID, asked: list[dict[str, Any]], *, mode: ThreadMode
) -> dict[str, Any]:
    return _assistant_reply(conversation_id, [_approved_call(asked)], mode=mode)


def decline_card(
    conversation_id: UUID, asked: list[dict[str, Any]], *, mode: ThreadMode
) -> dict[str, Any]:
    declined = _approved_call(asked, approved=False)
    return _assistant_reply(conversation_id, [declined], mode=mode)


def work_lines(
    chunks: list[dict[str, Any]],
) -> list[tuple[str, str | None, str, list[str]]]:
    parts = [c["data"]["lines"] for c in chunks if c["type"] == "data-work-lines"]
    return [
        (line["action"], line["result"], line["status"], line["callIds"])
        for line in parts[-1]
    ]


def work_line_parts(
    chunks: list[dict[str, Any]],
) -> list[tuple[str, list[tuple[str, str | None, str]]]]:
    return [
        (
            c["id"],
            [
                (line["action"], line["result"], line["status"])
                for line in c["data"]["lines"]
            ],
        )
        for c in chunks
        if c["type"] == "data-work-lines"
    ]


def answer_card(
    conversation_id: UUID,
    asked: list[dict[str, Any]],
    chosen: list[str],
    *,
    mode: ThreadMode,
) -> dict[str, Any]:
    approved = _approved_call(asked)
    [question] = approved["input"]["questions"]
    answers = {
        "type": "data-user-question-answers",
        "data": {
            "toolCallId": approved["toolCallId"],
            "answers": [
                {
                    "questionId": question["id"],
                    "prompt": question["prompt"],
                    "chosenLabels": chosen,
                }
            ],
        },
    }
    return _assistant_reply(conversation_id, [approved, answers], mode=mode)


async def checkpointed(conversation_id: UUID) -> PipelineState:
    registry = get_assistant_registry()
    spec = registry.resolve(STRATEGIST_ASSISTANT_ID)
    config: RunnableConfig = {"configurable": {"thread_id": str(conversation_id)}}
    async with lifespan_checkpointer(
        get_settings().database_url, checkpoint_types=registry.checkpoint_types()
    ) as saver:
        snapshot = await spec.build_graph(saver).aget_state(config)
    return PipelineState.model_validate(snapshot.values)


def parse_sse_body(body: str) -> list[dict[str, Any]]:
    """Parse a raw SSE body into an ordered list of decoded chunk dicts.

    Each event is ``id: <n>\\ndata: <json or [DONE]>\\n\\n``. The literal
    ``[DONE]`` payload (emitted for the AI SDK ``DoneChunk``) is rehydrated
    into ``{"type": "done"}`` so the chunk list keeps the original
    framing markers.

    SSE delimits lines with ``\\n`` alone, so the split is on ``\\n`` alone:
    ``str.splitlines`` also breaks on U+2028 and U+2029, which a payload
    may carry.
    """
    chunks: list[dict[str, Any]] = []
    for raw_block in body.replace("\r\n", "\n").split("\n\n"):
        block = raw_block.strip("\n")
        if not block:
            continue
        data_line: str | None = None
        for line in block.split("\n"):
            if line.startswith("data:"):
                data_line = line[len("data:") :].strip()
                break
        if data_line is None:
            continue
        if data_line == "[DONE]":
            chunks.append({"type": "done"})
            continue
        parsed = json.loads(data_line)
        if not isinstance(parsed, dict):
            msg = f"non-object SSE payload: {parsed!r}"
            raise TypeError(msg)
        chunks.append(parsed)
    return chunks


def _looks_iso8601(value: str) -> bool:
    if "T" not in value or len(value) < 16:
        return False
    try:
        datetime.fromisoformat(value)
    except ValueError:
        return False
    return True


def _looks_uuid(value: str) -> bool:
    return bool(_UUID4_RE.match(value) or _GENERIC_UUID_RE.match(value))


def _redact_string(value: str) -> str:
    if _looks_uuid(value) or _looks_iso8601(value):
        return _REDACTED
    return value


def redact(node: Any, *, parent_key: str | None = None) -> Any:
    """Recursively redact volatile fields. Replaces:
    - any value at a key in :data:`_VOLATILE_KEYS` with ``"<REDACTED>"``;
    - any UUID-looking string anywhere with ``"<REDACTED>"``;
    - any ISO-8601 timestamp string anywhere with ``"<REDACTED>"``.
    Other values pass through.
    """
    del parent_key
    if isinstance(node, dict):
        out: dict[str, Any] = {}
        for k, v in node.items():
            if k in _VOLATILE_KEYS:
                out[k] = _REDACTED
            else:
                out[k] = redact(v, parent_key=k)
        return out
    if isinstance(node, list):
        return [redact(item) for item in node]
    if isinstance(node, str):
        return _redact_string(node)
    return node


async def turn_modes(conversation_id: UUID) -> list[tuple[str, str]]:
    async with async_session_factory() as session:
        rows = await MessagesRepository(session).list_messages_for_conversation(
            conversation_id
        )
    return [(row.role, str(row.metadata_["mode"])) for row in rows]


def types(chunks: list[dict[str, Any]]) -> list[str]:
    return [str(chunk["type"]) for chunk in chunks]


def routes(chunks: list[dict[str, Any]]) -> list[str]:
    return [c["data"]["route"] for c in chunks if c["type"] == "data-turn-route"]


def tool_names(chunks: list[dict[str, Any]]) -> list[str]:
    return [str(c["toolName"]) for c in chunks if c["type"] == "tool-input-available"]


def approval_tool_names(chunks: list[dict[str, Any]]) -> list[str]:
    asked = {c["toolCallId"] for c in chunks if c["type"] == "tool-approval-request"}
    return [
        str(c["toolName"])
        for c in chunks
        if c["type"] == "tool-input-available" and c["toolCallId"] in asked
    ]
