"""The budget one Lead turn runs under, and the reply it ends with at the cap."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Final

from assistant_core.graph.tool_summary import count_noun
from pydantic_ai import RunContext
from pydantic_ai.usage import RunUsage, UsageLimits

from strategist.ai.graph.state import PipelineState
from strategist.ai.graph.turn_records import TurnMarkers
from strategist.ai.lead.deps import LeadDeps
from strategist.ai.tools.standalone.graph_helpers import serialize_step
from strategist.domain.count_words import counted_records
from strategist.domain.strategy.build_outcome import built_counts
from strategist.domain.strategy.reading_plan import OfferedReading
from strategist.domain.strategy.session import StrategySession, strategy_root_id
from strategist.domain.strategy.step_words import AddedSearch
from strategist.services.strategies.result_list import live_result_list_url

# One turn's ceiling on the Lead's own model requests, and on the tool calls
# they make. A sub-agent pass runs under a ceiling of its own.
LEAD_TURN_CALL_LIMIT = 80
WARN_AT: Final = 72


def lead_usage_limits() -> UsageLimits:
    """The ceiling for the Lead's own run in one turn, as its own object."""
    return UsageLimits(
        request_limit=LEAD_TURN_CALL_LIMIT,
        tool_calls_limit=LEAD_TURN_CALL_LIMIT,
    )


def pinned_limit_warning(ctx: RunContext[LeadDeps]) -> str | None:
    if max(ctx.usage.tool_calls, ctx.usage.requests) < WARN_AT:
        return None
    left = LEAD_TURN_CALL_LIMIT - WARN_AT
    return f"You have {left} tool calls left in this turn: write your answer now."


def _spent_limit(spent: RunUsage, limits: UsageLimits) -> str:
    calls = limits.request_limit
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
    built: bool,
    checked: bool,
) -> str:
    """What the user reads when a turn spends a ceiling it runs under."""
    advice = _advice(built=built, checked=checked)
    return (
        f"I stopped this turn at its budget of {_spent_limit(spent, limits)}. {advice}"
    )


def allowance_stop_reply(resets_at: datetime) -> str:
    resets = f"{resets_at:%B} {resets_at.day}, {resets_at.year}"
    return (
        "I stopped this turn because your monthly allowance is spent. Say "
        f"continue after it resets on {resets} and I will go on from where I stopped."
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


def _holds_steps(session: StrategySession) -> bool:
    graph = session.graph
    return graph is not None and bool(graph.steps)


def _checked(turn: TurnMarkers, session: StrategySession) -> list[str]:
    if not _holds_steps(session):
        return []
    if turn.strategy_checked:
        return ["The strategy was checked against your request."]
    return ["The strategy was not checked against your request this turn."]


def _plan(reading: OfferedReading) -> str:
    title = f'"{reading.label}"'
    if reading.gene_count is None:
        return title
    return f"{title}, {count_noun(reading.gene_count, 'gene')}"


def _proposed(offered: Sequence[OfferedReading]) -> list[str]:
    if not offered:
        return []
    if len(offered) == 1:
        return [f"I proposed one plan: {_plan(offered[0])}. The row below builds it."]
    plans = "; ".join(_plan(reading) for reading in offered)
    return [f"I proposed {len(offered)} plans: {plans}. Each row below builds one."]


def _held(session: StrategySession) -> list[str]:
    return [_strategy_state(session)] if _holds_steps(session) else []


def _explore_stop(
    session: StrategySession,
    spent: RunUsage,
    limits: UsageLimits,
    offered: Sequence[OfferedReading],
) -> list[str]:
    reached = (
        f"I reached this turn's limit of {_spent_limit(spent, limits)} before I "
        "wrote my answer."
    )
    return [
        *_held(session),
        reached,
        *_proposed(offered),
        "Say continue and I will go on from where I stopped.",
    ]


def budget_stop_report(
    session: StrategySession,
    state: PipelineState,
    spent: RunUsage,
    limits: UsageLimits,
    *,
    explore: bool,
) -> str:
    """What a turn at its whole budget produced, then the stop itself."""
    if explore:
        offered = state.domain.proposed_readings()
        return "\n\n".join(_explore_stop(session, spent, limits, offered))
    turn = state.turn_markers
    parts = [
        _strategy_state(session),
        _this_turn(turn, session),
        *_checked(turn, session),
        *(q.question for q in state.domain.open_questions),
        lead_turn_budget_message(
            spent,
            limits,
            built=turn.changed_strategy,
            checked=turn.strategy_checked,
        ),
    ]
    return "\n\n".join(parts)
