"""Lightweight post-reply follow-up prompt generation on the turn's utility model."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Final

import httpx
from assistant_core.graph.emit import emit_chunk
from assistant_core.models.settings import build_model_settings
from assistant_core.platform.logging import get_logger
from assistant_core.platform.pydantic_base import CamelModel
from assistant_core.platform.types import ModelProvider
from pydantic import ConfigDict, Field
from pydantic_ai import Agent, ToolOutput
from pydantic_ai.exceptions import AgentRunError, UserError
from pydantic_ai.models import Model
from pydantic_ai.usage import UsageLimits

from strategist.ai.capabilities.metering import SpendMeter
from strategist.ai.conversation.title_generator import title_model_id
from strategist.ai.lead.deps import LeadDeps
from strategist.ai.scripted import scripted
from strategist.ai.single.rows import follow_ups_event
from strategist.domain.follow_ups import ROWS_AT_MOST, Question, RowOffer
from strategist.domain.reply_note import as_typed
from strategist.domain.strategy.session import StrategyGraph
from strategist.domain.unread import Unread
from strategist.platform.config import get_settings
from strategist.platform.errors import ProviderKeyError
from strategist.platform.model_keys import is_mock_deployment, keyed_model

logger = get_logger(__name__)

FOLLOW_UP_VERDICT: Final = "suggest_follow_up_questions"
_MAX_QUESTIONS: Final = 2
_MAX_QUESTION_CHARS: Final = 140
_FOLLOW_UP_USAGE_LIMITS: Final = UsageLimits(
    request_limit=2,
    output_tokens_limit=1024,
)

_FOLLOW_UP_INSTRUCTIONS: Final = """\
Suggest 1 or 2 concise, clickable next-turn follow-up prompts for the \
researcher after reading the assistant's reply.

Rules:
- Write every prompt in the RESEARCHER'S own voice as the next message they \
would send (for example, "Pull the Zanghi 2025 gene set", "Check orthologs \
in P. berghei", or "Compare piN/piS across these candidates"). NEVER write an \
assistant question back to the user (never "Which paper should I build \
first?").
- If the reply offered concrete choices, papers, or directions, turn the top \
1-2 options into direct researcher replies picking them.
- If the reply redirects an out-of-scope request, return an empty list.
- Never turn limitation caveats or disclaimers (such as "not guaranteed to be \
X" or "cannot verify Y") into clickable follow-up prompts unless the reply \
explicitly offered X or Y as a doable next step.
- Keep each prompt plain ASCII under 140 characters. Never state gene counts \
or internal tool names."""


class SuggestedFollowUps(CamelModel):
    """Structured output returned by the post-reply follow-up generator."""

    model_config = ConfigDict(frozen=True)

    questions: list[str] = Field(default_factory=list)


@dataclass(frozen=True, slots=True)
class FollowUpRequest:
    """Prompt context and bounds for generating post-reply follow-up rows."""

    user_prompt: str
    reply: str
    model_id: str
    strategy_summary: str | None = None
    limit: int = _MAX_QUESTIONS
    model_override: Model | None = None


@dataclass(frozen=True, slots=True)
class FollowUpRun:
    """Execution context for deciding and metering post-reply follow-ups."""

    model_id: str
    meter: SpendMeter
    halted: bool = False
    model_override: Model | None = None


def _provider_for(model_id: str) -> ModelProvider:
    prefix, sep, _ = model_id.partition(":")
    if sep:
        match prefix:
            case "openai" | "anthropic" | "google":
                return prefix
    return get_settings().default_provider


def _clean_questions(raw_questions: list[str], *, limit: int) -> tuple[Question, ...]:
    cleaned: list[Question] = []
    seen: set[str] = set()
    for raw in raw_questions:
        text = " ".join(as_typed(raw).split()).strip()
        if not text:
            continue
        if len(text) > _MAX_QUESTION_CHARS:
            text = text[: _MAX_QUESTION_CHARS - 3].rstrip() + "..."
        key = text.casefold()
        if key in seen:
            continue
        seen.add(key)
        cleaned.append(text)
        if len(cleaned) >= limit:
            break
    return tuple(cleaned)


def _strategy_summary(graph: StrategyGraph | None) -> str | None:
    if graph is None or not graph.steps:
        return None
    root_id = graph.primary_root_id()
    root = graph.steps.get(root_id) if root_id is not None else None
    label = root.display_label if root is not None else "strategy"
    return f"{len(graph.steps)} step(s), root={label}"


def _follow_up_prompt(request: FollowUpRequest) -> str:
    sections = [
        f"Researcher's message:\n{request.user_prompt.strip()}",
        f"Assistant's reply:\n{request.reply.strip()}",
    ]
    if request.strategy_summary:
        sections.append(f"Current strategy: {request.strategy_summary}")
    return "\n\n".join(sections)


async def generate_follow_up_questions(
    request: FollowUpRequest,
    *,
    meter: SpendMeter,
) -> tuple[Question, ...] | Unread:
    """Generate 1-2 researcher-voiced follow-up prompts on a cheap utility model."""
    capped = min(request.limit, _MAX_QUESTIONS)
    if capped <= 0:
        return ()

    if request.model_override is not None:
        model: Model | str = request.model_override
        resolved_id = "function:follow-up"
        settings = None
    elif is_mock_deployment():
        model = scripted().model()
        resolved_id = "mock:follow-up"
        settings = None
    else:
        resolved = title_model_id(_provider_for(request.model_id))
        if resolved is None:
            return Unread(reason="no follow-up model configured")
        resolved_id = resolved
        try:
            model = keyed_model(resolved_id)
        except ProviderKeyError as exc:
            return Unread(reason=f"follow-up key unavailable: {type(exc).__name__}")
        settings = build_model_settings(resolved_id)

    agent: Agent[None, SuggestedFollowUps] = Agent(
        model,
        output_type=ToolOutput(SuggestedFollowUps, name=FOLLOW_UP_VERDICT),
        instructions=_FOLLOW_UP_INSTRUCTIONS,
        model_settings=settings,
        retries=1,
        name="follow-up-questions",
        defer_model_check=True,
        capabilities=[meter.on(resolved_id)],
    )
    try:
        result = await agent.run(
            _follow_up_prompt(request), usage_limits=_FOLLOW_UP_USAGE_LIMITS
        )
    except (
        AgentRunError,
        UserError,
        ProviderKeyError,
        httpx.HTTPError,
        TimeoutError,
        OSError,
    ) as exc:
        return Unread(reason=f"follow-up generation failed: {type(exc).__name__}")

    return _clean_questions(result.output.questions, limit=capped)


async def maybe_offer_post_reply_follow_ups(
    deps: LeadDeps,
    *,
    writer: Any,
    reply: str,
    run: FollowUpRun,
) -> None:
    """Populate up to 2 researcher-voiced ask rows after the reply finishes."""
    if run.halted or not reply.strip():
        return
    offered_this_turn = deps.state.turn_markers.rows_offered
    if offered_this_turn and any(
        row.kind == "ask" for row in deps.state.domain.follow_ups.rows
    ):
        return
    existing_count = len(deps.state.domain.follow_ups.rows) if offered_this_turn else 0
    room = min(_MAX_QUESTIONS, ROWS_AT_MOST - existing_count)
    if room <= 0:
        return

    generated = await generate_follow_up_questions(
        FollowUpRequest(
            user_prompt=deps.state.user_prompt,
            reply=reply,
            model_id=run.model_id,
            strategy_summary=_strategy_summary(deps.strategy_session.get_graph(None)),
            limit=room,
            model_override=run.model_override,
        ),
        meter=run.meter,
    )
    if isinstance(generated, Unread):
        logger.warning(
            "post-reply follow-up generation skipped",
            reason=generated.reason,
        )
        return
    if not generated:
        return

    if offered_this_turn:
        deps.state.domain.follow_ups = deps.state.domain.follow_ups.appending_questions(
            generated
        )
    else:
        deps.state.domain.follow_ups = deps.state.domain.follow_ups.offered(
            RowOffer(questions=generated)
        )
    deps.state.turn_markers.rows_offered = True
    emit_chunk(writer, follow_ups_event(deps.state.domain.follow_ups))


__all__ = [
    "FOLLOW_UP_VERDICT",
    "FollowUpRequest",
    "FollowUpRun",
    "SuggestedFollowUps",
    "generate_follow_up_questions",
    "maybe_offer_post_reply_follow_ups",
]
