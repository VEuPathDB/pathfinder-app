from __future__ import annotations

from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart
from pydantic_ai.models.function import AgentInfo

from strategist.ai.single.agent import build_single_agent
from strategist.ai.single.shared_pins import EXPLORE_OFF_TOPIC_REDIRECT
from strategist.tests._support.streamed_model import streamed
from strategist.tests.unit.ai.lead._turn_contract_cases import (
    AN_ESSAY,
    REDIRECT,
    off_topic_deps,
)


async def test_an_off_topic_single_turn_ends_on_its_redirect_and_writes_nothing() -> (
    None
):
    seen: list[AgentInfo] = []

    def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        del messages
        seen.append(info)
        return ModelResponse(parts=[TextPart(REDIRECT)])

    deps = off_topic_deps()
    agent = build_single_agent()
    with agent.override(model=streamed(answer)):
        result = await agent.run(deps.state.user_prompt, deps=deps)

    [info] = seen
    markers = deps.state.turn_markers
    assert result.output == REDIRECT
    assert EXPLORE_OFF_TOPIC_REDIRECT in (info.instructions or "")
    assert (markers.writes, markers.strategy_writes, markers.rows_offered) == (
        0,
        0,
        False,
    )


async def test_an_off_topic_essay_is_still_sent_back_for_the_redirect() -> None:
    replies = iter([AN_ESSAY, REDIRECT])

    def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        del messages, info
        return ModelResponse(parts=[TextPart(next(replies))])

    deps = off_topic_deps()
    agent = build_single_agent()
    with agent.override(model=streamed(answer)):
        result = await agent.run(deps.state.user_prompt, deps=deps)

    assert result.output == REDIRECT
