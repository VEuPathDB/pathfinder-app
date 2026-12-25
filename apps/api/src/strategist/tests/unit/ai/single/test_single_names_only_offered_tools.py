from __future__ import annotations

from dataclasses import dataclass, field, replace

from pydantic_ai.messages import (
    ModelMessage,
    ModelResponse,
    TextPart,
)
from pydantic_ai.models.function import AgentInfo
from pydantic_ai.toolsets import FunctionToolset

from strategist.ai.agents.research_reads import RESEARCH_UNAVAILABLE
from strategist.ai.lead.deps import LeadDeps
from strategist.ai.single.agent import build_single_agent
from strategist.tests._support.run_context import lead_run_context
from strategist.tests._support.streamed_model import streamed
from strategist.tests._support.tool_names import named_tools, served_tool_names

_REPLY = "Done."
_LONG_REPLY = "Signal peptides direct secreted proteins to the ER lumen. " * 12


def _asked() -> LeadDeps:
    deps = lead_run_context(user_prompt="What do signal peptides mark?").deps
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
    output: str = ""


async def _run(deps: LeadDeps, *answers: str) -> _Run:
    run = _Run()

    def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        del messages
        run.seen.append(info)
        return ModelResponse(parts=[TextPart(answers[len(run.seen) - 1])])

    agent = build_single_agent()
    with agent.override(model=streamed(answer)):
        result = await agent.run(deps.state.user_prompt, deps=deps)
    assert isinstance(result.output, str)
    run.output = result.output
    return run


async def test_a_turn_names_the_research_reads_when_the_source_resolved() -> None:
    deps = _with_research(_asked())

    [info] = (await _run(deps, _REPLY)).seen

    assert served_tool_names() <= named_tools(info.instructions or "")
    assert RESEARCH_UNAVAILABLE not in (info.instructions or "")


async def test_a_turn_without_the_research_source_says_it_is_unavailable() -> None:
    [info] = (await _run(_asked(), _REPLY)).seen

    assert RESEARCH_UNAVAILABLE in (info.instructions or "")
    assert served_tool_names() & named_tools(info.instructions or "") == set()


async def test_a_long_reply_to_a_research_question_stands() -> None:
    run = await _run(_asked(), _LONG_REPLY)

    assert (len(run.seen), run.output) == (1, _LONG_REPLY)
