from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import pytest
from assistant_core.platform.db import DBSessionFactory
from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

from strategist.ai.capabilities.metering import AllowanceRead
from strategist.ai.conversation import title_generator


async def test_a_spent_allowance_leaves_the_title_to_its_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    requests: list[int] = []

    def _answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        del messages, info
        requests.append(1)
        return ModelResponse(parts=[TextPart("Kinase hunt")])

    async def _resets() -> datetime:
        return datetime(2027, 1, 1, tzinfo=UTC)

    def _spent(session_factory: DBSessionFactory, *, user_id: UUID) -> AllowanceRead:
        del session_factory, user_id
        return _resets

    async def _charge(*_: Any, **__: Any) -> bool:
        return True

    monkeypatch.setattr(title_generator, "is_mock_deployment", lambda: False)
    monkeypatch.setattr(
        title_generator, "keyed_model", lambda _id: FunctionModel(_answer)
    )
    monkeypatch.setattr(title_generator, "spent_allowance", _spent)
    monkeypatch.setattr(title_generator, "charge_spend", _charge)

    title = await title_generator.charged_conversation_title(
        "find kinases in falciparum", lambda: FunctionModel(_answer), user_id=uuid4()
    )

    assert (requests, title) == ([], "find kinases in falciparum")
