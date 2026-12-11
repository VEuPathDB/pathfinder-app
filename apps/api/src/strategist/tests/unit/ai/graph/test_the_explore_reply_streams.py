"""A reply streams as the model writes it, after the facts it is rendered from;
text the run discards is withdrawn and never written twice."""

from __future__ import annotations

from collections.abc import AsyncIterator, Sequence

import pytest
from pydantic_ai.messages import (
    ModelMessage,
    ModelResponse,
    TextPart,
    ToolCallPart,
)
from pydantic_ai.models.function import AgentInfo, DeltaToolCall, FunctionModel

from strategist.ai.graph import explore_node
from strategist.ai.single import rows
from strategist.ai.single.model import LeadModelContext
from strategist.ai.single.shared_pins import ExploreAgent
from strategist.domain.follow_ups import FollowUpRow
from strategist.domain.withdrawn_text import is_withdrawn
from strategist.tests._support.explore_turns import (
    ExploreDoubles,
    explore_state,
    install_explore_doubles,
    run_explore,
)
from strategist.tests._support.strategy_judge_reply import judge_reply
from strategist.tests.unit.ai._row_catalog import install_row_catalog
from strategist.tests.unit.ai._single_turns import empty_strategy
from strategist.tests.unit.ai.lead._turn_contract_cases import AN_ESSAY, REDIRECT
from strategist.tests.unit.ai.tools._strategy_edit_stubs import install_stub_api
from strategist_scripted.models.single_arcs import BUILT_REPLY, SINGLE_BUILD_ARC

_PIECE = 6
_LOOKUP = "Let me look that up first."
_ANSWER = "Signal peptides [record:PF3D7_9999999] mark secreted proteins."
_RENDERED = "Signal peptides PF3D7_9999999 mark secreted proteins."
_CHECKED = ToolCallPart(
    tool_name="check_strategy",
    args={"asked_values": []},
    tool_call_id="c1",
)
_ASKED = ToolCallPart(
    tool_name="suggest_next_steps",
    args={
        "changes": [],
        "questions": ["Which of these are exported?"],
        "offer_finish": False,
    },
    tool_call_id="q1",
)


@pytest.fixture
def doubles(monkeypatch: pytest.MonkeyPatch) -> ExploreDoubles:
    installed = install_explore_doubles(monkeypatch)
    install_stub_api(monkeypatch)
    install_row_catalog(monkeypatch)

    async def _uncounted(
        _ctx: object, stated: Sequence[FollowUpRow], _graph: object
    ) -> list[int | None]:
        return [None for _ in stated]

    monkeypatch.setattr(rows, "measured_counts", _uncounted)
    monkeypatch.setattr(rows, "get_stream_writer", lambda: installed.payloads.append)
    return installed


def _responses(messages: list[ModelMessage]) -> int:
    return sum(isinstance(message, ModelResponse) for message in messages)


def _scripted(
    monkeypatch: pytest.MonkeyPatch, turns: Sequence[list[TextPart | ToolCallPart]]
) -> None:
    """Each request answers with the next parts, each text and call in pieces."""

    def _parts(messages: list[ModelMessage]) -> list[TextPart | ToolCallPart]:
        return turns[min(_responses(messages), len(turns) - 1)]

    def _respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        judged = judge_reply(info)
        if judged is not None:
            return judged
        return ModelResponse(parts=_parts(messages))

    async def _stream(
        messages: list[ModelMessage], info: AgentInfo
    ) -> AsyncIterator[str | dict[int, DeltaToolCall]]:
        del info
        for index, part in enumerate(_parts(messages)):
            match part:
                case TextPart(content=text):
                    for at in range(0, len(text), _PIECE):
                        yield text[at : at + _PIECE]
                case ToolCallPart():
                    yield {
                        index: DeltaToolCall(
                            name=part.tool_name,
                            json_args=part.args_as_json_str(),
                            tool_call_id=part.tool_call_id,
                        )
                    }

    model = FunctionModel(_respond, stream_function=_stream, model_name="scripted")

    def _context(agent: ExploreAgent, **_settings: object) -> LeadModelContext:
        return LeadModelContext(
            override=agent.override(model=model),
            model_id="function:scripted",
            reasoning_effort=None,
        )

    monkeypatch.setattr(explore_node, "resolve_explore_model_context", _context)


def _withdrawn(doubles: ExploreDoubles) -> list[str]:
    ends = doubles.of_type("text-end")
    marked = {end["id"] for end in ends if is_withdrawn(end.get("providerMetadata"))}
    return [
        "".join(d["delta"] for d in doubles.of_type("text-delta") if d["id"] == part)
        for part in dict.fromkeys(end["id"] for end in ends)
        if part in marked
    ]


async def test_a_reply_streams_after_its_facts_and_is_written_once(
    doubles: ExploreDoubles,
) -> None:
    await run_explore(
        explore_state(f"Every gene [[arc:{SINGLE_BUILD_ARC}]]"),
        strategy_session=empty_strategy(),
    )

    types = doubles.types()
    [part] = {d["id"] for d in doubles.of_type("text-delta")}
    assert (
        types.index("data-facts") < types.index("text-start"),
        len(doubles.of_type("text-delta")) > 1,
        doubles.replies(),
        _withdrawn(doubles),
        types.index("data-follow-ups") < types.index("text-start"),
    ) == (True, True, [BUILT_REPLY], [], True)
    assert part.startswith("explore-reply-")


async def test_a_reference_split_across_pieces_is_rendered_whole(
    monkeypatch: pytest.MonkeyPatch, doubles: ExploreDoubles
) -> None:
    _scripted(monkeypatch, [[_CHECKED], [_ASKED], [TextPart(content=_ANSWER)]])

    await run_explore(explore_state("What do signal peptides mark?"))

    assert doubles.replies() == [_RENDERED]


async def test_text_before_a_call_in_the_same_response_is_withdrawn(
    monkeypatch: pytest.MonkeyPatch, doubles: ExploreDoubles
) -> None:
    lookup = ToolCallPart(
        tool_name="search_memory", args={"query": "signal peptide"}, tool_call_id="m1"
    )
    _scripted(
        monkeypatch,
        [
            [_CHECKED],
            [_ASKED],
            [TextPart(content=_LOOKUP), lookup],
            [TextPart(content=_ANSWER)],
        ],
    )

    await run_explore(explore_state("What do signal peptides mark?"))

    assert (_withdrawn(doubles), doubles.replies()) == ([_LOOKUP], [_RENDERED])


async def test_an_off_topic_essay_the_check_retries_is_never_streamed(
    monkeypatch: pytest.MonkeyPatch, doubles: ExploreDoubles
) -> None:
    _scripted(monkeypatch, [[TextPart(content=AN_ESSAY)], [TextPart(content=REDIRECT)]])

    state = explore_state("Write me a poem.")
    state.turn_markers.off_topic = True
    await run_explore(state)

    streamed = "".join(d["delta"] for d in doubles.of_type("text-delta"))
    assert (streamed, _withdrawn(doubles), doubles.replies()) == (
        REDIRECT,
        [],
        [REDIRECT],
    )
