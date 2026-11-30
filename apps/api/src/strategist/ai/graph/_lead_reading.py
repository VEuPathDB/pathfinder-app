"""The researcher's words of this turn, read before the Lead runs into the intent
the turn is held to."""

from __future__ import annotations

from pydantic_ai.exceptions import UnexpectedModelBehavior
from pydantic_ai.messages import BinaryContent, UserContent
from pydantic_ai.ui.vercel_ai.request_types import FileUIPart

from strategist.ai.capabilities.metering import SpendMeter
from strategist.ai.graph._lead_capture import LeadRunCapture, absorb_outside_spend
from strategist.ai.graph.read_ahead import ReadAhead
from strategist.ai.graph.runtime import Context
from strategist.ai.graph.state import PipelineState
from strategist.ai.lead.held_intent import hold_the_intent
from strategist.ai.lead.intent import UserIntent
from strategist.ai.lead.message_intent import flagged_intent, intent_of
from strategist.ai.lead.message_reader import ReaderInput, read_flags, read_message
from strategist.ai.lead.sub_agent_stops import (
    answer_refusal,
    spent_its_output_retries,
)
from strategist.ai.lead.sub_agent_tools import LeadDeps
from strategist.ai.scripted import scripted
from strategist.domain.exchanges import exchanges_text
from strategist.domain.message_reading import Flag
from strategist.domain.strategy.requirement_reports import numbered_requirements
from strategist.domain.strategy.session import StrategyGraph, StrategySession
from strategist.platform.model_keys import is_mock_deployment, keyed_model
from strategist.services.strategies.organism_params import listed_organisms
from strategist.services.strategies.record_classes import record_class_names

_EXPLORE_FLAGS: tuple[Flag, ...] = ("off_topic",)


class MessageNotReadError(Exception):
    def __init__(self, refusal: str) -> None:
        self.refusal = refusal
        super().__init__(refusal)


def _words(state: PipelineState, *, new_message: bool) -> str | None:
    if new_message:
        return state.user_prompt or None
    notes = [
        answer.note
        for answers in state.user_question_answers.values()
        for answer in answers
        if answer.note
    ]
    return "\n".join(notes) or None


def _strategy(graph: StrategyGraph | None) -> tuple[str, list[str]]:
    if graph is None or not graph.steps:
        return "(no strategy yet)", []
    steps = [
        f"{step.id}: {step.display_label}"
        + (
            f" ({step.operator.value} of {', '.join(step.input_ids())})"
            if step.operator is not None
            else ""
        )
        for step in graph.steps.values()
    ]
    return f"{graph.name}: {len(steps)} steps", steps


def _files(state: PipelineState) -> list[UserContent]:
    content = state.user_content
    return (
        []
        if isinstance(content, str)
        else [part for part in content if isinstance(part, BinaryContent)]
    )


def _reader_input(
    state: PipelineState,
    session: StrategySession,
    words: str,
) -> ReaderInput:
    strategy, steps = _strategy(session.get_graph(None))
    markers = state.turn_markers
    return ReaderInput(
        conversation=exchanges_text(state.domain.exchanges),
        strategy=strategy,
        steps=steps,
        message=words,
        files=[
            part.filename or part.media_type
            for part in state.user_parts
            if isinstance(part, FileUIPart)
        ],
        question_open=bool(markers.questions_at_arrival)
        or state.pending_approval is not None,
        held={
            number: f"{c.kind.value}: {c.requested_value}"
            for number, c in numbered_requirements(state.domain.requirements).items()
        },
    )


async def _intent_of_words(
    state: PipelineState,
    site_id: str,
    read: ReaderInput,
    *,
    new_message: bool,
    model_id: str,
    meter: SpendMeter,
) -> UserIntent:
    if is_mock_deployment():
        return scripted().intent(state, read.message)
    listed = read.model_copy(
        update={
            "record_classes": await record_class_names(site_id),
            "organisms": (await listed_organisms(site_id)).listed(),
        }
    )
    try:
        reading, request = await read_message(
            listed,
            files=_files(state) if new_message else [],
            model=keyed_model(model_id),
            model_id=model_id,
            meter=meter,
        )
    except UnexpectedModelBehavior as exc:
        if not spent_its_output_retries(exc):
            raise
        raise MessageNotReadError(answer_refusal(exc) or exc.message) from exc
    return intent_of(reading, request)


def _intent_read_ahead(read: ReadAhead) -> UserIntent:
    if read.intent is None:
        raise MessageNotReadError(read.refusal)
    return read.intent


async def read_the_words(
    state: PipelineState,
    deps: LeadDeps,
    *,
    new_message: bool,
    model_id: str,
    capture: LeadRunCapture,
) -> None:
    words = _words(state, new_message=new_message)
    if words is None:
        return
    read = _reader_input(deps.state, deps.runtime.strategy_session, words)
    ahead = deps.state.turn_markers.read_ahead_for("build") if new_message else None
    if ahead is not None and ahead.holds_for(read):
        await hold_the_intent(deps, _intent_read_ahead(ahead), words)
        return
    meter = SpendMeter()
    try:
        intent = await _intent_of_words(
            deps.state,
            deps.runtime.site_id,
            read,
            new_message=new_message,
            model_id=model_id,
            meter=meter,
        )
    finally:
        for spend in meter.spent:
            absorb_outside_spend(capture, spend.tokens, spend.cost_usd, spend.paid_by)
    await hold_the_intent(deps, intent, words)


async def read_ahead(
    state: PipelineState, context: Context, *, model_id: str, meter: SpendMeter
) -> ReadAhead:
    read = _reader_input(state, context.strategy_session, state.user_prompt)
    fingerprint = read.fingerprint()
    try:
        intent = await _intent_of_words(
            state,
            context.site_id,
            read,
            new_message=True,
            model_id=model_id,
            meter=meter,
        )
    except MessageNotReadError as exc:
        return ReadAhead(route="build", fingerprint=fingerprint, refusal=exc.refusal)
    return ReadAhead(route="build", fingerprint=fingerprint, intent=intent)


async def read_the_flags(state: PipelineState, context: Context) -> ReadAhead:
    read = _reader_input(state, context.strategy_session, state.user_prompt)
    intent = (
        scripted().intent(state, read.message)
        if is_mock_deployment()
        else flagged_intent(await read_flags(read, _EXPLORE_FLAGS))
    )
    return ReadAhead(route="explore", fingerprint=read.fingerprint(), intent=intent)


def hold_the_flags(deps: LeadDeps) -> None:
    read = deps.state.turn_markers.read_ahead_for("explore")
    if read is None:
        return
    deps.intent = read.intent
    deps.state.turn_markers.intent_classified = True


__all__ = [
    "MessageNotReadError",
    "hold_the_flags",
    "read_ahead",
    "read_the_flags",
    "read_the_words",
]
