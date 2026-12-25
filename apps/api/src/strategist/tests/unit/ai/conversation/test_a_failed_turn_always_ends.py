from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID, uuid4

import pytest
from assistant_core.graph.turn_state import TurnState
from assistant_core.spec import TurnStart

from strategist.ai.conversation import turn_failure, turn_runner
from strategist.ai.conversation._turn_helpers import DriveResult
from strategist.ai.conversation.request_body import ChatRequestBody

_RAISED = "the strategy table did not answer"


@dataclass
class _Writer:
    conversation_id: UUID = field(default_factory=uuid4)
    turn_id: UUID = field(default_factory=uuid4)
    chunks: list[dict[str, Any]] = field(default_factory=list)

    async def write(self, chunk: dict[str, Any]) -> int:
        self.chunks.append(chunk)
        return len(self.chunks)


@dataclass(frozen=True)
class _Conversation:
    site_id: str = "plasmodb"
    name: str = "named"


async def _thread(conversation_id: UUID) -> _Conversation:
    del conversation_id
    return _Conversation()


async def _failing_epilogue(
    conversation_id: UUID, *, message_id: UUID
) -> Sequence[dict[str, Any]]:
    del conversation_id, message_id
    raise RuntimeError(_RAISED)


async def _no_token(conversation_id: UUID) -> None:
    del conversation_id


class _Spec:
    tool_sources: tuple[Any, ...] = ()
    assistant_id = "strategist"
    turn_prologue = staticmethod(_no_token)
    turn_epilogue = staticmethod(_failing_epilogue)

    async def build_turn_context(self, request: object) -> object:
        del request
        return object()

    def build_initial_state(self, start: TurnStart) -> TurnState:
        return TurnState(**start.state_kwargs())


def _spec() -> Any:
    return _Spec()


def _body(conversation_id: UUID) -> ChatRequestBody:
    return ChatRequestBody.model_validate(
        {
            "conversationId": str(conversation_id),
            "messages": [
                {
                    "id": str(uuid4()),
                    "role": "user",
                    "parts": [{"type": "text", "text": "hi"}],
                },
            ],
            "siteId": "plasmodb",
        },
    )


async def _graph_ran(**kwargs: Any) -> Any:
    del kwargs
    return DriveResult()


async def test_a_turn_that_fails_after_its_graph_still_ends_on_done(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(turn_runner, "load_conversation", _thread)
    monkeypatch.setattr(turn_runner, "_drive_graph", _graph_ran)
    writer = _Writer()

    with pytest.raises(RuntimeError, match=_RAISED):
        await turn_runner.run_turn(
            request=turn_runner.TurnRequest(
                body=_body(writer.conversation_id), user_id=uuid4()
            ),
            spec=_spec(),
            compiled_graph=None,
            memory_store=None,
            writer=writer,
        )

    kinds = [chunk["type"] for chunk in writer.chunks]
    assert kinds[-4:] == ["error", "data-turn-failed", "finish", "done"]
    assert writer.chunks[-4]["errorText"] == turn_failure.STOPPED_WHILE_RUNNING
    assert writer.chunks[-2]["finishReason"] == "error"


async def _ends_then_raises(writer: _Writer) -> None:
    async with turn_failure.turn_closed_on_failure(writer) as ending:
        await ending.write({"type": "text-delta", "delta": "hi"})
        await ending.write({"data": "no type"})
        await ending.write({"type": "done"})
        raise RuntimeError(_RAISED)


async def test_a_turn_that_wrote_done_is_not_closed_again() -> None:
    writer = _Writer()

    with pytest.raises(RuntimeError, match=_RAISED):
        await _ends_then_raises(writer)

    assert writer.chunks == [
        {"type": "text-delta", "delta": "hi"},
        {"data": "no type"},
        {"type": "done"},
    ]
