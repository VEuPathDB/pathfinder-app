"""Why a Lead run ended on the guard, and the reply that says so."""

from __future__ import annotations

import re
from collections.abc import AsyncIterator, Mapping
from typing import Any, Literal

from assistant_core.capabilities.repetition_guard import ToolRepetitionGuard
from assistant_core.platform.logging import get_logger
from pydantic_ai.exceptions import (
    OutputTokenLimitExceeded,
    UnexpectedModelBehavior,
    UsageLimitExceeded,
)
from pydantic_ai.messages import AgentStreamEvent, FunctionToolResultEvent
from pydantic_ai.run import AgentRunResultEvent
from pydantic_ai.usage import RunUsage, UsageLimits

from strategist.ai.graph._lead_capture import GuardStop, LeadRunCapture
from strategist.ai.graph._lead_reading import MessageNotReadError
from strategist.ai.graph.state import PipelineState
from strategist.ai.lead.deps import LeadDeps
from strategist.ai.lead.derive import derive_ledger
from strategist.ai.lead.run_stops import (
    ToolRefusal,
    a_provider_call_failed,
    answer_refusal,
    exhausted_its_retries,
    spent_its_output_retries,
)
from strategist.ai.lead.turn_budget import budget_stop_report
from strategist.ai.lead.turn_contract import LeadResponse
from strategist.domain.provider_keys import PROVIDER_NAMES
from strategist.platform.errors import DeploymentKeyRefusedError
from strategist.platform.model_catalog import get_model_entry
from strategist.platform.model_keys import turn_deployment_refusals, turn_refusals

logger = get_logger(__name__)


async def noting_a_provider_failure[EventT](
    events: AsyncIterator[EventT], capture: LeadRunCapture
) -> AsyncIterator[EventT]:
    try:
        async for event in events:
            yield event
    except Exception as exc:
        capture.provider_failed = a_provider_call_failed(exc)
        raise


def guard_stop_of(
    event: AgentStreamEvent | AgentRunResultEvent[Any],
    guard: ToolRepetitionGuard,
) -> GuardStop | None:
    """The stop when this event is the result of the call that ends the run."""
    rule = guard.stopped_rule
    match event:
        case FunctionToolResultEvent() if (
            rule is not None and event.tool_call_id == guard.stopped_call_id
        ):
            return GuardStop(tool_name=event.part.tool_name or "", rule=rule)
        case _:
            return None


def loop_stop_prose(stop: GuardStop | None) -> str:
    """What the user reads when the guard ended the run."""
    if stop is not None and stop.rule == "call_cap":
        return (
            f"I stopped this turn: I read {stop.tool_name} past its budget for one "
            "turn without settling the answer. Ask me to continue and I will "
            "answer from what it returned, or narrow the question."
        )
    return (
        "I stopped this turn: I was repeating the same lookup and making "
        "no progress. Tell me what to try instead and I will carry on."
    )


def stop_response(prose: str) -> LeadResponse:
    """The reply the runtime writes when a turn ends without one."""
    return LeadResponse(prose=prose, next_state="await_user")


# A link's query can carry a credential, so the refusal is shown without it.
_URL_QUERY = re.compile(r"(\S*://[^\s?]*)\?\S*")
_SHOWN_BESIDE = "what it answered is shown beside this reply"
_ERROR_BESIDE = "the error is shown beside this reply"


def shown_refusal(error: str | None) -> str:
    """The refusal that ended the run, whole, with each link's query left out."""
    return _URL_QUERY.sub(r"\1", (error or "").strip())


# Whether the turn wrote to the strategy, and whether a check of this turn
# judged the strategy as it now stands.
type StrategyChange = Literal["unchanged", "unchecked", "checked"]

# What a stopped turn asks for next. A turn whose change landed keeps that
# change, so it never asks for the message again.
_NEXT: dict[StrategyChange, str] = {
    "unchanged": "Send the message again and I will start over from it.",
    "unchecked": (
        "The change shown beside this reply landed and was not checked. Ask me "
        "to check it and I will go on from there."
    ),
    "checked": (
        "The change shown beside this reply landed and was checked; what the "
        "check found is shown beside it."
    ),
}
_AFTER_SETTINGS: dict[StrategyChange, str] = {
    "unchanged": "or send the message again and I will start over from it.",
    "unchecked": (
        "then ask me to check the change shown beside this reply, which landed."
    ),
    "checked": (
        "then ask me to go on from the change shown beside this reply, which "
        "landed and was checked."
    ),
}
_AFTER_KEYS: dict[StrategyChange, str] = {
    "unchanged": "then send the message again.",
    "unchecked": _AFTER_SETTINGS["unchecked"],
    "checked": _AFTER_SETTINGS["checked"],
}


def strategy_change(state: PipelineState) -> StrategyChange:
    """Whether this turn wrote to the strategy, and whether a check of this turn
    ran to its end on the strategy as it now stands."""
    if not state.turn_markers.changed_strategy:
        return "unchanged"
    return "checked" if state.checked_verdict is not None else "unchecked"


# The name the model settings show for each stage a researcher can set.
_STAGE_LABEL = "Exploring"


def _what_to_do_next(capture: LeadRunCapture, *, change: StrategyChange) -> str:
    """The action the reply offers, which names a model that never answered.

    The catalog holds every model a researcher can pick, so an id outside it is
    no choice to point at.
    """
    again = _NEXT[change]
    if capture.model_answered or not capture.provider_failed:
        return again
    entry = get_model_entry(capture.lead_model)
    if entry is None:
        return again
    return (
        f"The {_STAGE_LABEL} stage of this turn runs {entry.name}, "
        f"and it did not answer. Choose a different model for that stage in "
        f"Settings, {_AFTER_SETTINGS[change]}"
    )


def _refused_key_prose(*, change: StrategyChange) -> str | None:
    """The reply for a turn a provider stopped by refusing the researcher's key.

    The key is the thing to change, so the reply names it and no model.
    """
    names = [PROVIDER_NAMES[provider] for provider in turn_refusals()]
    if not names:
        return None
    refused = " and ".join(names)
    keys = " and ".join(f"your {name} key" for name in names)
    return (
        f"I stopped this turn: {refused} refused the key you added, so nothing "
        f"more ran on it. Replace or remove {keys} in Settings, under Provider "
        f"keys, {_AFTER_KEYS[change]}"
    )


def _refused_deployment_prose(*, change: StrategyChange) -> str | None:
    """The reply for a turn a provider stopped by refusing the deployment's key.

    Every model on that account meets the same refusal, so the reply names the
    account and offers the researcher's own key.
    """
    refusals = turn_deployment_refusals()
    if not refusals:
        return None
    refused = " and ".join(
        f"{error.title} ({error.detail})"
        for error in (
            DeploymentKeyRefusedError(PROVIDER_NAMES[provider], refusal)
            for provider, refusal in refusals.items()
        )
    )
    prose = (
        f"I stopped this turn: {refused}. A different model or a resend does not "
        "help until that account is restored. A key of your own, added in "
        "Settings under Provider keys, runs the turn on your account instead."
    )
    return prose if change == "unchanged" else f"{prose} {_NEXT[change]}"


def _sentence(text: str) -> str:
    return text if text.endswith((".", "?", "!")) else f"{text}."


def unwritten_reply(state: PipelineState, refusal: str = "") -> LeadResponse:
    change = strategy_change(state)
    said = (
        f" The last check of the answer said: {_sentence(refusal)}" if refusal else ""
    )
    return stop_response(
        f"I could not write the answer to this turn.{said} {_NEXT[change]}",
    )


CUT_OFF = (
    "I stopped this turn because the model reached the length it may write "
    "before its answer was complete."
)


def tool_stop_reply(state: PipelineState, refusal: ToolRefusal) -> LeadResponse:
    said = _sentence(refusal.text or "its arguments did not match its schema")
    return stop_response(
        f"I stopped this turn when {refusal.tool_name} refused every attempt: "
        f"{said} {_NEXT[strategy_change(state)]}"
    )


def reader_stop_reply(refusal: str) -> LeadResponse:
    return stop_response(
        f"I could not read your message into its requirements: {_sentence(refusal)} Nothing "
        "was changed. Send the message again."
    )


def run_stop_reply(
    exc: UsageLimitExceeded | UnexpectedModelBehavior | MessageNotReadError,
    deps: LeadDeps,
    spent: RunUsage,
    limits: UsageLimits,
    refusals: Mapping[str, ToolRefusal],
) -> LeadResponse:
    state = deps.state
    conversation_id = str(state.conversation_id)
    match exc:
        case MessageNotReadError(refusal=refusal):
            logger.warning(
                "the message reader exhausted its output retries",
                conversation_id=conversation_id,
            )
            return reader_stop_reply(refusal)
        case UsageLimitExceeded():
            logger.warning(
                "lead reached its turn budget",
                conversation_id=conversation_id,
                error=str(exc),
            )
            return stop_response(
                budget_stop_report(
                    derive_ledger(state, deps.intent),
                    deps.runtime.strategy_session,
                    state.turn_markers,
                    state.domain.open_questions,
                    spent,
                    limits,
                ),
            )
        case OutputTokenLimitExceeded():
            logger.warning(
                "the model reached its output limit before its answer was complete",
                conversation_id=conversation_id,
                error=str(exc),
            )
            return stop_response(f"{CUT_OFF} {_NEXT[strategy_change(state)]}")
        case UnexpectedModelBehavior() if spent_its_output_retries(exc):
            logger.warning(
                "lead exhausted its output retries",
                conversation_id=conversation_id,
                error=str(exc),
                cause=str(exc.__cause__),
            )
            return unwritten_reply(state, answer_refusal(exc))
        case UnexpectedModelBehavior():
            exhausted = exhausted_its_retries(exc, refusals)
            if exhausted is None:
                raise exc
            logger.warning(
                "lead exhausted a tool's retries",
                conversation_id=conversation_id,
                tool=exhausted.tool_name,
            )
            return tool_stop_reply(state, exhausted)


def _unanswered_site_prose(site_name: str, *, change: StrategyChange) -> str:
    if change == "unchanged":
        return (
            f"{site_name} did not answer, so I stopped this turn and nothing was "
            f"changed. {_NEXT[change]}"
        )
    return f"{site_name} did not answer, so I stopped this turn. {_NEXT[change]}"


def fallback_prose(capture: LeadRunCapture, *, change: StrategyChange) -> str:
    """What the user reads when the run ended with no reply of its own.

    A refusal of the researcher's key is named before one of the deployment's.
    """
    if capture.unanswered_site is not None:
        return _unanswered_site_prose(capture.unanswered_site.name, change=change)
    refused = _refused_key_prose(change=change) or _refused_deployment_prose(
        change=change
    )
    if capture.run_error and refused is not None:
        return refused
    if capture.run_error:
        shown = _SHOWN_BESIDE if capture.provider_failed else _ERROR_BESIDE
        return (
            f"I stopped this turn on an error I could not recover from; "
            f"{shown}. "
            f"{_what_to_do_next(capture, change=change)}"
        )
    if change != "unchanged":
        return _NEXT[change]
    return (
        "I couldn't produce a response for this turn. Please rephrase or provide "
        "more context and I'll try again."
    )
