"""A call the output token limit cut off ends the turn on a plain sentence, and
no part of the cut-off call reaches the thread."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import pytest
from pydantic_ai.exceptions import IncompleteToolCall
from pydantic_ai.messages import ModelMessage, ModelResponse, ToolCallPart
from pydantic_ai.models import ModelRequestParameters, StreamedResponse
from pydantic_ai.models.function import AgentInfo, DeltaToolCall, FunctionModel
from pydantic_ai.settings import ModelSettings
from pydantic_ai.usage import RunUsage, UsageLimits

from strategist.ai.explore.explore_agent import ExploreAgent
from strategist.ai.explore.explore_model import LeadModelContext
from strategist.ai.graph import explore_node
from strategist.ai.graph._lead_stops import CUT_OFF, RunStop, run_stop_reply
from strategist.tests._support.explore_turns import (
    EXPLORE_PROMPT,
    ExploreDoubles,
    explore_state,
    install_explore_doubles,
    run_explore,
)
from strategist.tests.unit.ai.lead.conftest import lead_deps, pipeline_state

_TWO_CALLS = UsageLimits(request_limit=2)
_CUT_OFF_STOP = f"{CUT_OFF} Send the message again and I will start over from it."
_CUT_OFF_ARGS = '{"readings": [{"title": "Signal peptides", "searches": [{"la'


def _call_id(messages: list[ModelMessage]) -> str:
    return f"call_cut_off_{len(messages)}"


def _cut_off(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
    del info
    call = ToolCallPart(
        "propose_readings", _CUT_OFF_ARGS, tool_call_id=_call_id(messages)
    )
    return ModelResponse(parts=[call], finish_reason="length")


async def _cut_off_stream(
    messages: list[ModelMessage], info: AgentInfo
) -> AsyncIterator[dict[int, DeltaToolCall]]:
    del info
    yield {
        0: DeltaToolCall(
            name="propose_readings",
            json_args=_CUT_OFF_ARGS,
            tool_call_id=_call_id(messages),
        )
    }


class _AtItsLimit(FunctionModel):
    @asynccontextmanager
    async def request_stream(
        self,
        messages: list[ModelMessage],
        model_settings: ModelSettings | None,
        model_request_parameters: ModelRequestParameters,
        run_context: Any | None = None,
    ) -> AsyncIterator[StreamedResponse]:
        async with super().request_stream(
            messages, model_settings, model_request_parameters, run_context
        ) as response:
            response.finish_reason = "length"
            yield response


def _cut_off_model(agent: ExploreAgent, **_settings: object) -> LeadModelContext:
    model = _AtItsLimit(_cut_off, stream_function=_cut_off_stream)
    return LeadModelContext(
        override=agent.override(model=model),
        model_id="function:cut-off",
        reasoning_effort=None,
    )


@pytest.fixture
def doubles(monkeypatch: pytest.MonkeyPatch) -> ExploreDoubles:
    return install_explore_doubles(monkeypatch)


def test_a_cut_off_call_ends_the_turn_on_a_plain_sentence() -> None:
    cut_off = IncompleteToolCall(
        "Model token limit exceeded while generating a tool call"
    )

    stop = run_stop_reply(
        cut_off,
        lead_deps(pipeline_state()),
        RunUsage(),
        UsageLimits(),
        {},
        explore=True,
    )

    assert stop == RunStop(_CUT_OFF_STOP, resumable=False)


async def test_a_cut_off_call_is_never_drawn_as_a_call(
    doubles: ExploreDoubles, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(explore_node, "resolve_explore_model_context", _cut_off_model)
    monkeypatch.setattr(explore_node, "lead_usage_limits", lambda: _TWO_CALLS)

    await run_explore(explore_state(EXPLORE_PROMPT))

    called = [c for c in doubles.chunks() if c.get("toolName") == "propose_readings"]
    assert [c["type"] for c in called if c["type"] == "tool-input-available"] == []
