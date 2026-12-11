from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from typing import Any, NoReturn

import pytest
from assistant_core.graph.thread_history import thread_history
from langgraph.runtime import Runtime
from pydantic_ai.exceptions import ModelAPIError
from pydantic_ai.messages import (
    ModelMessage,
    ModelMessagesTypeAdapter,
    ModelRequest,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.usage import UsageLimits

from strategist.ai.graph import explore_node
from strategist.ai.graph.explore_node import make_explore_node
from strategist.ai.graph.state import StrategyDomainState
from strategist.ai.single.agent import build_single_agent
from strategist.ai.single.model import LeadModelContext
from strategist.ai.single.shared_pins import ExploreAgent
from strategist.domain.exchanges import Exchange
from strategist.domain.modes import SINGLE_PHASE
from strategist.tests._support.explore_turns import (
    explore_state,
    run_explore,
)
from strategist.tests._support.run_context import turn_runtime
from strategist.tests.unit.ai._single_turns import held_strategy
from strategist.tests.unit.ai.graph._thread_turns import (
    ASKED,
    OVERVIEW,
    PAPER,
    QUESTIONS,
    Played,
    Reads,
    called,
    next_turn,
    overview_call,
    play_turns,
    read_turns,
    returned,
    stored_of,
    texts,
)
from strategist_scripted.models.measured import SCRIPTED_SUMMARY

_UNAVAILABLE = "function:unavailable"
_CONVERSATION = "## The conversation so far"
_ROWS: dict[str, Any] = {
    "changes": [
        {"label": f"Drop step {step}", "kind": "remove_step", "target_step_id": step}
        for step in ("a", "b")
    ],
    "questions": QUESTIONS,
    "offer_finish": False,
}


@pytest.fixture
def played(monkeypatch: pytest.MonkeyPatch) -> Played:
    return play_turns(monkeypatch)


@pytest.fixture
def reads(monkeypatch: pytest.MonkeyPatch, played: Played) -> Reads:
    return read_turns(monkeypatch, played)


@pytest.mark.foreign_tool_names("the turn runs on a toolset of test reads")
async def test_a_second_turn_sees_the_first_turns_results(
    played: Played, reads: Reads
) -> None:
    played.play(overview_call("t1-c1"), ASKED)
    first = await run_explore(explore_state("Which searches find signal peptides?"))
    played.play(ASKED)

    await run_explore(next_turn("What does that search take?", first))

    [overview] = [
        part
        for message in played.opened(1)
        if isinstance(message, ModelRequest)
        for part in message.parts
        if isinstance(part, ToolReturnPart) and part.tool_call_id == "t1-c1"
    ]
    assert (reads.calls, overview.content) == (
        1,
        "Genest1-c1 takes organism and signalp_version",
    )


@pytest.mark.foreign_tool_names("the turn runs on a toolset of test reads")
async def test_continue_after_the_limit_resumes(
    played: Played, reads: Reads, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        explore_node, "lead_usage_limits", lambda: UsageLimits(tool_calls_limit=2)
    )
    played.play(*(overview_call(f"t1-c{n}") for n in (1, 2, 3)))
    first = await run_explore(explore_state("Rank the vaccine candidates"))
    played.play(ASKED)

    await run_explore(next_turn("continue", first))

    assert (reads.calls, returned(played.opened(1))) == (2, ["t1-c1", "t1-c2"])


@pytest.mark.foreign_tool_names("the turn runs on a toolset of test reads")
async def test_an_interrupted_turn_keeps_its_settled_work(
    played: Played, reads: Reads
) -> None:
    reads.hold_at = 3
    played.play(*(overview_call(f"t1-c{n}") for n in (1, 2, 3)))
    turn = asyncio.create_task(run_explore(explore_state("Rank the candidates")))
    await reads.held.wait()

    turn.cancel()
    stored = stored_of(await turn)

    assert (returned(stored), called(stored)) == (
        ["t1-c1", "t1-c2"],
        [OVERVIEW, OVERVIEW],
    )
    assert isinstance(stored[-1], ModelRequest)


@pytest.mark.foreign_tool_names("the turn runs on a toolset of test reads")
async def test_a_turn_interrupted_before_anything_settled_keeps_its_prompt(
    played: Played, reads: Reads
) -> None:
    reads.hold_at = 1
    played.play(overview_call("t1-c1"))
    turn = asyncio.create_task(run_explore(explore_state("Rank the candidates")))
    await reads.held.wait()

    turn.cancel()
    [asked] = stored_of(await turn)

    assert isinstance(asked, ModelRequest)
    assert [type(part) for part in asked.parts] == [UserPromptPart]
    assert texts([asked]) == "Rank the candidates"


@pytest.mark.foreign_tool_names("the turn runs on a toolset of test reads")
async def test_a_turn_stopped_at_its_limit_before_anything_settled_keeps_its_prompt(
    played: Played, reads: Reads, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        explore_node, "lead_usage_limits", lambda: UsageLimits(tool_calls_limit=0)
    )
    played.play(overview_call("t1-c1"))

    [asked, stopped] = stored_of(
        await run_explore(explore_state("Rank the candidates"))
    )

    assert (reads.calls, texts([asked])) == (0, "Rank the candidates")
    assert isinstance(stopped, ModelResponse)
    assert "I stopped this turn at its budget of 0 tool calls" in texts([stopped])


@pytest.mark.foreign_tool_names("the turn runs on a toolset of test reads")
async def test_the_next_turn_reads_where_the_limit_stopped_it(
    played: Played, reads: Reads, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        explore_node, "lead_usage_limits", lambda: UsageLimits(tool_calls_limit=1)
    )
    played.play(*(overview_call(f"t1-c{n}") for n in (1, 2)))
    first = await run_explore(explore_state("Rank the vaccine candidates"))
    played.play(ASKED)

    await run_explore(next_turn("continue", first))

    opened = played.opened(1)
    stop = next(m for m in reversed(opened) if isinstance(m, ModelResponse))
    assert (reads.calls, called([stop])) == (1, [])
    assert "I stopped this turn at its budget of 1 tool calls" in texts([stop])


async def test_a_failed_turn_keeps_no_prompt(
    played: Played, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(explore_node, "resolve_explore_model_context", _failing)

    assert stored_of(await run_explore(explore_state("Rank the candidates"))) == []


def _unavailable(messages: list[ModelMessage], info: AgentInfo) -> NoReturn:
    del messages, info
    raise ModelAPIError(_UNAVAILABLE, "the provider is unavailable")


async def _unavailable_stream(
    messages: list[ModelMessage], info: AgentInfo
) -> AsyncIterator[str]:
    _unavailable(messages, info)
    yield ""


def _failing(agent: ExploreAgent, **_settings: object) -> LeadModelContext:
    model = FunctionModel(_unavailable, stream_function=_unavailable_stream)
    return LeadModelContext(
        override=agent.override(model=model),
        model_id=_UNAVAILABLE,
        reasoning_effort=None,
    )


_BUILD = "build_strategy"
_BUILT = ModelMessagesTypeAdapter.dump_json(
    [
        ModelRequest(parts=[UserPromptPart("Build a kinase strategy")]),
        ModelResponse(parts=[ToolCallPart(_BUILD, {"steps": []}, "b1")]),
        ModelRequest(parts=[ToolReturnPart(_BUILD, "Built 3 steps.", "b1")]),
        ModelResponse(parts=[TextPart("Built.")]),
    ]
).decode()


_FOREIGN = "propose_readings"
_FOREIGN_HISTORY = ModelMessagesTypeAdapter.dump_json(
    [
        ModelRequest(parts=[UserPromptPart("Compare the signal peptide counts")]),
        ModelResponse(parts=[ToolCallPart(_FOREIGN, {"readings": []}, "p1")]),
        ModelRequest(parts=[ToolReturnPart(_FOREIGN, "Counted 2 plans.", "p1")]),
        ModelResponse(parts=[TextPart("Proposed.")]),
    ]
).decode()


async def test_foreign_calls_in_stored_history_render_as_text(
    played: Played, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(explore_node, "resolve_explore_model_context", played.seat())
    state = explore_state(
        "Go on with the first one", thread_messages_json=_FOREIGN_HISTORY
    )

    played.play(ToolCallPart("suggest_next_steps", _ROWS, tool_call_id="rows"))
    await make_explore_node(build_agent=build_single_agent, phase=SINGLE_PHASE)(
        state.model_copy(update={"mode": "build"}),
        runtime=Runtime(
            context=turn_runtime(
                user_id=state.user_id, strategy_session=held_strategy()
            )
        ),
    )

    sent = played.opened(0)
    assert (
        called(thread_history(_FOREIGN_HISTORY) or []).count(_FOREIGN),
        called(sent).count(_FOREIGN),
        texts(sent).count(f"Called {_FOREIGN} with"),
    ) == (1, 0, 1)


async def test_the_instructions_hold_no_conversation_section(
    played: Played, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(explore_node, "resolve_explore_model_context", played.seat())
    said = StrategyDomainState(
        exchanges=[Exchange(said="Find kinases", reply="I found 40 kinases.")]
    )
    state = explore_state("Narrow it down", domain=said)
    played.play(ToolCallPart("suggest_next_steps", _ROWS, tool_call_id="rows"))
    await make_explore_node(build_agent=build_single_agent, phase=SINGLE_PHASE)(
        state.model_copy(update={"mode": "build"}),
        runtime=Runtime(
            context=turn_runtime(
                user_id=state.user_id, strategy_session=held_strategy()
            )
        ),
    )

    assert [seen.count(_CONVERSATION) for seen in played.instructions] == [0, 0]


@pytest.mark.foreign_tool_names("the turn runs on a toolset of test reads")
async def test_the_latest_message_reaches_every_request_past_compaction(
    played: Played, reads: Reads, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(explore_node, "compaction_target", lambda _model_id: 5_500)
    played.play(ASKED)
    first = await run_explore(explore_state("Find kinases in falciparum"))
    played.play(
        *(ToolCallPart(PAPER, {"paper_id": f"p{n}"}, f"t2-p{n}") for n in range(8)),
        ASKED,
    )

    await run_explore(next_turn("Narrow them to blood stage", first))

    second = range(played.starts[1], len(played.sent))
    assert [
        "Narrow them to blood stage" in texts(played.sent[n]) + played.instructions[n]
        for n in second
    ] == [True] * len(second)
    assert SCRIPTED_SUMMARY in str(played.sent[-1])
