"""Tests that OpenAI turns retain earlier Python stdout across steps of one turn."""

from __future__ import annotations

from dataclasses import replace

from pydantic_ai.messages import (
    ModelRequest,
    ModelResponse,
    NativeToolCallPart,
    NativeToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models.test import TestModel

from strategist.ai.graph._code_execution_stream import format_turn_code_outputs
from strategist.ai.single.agent import pinned_code_outputs
from strategist.tests._support.run_context import lead_run_context


class _IdModel(TestModel):
    def __init__(self, id_value: str) -> None:
        super().__init__()
        self._id_value = id_value

    @property
    def model_id(self) -> str:
        return self._id_value


def _turn_with_output(
    *,
    stdout: str,
    prior_stdout: str | None = None,
    code: str = "# Rank top genes\nprint(30)",
    call_id: str = "ci_1",
) -> list[ModelRequest | ModelResponse]:
    messages: list[ModelRequest | ModelResponse] = []
    if prior_stdout is not None:
        messages.extend(
            [
                ModelRequest(parts=[UserPromptPart(content="Previous turn")]),
                ModelResponse(
                    parts=[
                        NativeToolCallPart(
                            tool_name="code_execution",
                            args={"code": "# Old run\nprint('old')"},
                            tool_call_id="ci_old",
                        ),
                        NativeToolReturnPart(
                            tool_name="code_execution",
                            content={"logs": prior_stdout, "status": "completed"},
                            tool_call_id="ci_old",
                        ),
                    ]
                ),
            ]
        )
    messages.extend(
        [
            ModelRequest(parts=[UserPromptPart(content="Rank these genes")]),
            ModelResponse(
                parts=[
                    NativeToolCallPart(
                        tool_name="code_execution",
                        args={"code": code},
                        tool_call_id=call_id,
                    ),
                    NativeToolReturnPart(
                        tool_name="code_execution",
                        content={"logs": stdout, "status": "completed"},
                        tool_call_id=call_id,
                    ),
                ]
            ),
        ]
    )
    return messages


def test_pinned_code_outputs_only_activates_for_openai_with_code_execution() -> None:
    messages = _turn_with_output(stdout="top=PF3D7_0100100\n")
    ctx = lead_run_context()
    ctx.deps.state.code_execution_enabled = True

    openai_ctx = replace(
        ctx,
        model=_IdModel("openai:gpt-6-luna"),
        messages=messages,
    )
    anthropic_ctx = replace(
        ctx,
        model=_IdModel("anthropic:claude-sonnet-4"),
        messages=messages,
    )
    assert pinned_code_outputs(anthropic_ctx) is None
    pinned = pinned_code_outputs(openai_ctx)
    assert pinned is not None
    assert "### Run 1: Rank top genes" in pinned
    assert "top=PF3D7_0100100" in pinned

    ctx.deps.state.code_execution_enabled = False
    assert pinned_code_outputs(openai_ctx) is None


def test_pinned_code_outputs_skips_prior_turns_and_empty_outputs() -> None:
    messages = _turn_with_output(stdout="   \n", prior_stdout="stale_prior_value")
    ctx = lead_run_context()
    ctx.deps.state.code_execution_enabled = True
    openai_ctx = replace(
        ctx,
        model=_IdModel("openai:gpt-6-luna"),
        messages=messages,
    )

    assert pinned_code_outputs(openai_ctx) is None
    assert format_turn_code_outputs(messages, start=0) is not None
    prior_only = format_turn_code_outputs(messages, start=0)
    assert prior_only is not None
    assert "stale_prior_value" in prior_only


def test_format_turn_code_outputs_truncates_large_stdout() -> None:
    huge = "\n".join(f"row_{i}: value" for i in range(1_200))
    formatted = format_turn_code_outputs(_turn_with_output(stdout=huge), start=0)

    assert formatted is not None
    assert "chars truncated" in formatted
    assert "row_0: value" in formatted
    assert "row_1199: value" in formatted
    assert len(formatted) < 5_000
