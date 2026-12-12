from __future__ import annotations

from dataclasses import dataclass, field, replace

import pytest
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    TextPart,
    UserPromptPart,
)
from pydantic_ai.models.function import AgentInfo
from pydantic_ai.toolsets import FunctionToolset

from strategist.ai.agents.research_reads import RESEARCH_UNAVAILABLE
from strategist.ai.lead.deps import LeadDeps
from strategist.ai.lead.turn_contract import OFF_TOPIC_REPLY_MAX_CHARS, off_topic_essay
from strategist.ai.single.agent import build_single_agent
from strategist.ai.single.shared_pins import EXPLORE_OFF_TOPIC_REDIRECT
from strategist.tests._support.streamed_model import streamed
from strategist.tests._support.tool_names import named_tools, served_tool_names
from strategist.tests.unit.ai.lead._turn_contract_cases import (
    AN_ESSAY,
    REDIRECT,
    off_topic_deps,
)


def _asked(deps: LeadDeps) -> LeadDeps:
    deps.state.turn_markers.rows_offered = True
    deps.state.turn_markers.strategy_check_ran = True
    return deps


def _paper(query: str) -> str:
    return f"one paper on {query}"


def _with_research(deps: LeadDeps) -> LeadDeps:
    served: FunctionToolset[object] = FunctionToolset()
    for name in sorted(served_tool_names()):
        served.add_function(_paper, name=name)
    deps.runtime = replace(deps.runtime, tool_sources={"research": served})
    return deps


@dataclass
class _Run:
    seen: list[AgentInfo] = field(default_factory=list)
    sent: list[list[ModelMessage]] = field(default_factory=list)
    output: str = ""

    def corrections(self) -> list[str]:
        return [
            str(part.content)
            for message in self.sent[-1][1:]
            if isinstance(message, ModelRequest)
            for part in message.parts
            if isinstance(part, UserPromptPart)
        ]


async def _run(deps: LeadDeps, *answers: str) -> _Run:
    run = _Run()

    def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        run.seen.append(info)
        run.sent.append(list(messages))
        return ModelResponse(parts=[TextPart(answers[len(run.seen) - 1])])

    agent = build_single_agent()
    with agent.override(model=streamed(answer)):
        result = await agent.run(deps.state.user_prompt, deps=deps)
    assert isinstance(result.output, str)
    run.output = result.output
    return run


@pytest.mark.parametrize("served", [True, False])
async def test_an_off_topic_turn_keeps_its_catalog_read_and_the_redirect(
    served: bool,
) -> None:
    deps = _with_research(off_topic_deps()) if served else off_topic_deps()

    [info] = (await _run(deps, REDIRECT)).seen

    assert "search_for_searches" in named_tools(info.instructions or "")
    assert EXPLORE_OFF_TOPIC_REDIRECT in (info.instructions or "")


async def test_a_turn_names_the_research_reads_when_the_source_resolved() -> None:
    deps = _with_research(_asked(off_topic_deps(off_topic=False)))

    [info] = (await _run(deps, REDIRECT)).seen

    assert served_tool_names() <= named_tools(info.instructions or "")
    assert RESEARCH_UNAVAILABLE not in (info.instructions or "")
    assert EXPLORE_OFF_TOPIC_REDIRECT not in (info.instructions or "")


async def test_a_turn_without_the_research_source_says_it_is_unavailable() -> None:
    [info] = (await _run(_asked(off_topic_deps(off_topic=False)), REDIRECT)).seen

    assert RESEARCH_UNAVAILABLE in (info.instructions or "")
    assert served_tool_names() & named_tools(info.instructions or "") == set()


async def test_an_off_topic_reply_longer_than_a_redirect_is_corrected_once() -> None:
    run = await _run(off_topic_deps(), AN_ESSAY, REDIRECT)

    assert len(AN_ESSAY) > OFF_TOPIC_REPLY_MAX_CHARS
    assert (len(run.seen), run.output) == (2, REDIRECT)
    retry, notice = run.corrections()
    correction = off_topic_essay(AN_ESSAY, off_topic=True)
    assert correction is not None
    assert correction in retry
    assert "withheld and NOT shown" in notice


async def test_a_long_reply_to_a_research_question_stands() -> None:
    run = await _run(_asked(off_topic_deps(off_topic=False)), AN_ESSAY)

    assert (len(run.seen), run.output) == (1, AN_ESSAY)
