from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any
from uuid import UUID, uuid4

import pytest

from strategist.ai.conversation.turn_title import write_turn_name
from strategist.services.conversations import turns
from strategist.services.strategies import naming
from strategist.tests.unit.ai.tools._strategy_edit_stubs import StubAPI
from strategist.tests.unit.services.strategies._thread_names import thread_row


class _Writer:
    def __init__(self, conversation_id: UUID) -> None:
        self.conversation_id = conversation_id
        self.turn_id = uuid4()
        self.chunks: list[dict[str, Any]] = []

    async def write(self, chunk: dict[str, Any]) -> int:
        self.chunks.append(chunk)
        return len(self.chunks)


async def _no_title(_text: str) -> str:
    raise AssertionError


@pytest.mark.parametrize(
    ("name", "ast_name"),
    [("Kinase hunt", "New Conversation"), ("", "find kinases"), ("Kinase hunt", None)],
)
async def test_a_turn_end_with_no_title_writes_nothing_to_wdk(
    monkeypatch: pytest.MonkeyPatch, name: str, ast_name: str | None
) -> None:
    threads = thread_row(name=name, ast_name=ast_name)
    api = StubAPI()

    @asynccontextmanager
    async def _opened(*_args: Any) -> AsyncIterator[None]:
        yield None

    monkeypatch.setattr(turns, "async_session_factory", _opened)
    monkeypatch.setattr(turns, "strategy_write_lock", _opened)
    monkeypatch.setattr(turns, "ConversationRepository", lambda _session: threads)
    monkeypatch.setattr(naming, "get_strategy_api", lambda _site: api)
    writer = _Writer(threads.conversation.id)

    await write_turn_name(
        None,
        threads.conversation.id,
        writer,
        title_for=_no_title,
    )

    assert (api.calls, writer.chunks, threads.ast_name) == ([], [], ast_name)
