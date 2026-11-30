from __future__ import annotations

import asyncio
import json

import pytest
from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart
from pydantic_ai.models.function import AgentInfo, FunctionModel
from veupathdb_mcp.catalog import (
    DecisionRequest,
    DecisionResponse,
)

from strategist.ai.capabilities.metering import SpendMeter
from strategist.ai.lead.message_reader import (
    ReaderInput,
    read_message,
)
from strategist.tests._support.decisions_wire import recorded_decision

_RECORDED = recorded_decision("interpro_pick.json")
_REFUSED = "the provider refused the request"


class _SlowReading:
    def __init__(self) -> None:
        self.reading = asyncio.Event()

    async def __call__(
        self, messages: list[ModelMessage], info: AgentInfo
    ) -> ModelResponse:
        del messages
        if "effect" in str(info.model_request_parameters.output_object):
            self.reading.set()
            await asyncio.sleep(30)
        return ModelResponse(parts=[TextPart(json.dumps({"goal": "kinases"}))])


async def test_a_cancelled_model_reading_still_leaves_its_spend() -> None:
    slow = _SlowReading()
    meter = SpendMeter()

    async def settled(request: DecisionRequest) -> DecisionResponse:
        del request
        await slow.reading.wait()
        answers = [
            {
                "type": "choice",
                "name": name,
                "choice": picked,
                "probabilities": [{"value": picked, "probability": 0.99}],
                "confidence": 0.99,
            }
            for name, picked in (
                ("effect", "none"),
                ("wants", "nothing"),
                ("edit_direction", "other"),
            )
        ]
        return DecisionResponse.model_validate({"answers": answers})

    await read_message(
        ReaderInput(conversation="", strategy="", message="kinases"),
        model=FunctionModel(slow),
        model_id="openai:gpt-6-luna",
        meter=meter,
        ask=settled,
    )

    assert len(meter.spent) == 2


async def test_a_failed_request_reading_ends_its_decision_before_it_returns() -> None:
    ended: list[str] = []

    async def unanswered(request: DecisionRequest) -> DecisionResponse | None:
        del request
        try:
            await asyncio.sleep(30)
        finally:
            ended.append("decision")
        return None

    def refused(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        del messages, info
        raise RuntimeError(_REFUSED)

    with pytest.raises(RuntimeError, match=_REFUSED):
        await read_message(
            ReaderInput(conversation="", strategy="", message="kinases"),
            model=FunctionModel(refused),
            model_id="openai:gpt-6-luna",
            meter=SpendMeter(),
            ask=unanswered,
        )

    assert ended == ["decision", "decision"]
