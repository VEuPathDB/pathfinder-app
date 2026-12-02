from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

import pytest
from assistant_core import quota
from assistant_core.platform.types import PaidBy
from sqlalchemy.ext.asyncio import AsyncSession

from strategist.ai.capabilities.metering import ModelSpend, report_spend
from strategist.ai.conversation import turn_runner
from strategist.ai.conversation.request_body import ChatRequestBody
from strategist.tests._support.database import detached_session


class _TurnEndedError(RuntimeError):
    pass


@dataclass
class _Writer:
    conversation_id: UUID = field(default_factory=uuid4)
    turn_id: UUID = field(default_factory=uuid4)

    async def write(self, chunk: dict[str, Any]) -> int:
        del chunk
        return 1


def _spec() -> Any:
    class _Spec:
        tool_sources: tuple[Any, ...] = ()

    return _Spec()


async def test_a_paid_call_outside_every_node_is_charged_to_the_researcher(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rows: list[tuple[UUID, int, PaidBy]] = []

    async def accumulate(
        session: AsyncSession,
        *,
        user_id: UUID,
        tokens: int,
        paid_by: PaidBy,
        **_: object,
    ) -> None:
        del session
        rows.append((user_id, tokens, paid_by))

    async def embedded_then_ended(conversation_id: UUID) -> None:
        del conversation_id
        report_spend(ModelSpend(64, Decimal("0.00001"), PaidBy.DEPLOYMENT))
        raise _TurnEndedError

    monkeypatch.setattr(quota, "accumulate", accumulate)
    monkeypatch.setattr(turn_runner, "async_session_factory", detached_session)
    monkeypatch.setattr(turn_runner, "load_conversation", embedded_then_ended)
    writer = _Writer()
    researcher = uuid4()
    body = ChatRequestBody.model_validate(
        {
            "conversationId": str(writer.conversation_id),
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

    with pytest.raises(_TurnEndedError):
        await turn_runner.run_turn(
            request=turn_runner.TurnRequest(body=body, user_id=researcher),
            spec=_spec(),
            compiled_graph=None,
            memory_store=None,
            writer=writer,
        )

    assert rows == [(researcher, 64, PaidBy.DEPLOYMENT)]
