"""Every card of a response is held whole and written after the reply it carries."""

from __future__ import annotations

from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict, Field
from pydantic_ai.ui.vercel_ai.response_types import (
    BaseChunk,
    FinishStepChunk,
    ToolApprovalRequestChunk,
    ToolInputAvailableChunk,
    ToolInputDeltaChunk,
    ToolInputErrorChunk,
    ToolInputStartChunk,
    ToolOutputAvailableChunk,
    ToolOutputDeniedChunk,
    ToolOutputErrorChunk,
)

from strategist.ai.graph._lead_card_hold import CardHold
from strategist.ai.lead.proposal import PROPOSAL_TOOL
from strategist.domain.turn_facts import TurnFacts


class _Label(BaseModel):
    model_config = ConfigDict(extra="ignore")
    type: str
    tool_call_id: str = Field(default="", alias="toolCallId")

    def text(self) -> str:
        return f"{self.type}:{self.tool_call_id}"


def _labels(chunks: Sequence[BaseChunk]) -> list[str]:
    return [
        _Label.model_validate(chunk.model_dump(by_alias=True)).text()
        for chunk in chunks
    ]


def _written(hold: CardHold, chunks: Sequence[BaseChunk]) -> list[str]:
    written: list[BaseChunk] = []
    for chunk in chunks:
        written.extend(hold.admit(chunk))
    written.extend(hold.release(TurnFacts(), []))
    return _labels(written)


def _started(call_id: str, tool_name: str) -> ToolInputStartChunk:
    return ToolInputStartChunk(tool_call_id=call_id, tool_name=tool_name)


def _available(call_id: str, tool_name: str) -> ToolInputAvailableChunk:
    return ToolInputAvailableChunk(
        tool_call_id=call_id,
        tool_name=tool_name,
        input={"reply": f"The reply card {call_id} carries."},
    )


def _asked(call_id: str) -> ToolApprovalRequestChunk:
    return ToolApprovalRequestChunk(approval_id=call_id, tool_call_id=call_id)


REPLY = ["text-start:", "text-delta:", "text-end:"]


def _card(call_id: str) -> list[str]:
    return [
        *REPLY,
        f"tool-input-start:{call_id}",
        f"tool-input-available:{call_id}",
        f"tool-approval-request:{call_id}",
    ]


def test_two_cards_of_one_response_are_written_each_after_its_reply() -> None:
    chunks = [
        _started("A", "consult_user"),
        _started("B", PROPOSAL_TOOL),
        _available("A", "consult_user"),
        _available("B", PROPOSAL_TOOL),
        _asked("A"),
        _asked("B"),
        FinishStepChunk(),
    ]

    assert _written(CardHold(), chunks) == [
        "finish-step:",
        *_card("A"),
        *_card("B"),
    ]


def test_a_denied_response_drops_every_card() -> None:
    chunks = [
        _started("A", "consult_user"),
        _started("B", PROPOSAL_TOOL),
        _available("A", "consult_user"),
        _available("B", PROPOSAL_TOOL),
        _asked("A"),
        _asked("B"),
        FinishStepChunk(),
        ToolOutputDeniedChunk(tool_call_id="A"),
        ToolOutputDeniedChunk(tool_call_id="B"),
        _started("C", PROPOSAL_TOOL),
        _available("C", PROPOSAL_TOOL),
        _asked("C"),
        FinishStepChunk(),
    ]

    assert _written(CardHold(), chunks) == [
        "finish-step:",
        "finish-step:",
        *_card("C"),
    ]


def test_a_call_beside_a_card_is_written_at_once() -> None:
    hold = CardHold()
    for chunk in [_started("C", PROPOSAL_TOOL)]:
        assert hold.admit(chunk) == []

    beside = [
        _started("D", "verify_strategy"),
        _available("D", "verify_strategy"),
        _asked("D"),
    ]
    assert [_labels(hold.admit(chunk)) for chunk in beside] == [
        ["tool-input-start:D"],
        ["tool-input-available:D"],
        ["tool-approval-request:D"],
    ]
    assert _written(hold, [_available("C", PROPOSAL_TOOL), _asked("C")]) == [
        *_card("C"),
    ]


def test_a_resumed_run_writes_the_calls_it_re_announces_at_once() -> None:
    hold = CardHold(resumed={"A"})
    announced = [
        _started("A", PROPOSAL_TOOL),
        _available("A", PROPOSAL_TOOL),
        ToolOutputAvailableChunk(tool_call_id="A", output="Accepted."),
    ]

    assert [_labels(hold.admit(chunk)) for chunk in announced] == [
        ["tool-input-start:A"],
        ["tool-input-available:A"],
        ["tool-output-available:A"],
    ]
    assert _written(hold, [FinishStepChunk()]) == ["finish-step:"]


def _cut_off(call_id: str) -> list[BaseChunk]:
    return [
        _started(call_id, "consult_user"),
        ToolInputDeltaChunk(tool_call_id=call_id, input_text_delta='{"reply": "Two re'),
        ToolInputErrorChunk(
            tool_call_id=call_id,
            tool_name="consult_user",
            input={},
            error_text="Invalid JSON: EOF while parsing a string",
        ),
        ToolOutputErrorChunk(
            tool_call_id=call_id,
            error_text="Tool execution was interrupted by an error.",
        ),
    ]


def test_a_refused_card_reaches_the_wire_whole() -> None:
    labels = _written(CardHold(), _cut_off("A"))

    assert [label.split(":")[0] for label in labels] == [
        "tool-input-start",
        "tool-input-delta",
        "tool-input-error",
        "tool-output-error",
    ]
