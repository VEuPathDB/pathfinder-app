"""Withdrawn-prose instruction notice and turn-contract retry heading invariants."""

from __future__ import annotations

from pydantic_ai import RunContext
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)

from strategist.ai.lead.deps import LeadDeps
from strategist.ai.lead.turn_contract import Mismatch, correction_for
from strategist.ai.single.agent import pinned_unshown_prose_notice
from strategist.tests._support.run_context import lead_run_context

_EXPECTED_NOTICE = (
    "Important: draft text you wrote earlier in this turn before a tool "
    "call or validation retry was withheld and NOT shown to the researcher. "
    "Write your complete answer again cleanly in this reply, and never "
    "refer to earlier draft text as already shown or above."
)


def _ctx_with_messages(messages: list[ModelMessage]) -> RunContext[LeadDeps]:
    ctx = lead_run_context()
    return RunContext(
        deps=ctx.deps,
        model=ctx.model,
        usage=ctx.usage,
        messages=messages,
    )


def test_pinned_unshown_prose_notice_ignores_earlier_turns() -> None:
    earlier_turn_only = _ctx_with_messages(
        [
            ModelRequest(parts=[UserPromptPart("turn 1")]),
            ModelResponse(parts=[TextPart("visible answer from turn 1")]),
            ModelRequest(parts=[UserPromptPart("turn 2")]),
            ModelResponse(parts=[TextPart("   ")]),
        ]
    )
    current_turn_with_prose = _ctx_with_messages(
        [
            ModelRequest(parts=[UserPromptPart("turn 1")]),
            ModelResponse(parts=[TextPart("visible answer from turn 1")]),
            ModelRequest(parts=[UserPromptPart("turn 2")]),
            ModelResponse(parts=[TextPart("draft answer on turn 2")]),
        ]
    )

    assert (
        pinned_unshown_prose_notice(earlier_turn_only),
        pinned_unshown_prose_notice(current_turn_with_prose),
    ) == (None, _EXPECTED_NOTICE)


def test_pinned_unshown_prose_notice_fires_after_tool_withdrawn_text() -> None:
    ctx = _ctx_with_messages(
        [
            ModelRequest(parts=[UserPromptPart("summarize papers")]),
            ModelResponse(
                parts=[
                    TextPart("Here are the four paper summaries."),
                    ToolCallPart("suggest_next_steps", {"changes": []}),
                ]
            ),
            ModelRequest(
                parts=[ToolReturnPart("suggest_next_steps", "Stored rows: r1")]
            ),
        ]
    )

    assert pinned_unshown_prose_notice(ctx) == _EXPECTED_NOTICE


def test_pinned_unshown_prose_notice_fires_after_retry_prompt() -> None:
    ctx = _ctx_with_messages(
        [
            ModelRequest(parts=[UserPromptPart("build kinases")]),
            ModelResponse(parts=[TextPart("I built kinases.")]),
            ModelRequest(
                parts=[
                    ToolReturnPart(
                        "check_strategy",
                        "Please verify the strategy.",
                        outcome="retried",
                    )
                ]
            ),
        ]
    )

    assert pinned_unshown_prose_notice(ctx) == _EXPECTED_NOTICE


def test_correction_for_states_draft_reply_was_withheld() -> None:
    msg = correction_for(
        [Mismatch(kind="unmet_request", sentence="Missing organism filter.")]
    )
    assert msg == (
        "Your draft reply was withheld and not shown to the researcher because it "
        "does not match what the turn did. Write your complete reply again:\n\n"
        "Missing organism filter."
    )
