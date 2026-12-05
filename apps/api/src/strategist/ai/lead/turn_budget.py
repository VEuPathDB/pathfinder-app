"""The budget one Lead turn runs under, and the reply it ends with at the cap."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from assistant_core.graph.tool_summary import count_noun
from pydantic_ai import RunContext
from pydantic_ai.capabilities import AbstractCapability
from pydantic_ai.exceptions import UsageLimitExceeded
from pydantic_ai.models import ModelRequestContext
from pydantic_ai.usage import RunUsage, UsageLimits

from strategist.ai.graph.turn_records import TurnMarkers
from strategist.ai.tools.standalone.graph_helpers import serialize_step
from strategist.domain.count_words import counted_records
from strategist.domain.strategy.build_outcome import built_counts
from strategist.domain.strategy.questions import OpenQuestion
from strategist.domain.strategy.session import StrategySession, strategy_root_id
from strategist.domain.strategy.step_words import AddedSearch
from strategist.platform.config import get_settings
from strategist.services.strategies.result_list import live_result_list_url

# One turn's ceiling on the Lead's own model requests, and on the tool calls
# they make. A sub-agent pass runs under a ceiling of its own.
LEAD_TURN_CALL_LIMIT = 80
CACHE_READ_WEIGHT = 0.1


def lead_usage_limits() -> UsageLimits:
    """The ceiling for the Lead's own run in one turn, as its own object."""
    return UsageLimits(
        request_limit=LEAD_TURN_CALL_LIMIT,
        tool_calls_limit=LEAD_TURN_CALL_LIMIT,
    )


def counted_tokens(usage: RunUsage) -> int:
    cached = usage.cache_read_tokens
    fresh = usage.input_tokens - cached + usage.output_tokens
    return fresh + round(cached * CACHE_READ_WEIGHT)


@dataclass
class TurnTokenBudget(AbstractCapability[Any]):
    limit: int

    async def before_model_request(
        self, ctx: RunContext[Any], request_context: ModelRequestContext
    ) -> ModelRequestContext:
        spent = counted_tokens(ctx.usage)
        if spent > self.limit:
            msg = f"The turn counted {spent} tokens, over its budget of {self.limit}."
            raise UsageLimitExceeded(msg)
        return request_context


def lead_token_budget() -> TurnTokenBudget:
    return TurnTokenBudget(limit=get_settings().lead_turn_token_limit)


def _spent_limit(spent: RunUsage, limits: UsageLimits, token_limit: int) -> str:
    calls = limits.request_limit
    if counted_tokens(spent) > token_limit:
        return f"{token_limit} tokens"
    if calls is not None and spent.requests >= calls:
        return count_noun(calls, "model call")
    return f"{limits.tool_calls_limit} tool calls"


_AFTER_A_BUILD = (
    "The strategy above is built but not yet checked against your request. Say "
    "continue and I will check it and explain it."
)
_AFTER_A_CHECK = (
    "The strategy above is built and checked against your request. Say continue "
    "and I will go on from there."
)
_NARROW = "Narrow the request and send it again, and I will start a fresh turn on it."


def _advice(*, built: bool, checked: bool) -> str:
    if not built:
        return _NARROW
    return _AFTER_A_CHECK if checked else _AFTER_A_BUILD


def lead_turn_budget_message(
    spent: RunUsage,
    limits: UsageLimits,
    *,
    token_limit: int,
    built: bool,
    checked: bool,
) -> str:
    """What the user reads when a turn spends a ceiling it runs under."""
    advice = _advice(built=built, checked=checked)
    return (
        f"I stopped this turn at its budget of "
        f"{_spent_limit(spent, limits, token_limit)}. {advice}"
    )


def _with_link(line: str, url: str | None) -> str:
    return line if url is None else f"{line} It is on VEuPathDB at {url}."


def _strategy_state(session: StrategySession) -> str:
    """What the strategy holds, its recorded count and the link to its live root."""
    graph = session.graph
    if graph is None or not graph.steps:
        return "Nothing was built."
    held = f"The strategy holds {count_noun(len(graph.steps), 'step')}"
    url = live_result_list_url(session.site_id, session.sync_state)
    root_id = strategy_root_id(graph, session.sync_state)
    if root_id is None:
        return _with_link(f"{held}.", url)
    title = serialize_step(graph, graph.steps[root_id]).display_name
    count = built_counts(graph, session.sync_state).of(root_id)
    if count is None:
        return _with_link(f'{held}; the final step is "{title}".', url)
    returns = (
        f'the final step "{title}" returns {counted_records(count, graph.record_type)}'
    )
    return _with_link(f"{held}; {returns}.", url)


def _named(step: AddedSearch) -> str:
    """The step's search, the words it stands for and why it runs its search,
    each when recorded."""
    reason = None if step.rationale is None else step.rationale.short
    said = "; ".join(w for w in (step.criterion_text, reason) if w)
    name = f'"{step.search_display_name}"'
    return f"{name} ({said})" if said else name


def _this_turn(turn: TurnMarkers, session: StrategySession) -> str:
    """What this turn wrote to the strategy, naming each search step it added
    that the strategy still holds."""
    added = turn.searches_standing(session.step_ids())
    if added:
        named = "; ".join(_named(step) for step in added)
        return f"This turn added {count_noun(len(added), 'search step')}: {named}."
    if turn.changed_strategy:
        return "This turn changed the strategy and added no search step."
    return "This turn changed nothing."


def _checked(turn: TurnMarkers, session: StrategySession) -> list[str]:
    graph = session.graph
    if graph is None or not graph.steps:
        return []
    if turn.strategy_checked:
        return ["The strategy was checked against your request."]
    return ["The strategy was not checked against your request this turn."]


def budget_stop_report(
    session: StrategySession,
    turn: TurnMarkers,
    questions: Sequence[OpenQuestion],
    spent: RunUsage,
    limits: UsageLimits,
) -> str:
    """What a turn at its whole budget produced, then the stop itself."""
    parts = [
        _strategy_state(session),
        _this_turn(turn, session),
        *_checked(turn, session),
        *(q.question for q in questions),
        lead_turn_budget_message(
            spent,
            limits,
            token_limit=get_settings().lead_turn_token_limit,
            built=turn.changed_strategy,
            checked=turn.strategy_checked,
        ),
    ]
    return "\n\n".join(parts)
