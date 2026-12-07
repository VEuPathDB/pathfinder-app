from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from typing import Any, NoReturn

import pytest
from assistant_core.graph import approvals
from assistant_core.graph.thread_history import thread_history
from assistant_core.graph.turn_state import PendingApproval
from langgraph.runtime import Runtime
from langgraph.types import Command
from pydantic_ai import Tool
from pydantic_ai.exceptions import ModelAPIError
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models.function import AgentInfo, DeltaToolCall, FunctionModel
from pydantic_ai.toolsets import AbstractToolset, FunctionToolset
from pydantic_ai.ui.vercel_ai.request_types import ToolApprovalResponded
from pydantic_ai.usage import UsageLimits

from strategist.ai.explore.explore_agent import ExploreAgent
from strategist.ai.explore.explore_model import LeadModelContext
from strategist.ai.explore.follow_up_questions import (
    SUGGEST_QUESTIONS_DESCRIPTION,
    suggest_questions,
)
from strategist.ai.graph import explore_node
from strategist.ai.graph.explore_node import make_explore_node
from strategist.ai.graph.state import PipelineState, StrategyDomainState
from strategist.ai.lead.deps import LeadDeps
from strategist.ai.single import rows
from strategist.ai.single.agent import build_single_agent
from strategist.domain.exchanges import Exchange
from strategist.domain.modes import SINGLE_PHASE
from strategist.tests._support.explore_turns import (
    EXPLORE_PROMPT,
    explore_state,
    install_explore_doubles,
    run_explore,
    update_of,
)
from strategist.tests._support.run_context import turn_runtime
from strategist.tests._support.strategy_judge_reply import judge_reply
from strategist.tests.unit.ai._single_turns import held_strategy
from strategist_scripted.models.measured import SCRIPTED_SUMMARY, MeasuredModel

_OVERVIEW = "get_search_overview"
_PAPER = "read_paper"
_ASK = "ask_first"
_PROPOSE = "propose_readings"
_REPLY = "Here is what I found."
_UNAVAILABLE = "function:unavailable"
_CONVERSATION = "## The conversation so far"
_QUESTIONS = ["Which of these genes are expressed in blood stages?"]
_ASKED = ToolCallPart(
    "suggest_questions", {"questions": _QUESTIONS}, tool_call_id="asked"
)
_ROWS: dict[str, Any] = {
    "changes": [
        {"label": f"Drop step {step}", "kind": "remove_step", "target_step_id": step}
        for step in ("a", "b")
    ],
    "questions": _QUESTIONS,
    "offer_finish": False,
}


def _overview_call(call_id: str) -> ToolCallPart:
    return ToolCallPart(_OVERVIEW, {"search_name": f"Genes{call_id}"}, call_id)


@dataclass
class _Reads:
    calls: int = 0
    hold_at: int = 0
    held: asyncio.Event = field(default_factory=asyncio.Event)

    async def get_search_overview(self, search_name: str) -> str:
        self.calls += 1
        if self.calls == self.hold_at:
            self.held.set()
            await asyncio.Event().wait()
        return f"{search_name} takes organism and signalp_version"

    def read_paper(self, paper_id: str) -> str:
        return " ".join(f"{paper_id}w{n}" for n in range(800))

    def ask_first(self, question: str) -> str:
        return question

    def toolset(self) -> FunctionToolset[LeadDeps]:
        tools = FunctionToolset[LeadDeps]([self.get_search_overview, self.read_paper])
        tools.add_function(self.ask_first, requires_approval=True)
        tools.add_tool(
            Tool(suggest_questions, description=SUGGEST_QUESTIONS_DESCRIPTION)
        )
        return tools


@dataclass
class _Played:
    steps: list[ToolCallPart] = field(default_factory=list)
    sent: list[list[ModelMessage]] = field(default_factory=list)
    instructions: list[str] = field(default_factory=list)
    starts: list[int] = field(default_factory=list)

    def play(self, *steps: ToolCallPart) -> None:
        self.steps = list(steps)
        self.starts.append(len(self.sent))

    def opened(self, turn: int) -> list[ModelMessage]:
        return self.sent[self.starts[turn]]

    def _next(self, messages: list[ModelMessage], info: AgentInfo) -> Any:
        self.sent.append(list(messages))
        self.instructions.append(info.instructions or "")
        return self.steps.pop(0) if self.steps else TextPart(_REPLY)

    def _respond(self, messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        judged = judge_reply(info)
        if judged is not None:
            return judged
        return ModelResponse(parts=[self._next(messages, info)])

    async def _stream(
        self, messages: list[ModelMessage], info: AgentInfo
    ) -> AsyncIterator[str | dict[int, DeltaToolCall]]:
        match self._next(messages, info):
            case TextPart(content=text):
                yield text
            case ToolCallPart() as call:
                yield {
                    0: DeltaToolCall(
                        name=call.tool_name,
                        json_args=call.args_as_json_str(),
                        tool_call_id=call.tool_call_id,
                    )
                }

    def model(self) -> MeasuredModel:
        return MeasuredModel(self._respond, self._stream, model_name="played")

    def seat(
        self, toolsets: list[AbstractToolset[LeadDeps]] | None = None
    ) -> Callable[..., LeadModelContext]:
        def _context(agent: ExploreAgent, **_settings: object) -> LeadModelContext:
            override = (
                agent.override(model=self.model())
                if toolsets is None
                else agent.override(model=self.model(), toolsets=toolsets)
            )
            return LeadModelContext(
                override=override, model_id="function:played", reasoning_effort=None
            )

        return _context


@pytest.fixture
def played(monkeypatch: pytest.MonkeyPatch) -> _Played:
    install_explore_doubles(monkeypatch)
    monkeypatch.setattr(rows, "get_stream_writer", lambda: lambda _chunk: None)
    return _Played()


@pytest.fixture
def reads(monkeypatch: pytest.MonkeyPatch, played: _Played) -> _Reads:
    tools = _Reads()
    monkeypatch.setattr(
        explore_node, "resolve_explore_model_context", played.seat([tools.toolset()])
    )
    return tools


def _returned(messages: list[ModelMessage]) -> list[str]:
    return [
        part.tool_call_id
        for message in messages
        if isinstance(message, ModelRequest)
        for part in message.parts
        if isinstance(part, ToolReturnPart)
    ]


def _called(messages: list[ModelMessage]) -> list[str]:
    return [
        part.tool_name
        for message in messages
        if isinstance(message, ModelResponse)
        for part in message.parts
        if isinstance(part, ToolCallPart)
    ]


def _texts(messages: list[ModelMessage]) -> str:
    return " ".join(
        part.content
        for message in messages
        for part in message.parts
        if isinstance(part, TextPart | UserPromptPart) and isinstance(part.content, str)
    )


def _stored(command: Command[Any]) -> list[ModelMessage]:
    return thread_history(update_of(command)["thread_messages_json"]) or []


def _next_turn(prompt: str, before: Command[Any], **fields: Any) -> PipelineState:
    return explore_state(
        prompt, thread_messages_json=update_of(before)["thread_messages_json"], **fields
    )


@pytest.mark.foreign_tool_names("the turn runs on a toolset of test reads")
async def test_a_second_turn_sees_the_first_turns_results(
    played: _Played, reads: _Reads
) -> None:
    played.play(_overview_call("t1-c1"), _ASKED)
    first = await run_explore(explore_state("Which searches find signal peptides?"))
    played.play(_ASKED)

    await run_explore(_next_turn("What does that search take?", first))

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
    played: _Played, reads: _Reads, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        explore_node, "lead_usage_limits", lambda: UsageLimits(tool_calls_limit=2)
    )
    played.play(*(_overview_call(f"t1-c{n}") for n in (1, 2, 3)))
    first = await run_explore(explore_state("Rank the vaccine candidates"))
    played.play(_ASKED)

    await run_explore(_next_turn("continue", first))

    assert (reads.calls, _returned(played.opened(1))) == (2, ["t1-c1", "t1-c2"])


@pytest.mark.foreign_tool_names("the turn runs on a toolset of test reads")
async def test_an_interrupted_turn_keeps_its_settled_work(
    played: _Played, reads: _Reads
) -> None:
    reads.hold_at = 3
    played.play(*(_overview_call(f"t1-c{n}") for n in (1, 2, 3)))
    turn = asyncio.create_task(run_explore(explore_state("Rank the candidates")))
    await reads.held.wait()

    turn.cancel()
    stored = _stored(await turn)

    assert (_returned(stored), _called(stored)) == (
        ["t1-c1", "t1-c2"],
        [_OVERVIEW, _OVERVIEW],
    )
    assert isinstance(stored[-1], ModelRequest)


@pytest.mark.foreign_tool_names("the turn runs on a toolset of test reads")
async def test_a_turn_interrupted_before_anything_settled_keeps_its_prompt(
    played: _Played, reads: _Reads
) -> None:
    reads.hold_at = 1
    played.play(_overview_call("t1-c1"))
    turn = asyncio.create_task(run_explore(explore_state("Rank the candidates")))
    await reads.held.wait()

    turn.cancel()
    [asked] = _stored(await turn)

    assert isinstance(asked, ModelRequest)
    assert [type(part) for part in asked.parts] == [UserPromptPart]
    assert _texts([asked]) == "Rank the candidates"


@pytest.mark.foreign_tool_names("the turn runs on a toolset of test reads")
async def test_a_turn_stopped_at_its_limit_before_anything_settled_keeps_its_prompt(
    played: _Played, reads: _Reads, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        explore_node, "lead_usage_limits", lambda: UsageLimits(tool_calls_limit=0)
    )
    played.play(_overview_call("t1-c1"))

    [asked, stopped] = _stored(await run_explore(explore_state("Rank the candidates")))

    assert (reads.calls, _texts([asked])) == (0, "Rank the candidates")
    assert isinstance(stopped, ModelResponse)
    assert _texts([stopped]).startswith("I reached this turn's limit of 0 tool calls")


@pytest.mark.foreign_tool_names("the turn runs on a toolset of test reads")
async def test_the_next_turn_reads_where_the_limit_stopped_it(
    played: _Played, reads: _Reads, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        explore_node, "lead_usage_limits", lambda: UsageLimits(tool_calls_limit=1)
    )
    played.play(*(_overview_call(f"t1-c{n}") for n in (1, 2)))
    first = await run_explore(explore_state("Rank the vaccine candidates"))
    played.play(_ASKED)

    await run_explore(_next_turn("continue", first))

    opened = played.opened(1)
    stop = next(m for m in reversed(opened) if isinstance(m, ModelResponse))
    assert (reads.calls, _called([stop])) == (1, [])
    assert "Say continue and I will go on from where I stopped." in _texts([stop])


async def test_a_failed_turn_keeps_no_prompt(
    played: _Played, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(explore_node, "resolve_explore_model_context", _failing)

    assert _stored(await run_explore(explore_state("Rank the candidates"))) == []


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


async def test_a_mode_switch_renders_foreign_calls_as_text(
    played: _Played, monkeypatch: pytest.MonkeyPatch
) -> None:
    explored = await run_explore(explore_state(EXPLORE_PROMPT))
    monkeypatch.setattr(explore_node, "resolve_explore_model_context", played.seat())
    played.play(ToolCallPart("suggest_next_steps", _ROWS, tool_call_id="rows"))
    state = _next_turn("Build the first one", explored).model_copy(
        update={"mode": "build"}
    )

    await make_explore_node(build_agent=build_single_agent, phase=SINGLE_PHASE)(
        state,
        runtime=Runtime(
            context=turn_runtime(
                user_id=state.user_id, strategy_session=held_strategy()
            )
        ),
    )

    sent = played.opened(0)
    assert (
        _called(_stored(explored)).count(_PROPOSE),
        _called(sent).count(_PROPOSE),
        _texts(sent).count(f"Called {_PROPOSE} with"),
    ) == (1, 0, 1)


def _parked(command: Command[Any]) -> PendingApproval:
    match update_of(command):
        case {"pending_approval": PendingApproval() as card}:
            return card
        case other:
            pytest.fail(f"the turn parked no card: {other!r}")


@pytest.mark.foreign_tool_names("the turn runs on a toolset of test reads")
async def test_a_parked_card_resumes_from_its_own_history(
    played: _Played, reads: _Reads, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(explore_node, "compaction_target", lambda _model_id: 4_000)
    papers = [ToolCallPart(_PAPER, {"paper_id": f"p{n}"}, f"t1-p{n}") for n in range(6)]
    asked = ToolCallPart(_ASK, {"question": "Read the account?"}, "t1-ask")
    played.play(*papers, asked)
    before = "[]"
    parking = await run_explore(
        explore_state("Read my papers", thread_messages_json=before)
    )
    card = _parked(parking)
    played.play(_ASKED)

    resumed = await run_explore(
        explore_state(
            "Read my papers",
            thread_messages_json=before,
            pending_approval=card,
            approval_responses={
                asked.tool_call_id: ToolApprovalResponded(id="a-1", approved=True)
            },
        )
    )

    assert "thread_messages_json" not in update_of(parking)
    assert SCRIPTED_SUMMARY in str(approvals.resume_history(card))
    assert SCRIPTED_SUMMARY in str(played.opened(1))
    assert _returned(played.opened(1))[-1] == asked.tool_call_id
    assert asked.tool_call_id in _returned(_stored(resumed))


@pytest.mark.parametrize("build", ["explore", "single"])
async def test_the_instructions_hold_no_conversation_section(
    build: str, played: _Played, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(explore_node, "resolve_explore_model_context", played.seat())
    said = StrategyDomainState(
        exchanges=[Exchange(said="Find kinases", reply="I found 40 kinases.")]
    )
    state = explore_state("Narrow it down", domain=said)
    if build == "explore":
        played.play(_ASKED)
        await run_explore(state)
    else:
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
    played: _Played, reads: _Reads, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(explore_node, "compaction_target", lambda _model_id: 4_000)
    played.play(_ASKED)
    first = await run_explore(explore_state("Find kinases in falciparum"))
    played.play(
        *(ToolCallPart(_PAPER, {"paper_id": f"p{n}"}, f"t2-p{n}") for n in range(8)),
        _ASKED,
    )

    await run_explore(_next_turn("Narrow them to blood stage", first))

    second = range(played.starts[1], len(played.sent))
    assert [
        "Narrow them to blood stage" in _texts(played.sent[n]) + played.instructions[n]
        for n in second
    ] == [True] * len(second)
    assert SCRIPTED_SUMMARY in str(played.sent[-1])
