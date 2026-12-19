"""Unit tests for the post-reply follow-up prompt generator and merging logic."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
from pydantic_ai.exceptions import UnexpectedModelBehavior
from pydantic_ai.messages import (
    ModelMessage,
    ModelResponse,
    TextPart,
    ToolCallPart,
    UserPromptPart,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel
from veupathdb.domain.strategy import CombineOp

from strategist.ai.capabilities.metering import SpendMeter
from strategist.ai.single import follow_up_generator
from strategist.ai.single.follow_up_generator import (
    FOLLOW_UP_VERDICT,
    FollowUpRequest,
    FollowUpRun,
    generate_follow_up_questions,
    maybe_offer_post_reply_follow_ups,
)
from strategist.domain.follow_ups import FOLLOW_UPS_PART, FollowUpRow, FollowUpRows
from strategist.domain.unread import Unread
from strategist.platform.errors import ProviderNotConfiguredError
from strategist.tests._support.run_context import lead_run_context
from strategist_scripted.models.played import FOLLOW_UP_QUESTION


def _meter() -> SpendMeter:
    return SpendMeter()


def _follow_up_model(
    respond: Callable[[list[ModelMessage], AgentInfo], ModelResponse],
) -> FunctionModel:
    return FunctionModel(respond)


def _add_row(row_id: str, label: str) -> FollowUpRow:
    return FollowUpRow(
        id=row_id,
        label=label,
        kind="add_step",
        search_name="GenesByText",
        operator=CombineOp.INTERSECT,
    )


def _ask_row(row_id: str, label: str) -> FollowUpRow:
    return FollowUpRow(id=row_id, label=label, kind="ask")


async def test_generate_follow_up_questions_cleans_caps_and_dedupes() -> None:
    seen_prompts: list[str] = []

    def _respond(messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
        seen_prompts.extend(
            str(part.content)
            for part in messages[-1].parts
            if isinstance(part, UserPromptPart)
        )
        return ModelResponse(
            parts=[
                ToolCallPart(
                    FOLLOW_UP_VERDICT,
                    {
                        "questions": [
                            "  Pull the Zanghi 2025 gene set for [record:PF3D7_0304600]  ",
                            "pull the Zanghi 2025 gene set for PF3D7_0304600",
                            "A" * 170,
                        ]
                    },
                )
            ]
        )

    meter = _meter()
    out = await generate_follow_up_questions(
        FollowUpRequest(
            user_prompt="Summarize the 4 papers",
            reply="Here are the 4 summaries. Which should I build first?",
            strategy_summary="2 step(s), root=Secretory candidates",
            model_id="anthropic:claude-sonnet-4-6",
            limit=2,
            model_override=_follow_up_model(_respond),
        ),
        meter=meter,
    )

    assert not isinstance(out, Unread)
    assert len(out) == 2
    assert out[0] == "Pull the Zanghi 2025 gene set for PF3D7_0304600"
    assert len(out[1]) == 140
    assert out[1].endswith("...")
    assert "Current strategy: 2 step(s), root=Secretory candidates" in seen_prompts[0]
    assert len(meter.spent) == 1


async def test_generate_follow_up_questions_runs_scripted_model_in_mock_deployment() -> (
    None
):
    out = await generate_follow_up_questions(
        FollowUpRequest(
            user_prompt="Hello",
            reply="Hi there.",
            model_id="mock:explore",
        ),
        meter=_meter(),
    )

    assert out == (FOLLOW_UP_QUESTION,)


async def test_generate_follow_up_questions_resolves_provider_and_handles_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen_providers: list[Any] = []
    missing_provider = "OpenAI"

    def _fake_title_model_id(provider: Any = None) -> str:
        seen_providers.append(provider)
        return "openai:gpt-5-nano"

    def _missing_key(_model_id: str) -> Any:
        raise ProviderNotConfiguredError(missing_provider)

    monkeypatch.setattr(follow_up_generator, "is_mock_deployment", lambda: False)
    monkeypatch.setattr(follow_up_generator, "title_model_id", _fake_title_model_id)
    monkeypatch.setattr(follow_up_generator, "keyed_model", _missing_key)

    unread = await generate_follow_up_questions(
        FollowUpRequest(
            user_prompt="Find genes",
            reply="Found 10 genes.",
            model_id="openai:gpt-5.4",
        ),
        meter=_meter(),
    )

    assert seen_providers == ["openai"]
    assert isinstance(unread, Unread)
    assert "ProviderNotConfiguredError" in unread.reason


async def test_generate_follow_up_questions_returns_unread_on_model_error() -> None:
    failure_msg = "broken response"

    def _bad_model(_messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
        raise UnexpectedModelBehavior(failure_msg)

    out = await generate_follow_up_questions(
        FollowUpRequest(
            user_prompt="Find genes",
            reply="Found 10 genes.",
            model_id="anthropic:claude-sonnet-4-6",
            model_override=_follow_up_model(_bad_model),
        ),
        meter=_meter(),
    )

    assert isinstance(out, Unread)
    assert "follow-up generation failed" in out.reason


async def test_maybe_offer_post_reply_follow_ups_replaces_stale_when_none_offered_this_turn() -> (
    None
):
    ctx = lead_run_context()
    ctx.deps.state.domain.follow_ups = FollowUpRows().replaced_by(
        [_ask_row("r1", "Old question?")]
    )
    emitted: list[Any] = []

    def _model(_messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
        return ModelResponse(
            parts=[
                ToolCallPart(
                    FOLLOW_UP_VERDICT,
                    {"questions": ["Pull Zanghi 2025", "Check orthologs"]},
                )
            ]
        )

    await maybe_offer_post_reply_follow_ups(
        ctx.deps,
        writer=emitted.append,
        reply="I summarized the four candidate papers.",
        run=FollowUpRun(
            model_id="mock:explore",
            meter=_meter(),
            model_override=_follow_up_model(_model),
        ),
    )

    rows = ctx.deps.state.domain.follow_ups.rows
    assert [(r.id, r.kind, r.label) for r in rows] == [
        ("r2", "ask", "Pull Zanghi 2025"),
        ("r3", "ask", "Check orthologs"),
    ]
    assert ctx.deps.state.turn_markers.rows_offered is True
    assert len(emitted) == 1
    assert emitted[0]["chunk"]["type"] == FOLLOW_UPS_PART


async def test_maybe_offer_post_reply_follow_ups_appends_to_main_agent_strategy_changes() -> (
    None
):
    ctx = lead_run_context()
    ctx.deps.state.domain.follow_ups = FollowUpRows().replaced_by(
        [
            _add_row("r1", "Keep those with signal peptide"),
            _add_row("r2", "Keep those expressed in blood stages"),
        ]
    )
    ctx.deps.state.turn_markers.rows_offered = True
    emitted: list[Any] = []

    def _model(_messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
        return ModelResponse(
            parts=[
                ToolCallPart(
                    FOLLOW_UP_VERDICT,
                    {"questions": ["Compare against sporozoites", "Run GO enrichment"]},
                )
            ]
        )

    await maybe_offer_post_reply_follow_ups(
        ctx.deps,
        writer=emitted.append,
        reply="Built the initial screen.",
        run=FollowUpRun(
            model_id="mock:explore",
            meter=_meter(),
            model_override=_follow_up_model(_model),
        ),
    )

    rows = ctx.deps.state.domain.follow_ups.rows
    assert [(r.id, r.kind, r.label) for r in rows] == [
        ("r1", "add_step", "Keep those with signal peptide"),
        ("r2", "add_step", "Keep those expressed in blood stages"),
        ("r3", "ask", "Compare against sporozoites"),
        ("r4", "ask", "Run GO enrichment"),
    ]
    assert len(emitted) == 1


@pytest.mark.parametrize(
    ("halted", "off_topic", "reply", "offered_ask"),
    [
        (True, False, "Please approve.", False),
        (False, True, "Redirect prose.", False),
        (False, False, "   ", False),
        (False, False, "Done.", True),
    ],
)
async def test_maybe_offer_post_reply_follow_ups_skips_ineligible_turns(
    *,
    halted: bool,
    off_topic: bool,
    reply: str,
    offered_ask: bool,
) -> None:
    ctx = lead_run_context()
    ctx.deps.state.turn_markers.off_topic = off_topic
    if offered_ask:
        existing = FollowUpRows().replaced_by([_ask_row("r1", "Already offered?")])
        ctx.deps.state.domain.follow_ups = existing
        ctx.deps.state.turn_markers.rows_offered = True
    emitted: list[Any] = []
    ran = 0

    def _model(_messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
        nonlocal ran
        ran += 1
        return ModelResponse(parts=[TextPart("unused")])

    await maybe_offer_post_reply_follow_ups(
        ctx.deps,
        writer=emitted.append,
        reply=reply,
        run=FollowUpRun(
            model_id="mock:explore",
            meter=_meter(),
            halted=halted,
            model_override=_follow_up_model(_model),
        ),
    )

    assert ran == 0
    assert emitted == []


async def test_generate_follow_up_questions_passes_full_reply_without_truncating() -> (
    None
):
    seen_prompts: list[str] = []
    tail = "CLOSING_CHART_SENTENCE_VISIBLE"
    long_reply = ("Row details. " * 400) + tail

    def _respond(messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
        seen_prompts.extend(
            str(part.content)
            for part in messages[-1].parts
            if isinstance(part, UserPromptPart)
        )
        return ModelResponse(
            parts=[
                ToolCallPart(
                    FOLLOW_UP_VERDICT,
                    {"questions": ["Compare with murine studies"]},
                )
            ]
        )

    out = await generate_follow_up_questions(
        FollowUpRequest(
            user_prompt="Compare all human RNA-seq entries",
            reply=long_reply,
            model_id="openai:gpt-5.4-mini",
            limit=2,
            model_override=_follow_up_model(_respond),
        ),
        meter=_meter(),
    )

    assert out == ("Compare with murine studies",)
    assert seen_prompts == [
        (
            "Researcher's message:\nCompare all human RNA-seq entries\n\n"
            f"Assistant's reply:\n{long_reply}"
        )
    ]
