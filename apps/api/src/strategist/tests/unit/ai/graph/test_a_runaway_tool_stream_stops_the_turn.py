"""A runaway streaming tool-call argument payload stops cleanly mid-stream."""

from __future__ import annotations

from collections.abc import AsyncIterator

import pytest
from pydantic_ai.messages import ModelMessage
from pydantic_ai.models.function import AgentInfo, DeltaToolCall, FunctionModel

from strategist.ai.graph import explore_node
from strategist.ai.single.model import LeadModelContext
from strategist.ai.single.shared_pins import ExploreAgent
from strategist.tests._support.explore_turns import (
    EXPLORE_PROMPT,
    ExploreDoubles,
    explore_state,
    install_explore_doubles,
    run_explore,
)


async def _runaway_stream(
    messages: list[ModelMessage], info: AgentInfo
) -> AsyncIterator[dict[int, DeltaToolCall]]:
    del messages, info
    yield {
        0: DeltaToolCall(
            name="get_record_types",
            json_args='{"reason": "',
            tool_call_id="call_runaway_1",
        )
    }
    for _ in range(100):
        yield {
            0: DeltaToolCall(
                name="get_record_types",
                json_args=" " * 512,
                tool_call_id="call_runaway_1",
            )
        }


def _runaway_model(agent: ExploreAgent, **_settings: object) -> LeadModelContext:
    model = FunctionModel(stream_function=_runaway_stream)
    return LeadModelContext(
        override=agent.override(model=model),
        model_id="function:runaway",
        reasoning_effort=None,
    )


@pytest.fixture
def doubles(monkeypatch: pytest.MonkeyPatch) -> ExploreDoubles:
    return install_explore_doubles(monkeypatch)


async def test_a_runaway_tool_stream_closes_the_call_and_stops(
    doubles: ExploreDoubles, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(explore_node, "resolve_explore_model_context", _runaway_model)

    await run_explore(explore_state(EXPLORE_PROMPT))

    chunks = doubles.chunks()
    deltas = [c for c in chunks if c.get("type") == "tool-input-delta"]
    errors = [c for c in chunks if c.get("type") == "tool-output-error"]
    texts = [c.get("delta", "") for c in chunks if c.get("type") == "text-delta"]
    assert len(deltas) < 20
    assert len(errors) == 1
    assert errors[0]["toolCallId"] == "call_runaway_1"
    assert "whitespace_flood" in errors[0]["errorText"]
    assert any("runaway tool arguments" in t for t in texts)
