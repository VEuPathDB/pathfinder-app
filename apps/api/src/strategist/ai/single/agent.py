from __future__ import annotations

from collections.abc import Sequence
from functools import lru_cache

from assistant_core.conversation.history import HISTORY_PROCESSORS
from assistant_core.graph.tool_summary import count_noun
from pydantic_ai import Agent, DeferredToolRequests, RunContext
from pydantic_ai.capabilities import ProcessHistory
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    TextPart,
    UserPromptPart,
)
from pydantic_ai.toolsets import AgentToolset

from strategist.ai.agents._instructions import pinned_user_memories
from strategist.ai.agents.site_map import with_site_map
from strategist.ai.agents.tool_vocabulary import READ_ONLY_TOOLS
from strategist.ai.capabilities.read_once import ReadOnce
from strategist.ai.capabilities.site_reads import SiteReadFailures
from strategist.ai.capabilities.tool_reasons import ToolReasons
from strategist.ai.graph._code_execution_stream import format_turn_code_outputs
from strategist.ai.graph._plan_execute_planner import format_plan_instructions
from strategist.ai.lead.deps import LeadDeps
from strategist.ai.lead.lead_pins import (
    pinned_eda_sheet,
    pinned_focused_step,
    pinned_memory_index,
    pinned_user_prompt,
)
from strategist.ai.lead.linked_pages import pinned_linked_pages
from strategist.ai.lead.turn_budget import pinned_limit_warning
from strategist.ai.single.code_execution import code_execution_instructions
from strategist.ai.single.instructions import SINGLE_INSTRUCTIONS
from strategist.ai.single.shared_pins import (
    SINGLE_MODEL,
    SingleAgent,
    pinned_gene_record_rule,
    pinned_research_reads,
    pinned_site_catalog_summary,
    pinned_unreadable_strategy,
    sweep_may_call,
)
from strategist.ai.single.shared_toolsets import build_sweep_toolset, turn_tool_sources
from strategist.ai.single.tools import build_single_toolset
from strategist.ai.tools.toolsets import eda
from strategist.domain.follow_ups import SITE_NOT_READ, STALE, FollowUpRow
from strategist.platform.refusals import agent_capabilities


def _row_line(row: FollowUpRow) -> str:
    counted = "" if row.count is None else f" ({count_noun(row.count, 'gene')})"
    return f"- {row.label}{counted}"


def pinned_open_rows(ctx: RunContext[LeadDeps]) -> str | None:
    rows = ctx.deps.rows_at_start
    if not rows:
        return None
    lines = "\n".join(_row_line(row) for row in rows)
    return (
        f"The rows offered before this turn, which the researcher may click:\n{lines}"
    )


def pinned_row_outcome(ctx: RunContext[LeadDeps]) -> str | None:
    outcome = ctx.deps.state.turn_markers.row_outcome
    if outcome is None:
        return None
    clicked = f'The researcher clicked the row "{outcome.row.label}"'
    match outcome.reason:
        case None:
            counted = (
                ""
                if outcome.count is None
                else f", and the strategy now counts {count_noun(outcome.count, 'gene')}"
            )
            return (
                f"{clicked}. It was applied before this turn{counted}. "
                "Say what changed and offer fresh rows."
            )
        case str() as reason if reason == STALE:
            return (
                f"{clicked}, but its step changed on the site after the row was "
                "offered, so nothing was applied. Say so, read the strategy and "
                "offer fresh rows."
            )
        case str() as reason if reason == SITE_NOT_READ:
            return (
                f"{clicked}. Nothing was applied: the site did not answer the read "
                "the row needs. Say so and offer what can be done."
            )
        case str() as reason:
            return (
                f"{clicked}. Nothing was applied: {reason}. "
                "Say so and offer what can be done."
            )


def _current_turn_start(messages: Sequence[ModelMessage]) -> int:
    start = 0
    for idx, msg in enumerate(messages):
        if isinstance(msg, ModelRequest) and any(
            isinstance(part, UserPromptPart) for part in msg.parts
        ):
            start = idx + 1
    return start


def pinned_unshown_prose_notice(ctx: RunContext[LeadDeps]) -> str | None:
    """Tell the model when earlier draft text in this turn was hidden from the UI."""
    start = _current_turn_start(ctx.messages)
    has_unshown = any(
        isinstance(part, TextPart) and bool(part.content.strip())
        for msg in ctx.messages[start:]
        if isinstance(msg, ModelResponse)
        for part in msg.parts
    )
    if not has_unshown:
        return None
    return (
        "Important: draft text you wrote earlier in this turn before a tool "
        "call was withheld and NOT shown to the researcher. "
        "Write your complete answer again cleanly in this reply, and never "
        "refer to earlier draft text as already shown or above."
    )


def pinned_code_execution_rule(ctx: RunContext[LeadDeps]) -> str | None:
    if not ctx.deps.state.code_execution_enabled:
        return None
    return code_execution_instructions(ctx.model.model_id)


_MAX_PINNED_COLUMNS = 12


def pinned_staged_tables(ctx: RunContext[LeadDeps]) -> str | None:
    """Remind the model which tables were staged previously; containers do not persist."""
    if not ctx.deps.state.code_execution_enabled:
        return None
    tables = ctx.deps.state.domain.staged_tables
    if not tables:
        return None
    lines = [
        "## Previously staged tables",
        (
            "Python sandbox containers reset across turns. Re-stage any table you need "
            "before running pandas on it:"
        ),
    ]
    for item in tables:
        cols = ", ".join(item.columns[:_MAX_PINNED_COLUMNS])
        if len(item.columns) > _MAX_PINNED_COLUMNS:
            cols = f"{cols} (+{len(item.columns) - _MAX_PINNED_COLUMNS} more)"
        trunc = " (truncated)" if item.truncated else ""
        lines.append(
            f"- `{item.filename}` ({item.row_count:,} rows{trunc}, site={item.site_id}, "
            f"cols=[{cols}]): {item.rehydrate_hint}"
        )
    return "\n".join(lines)


def pinned_code_outputs(ctx: RunContext[LeadDeps]) -> str | None:
    """Keep earlier Python stdout visible to OpenAI across steps of one turn."""
    if not (
        ctx.deps.state.code_execution_enabled
        and ctx.model.model_id.startswith("openai:")
    ):
        return None
    return format_turn_code_outputs(ctx.messages, _current_turn_start(ctx.messages))


def pinned_execution_plan(ctx: RunContext[LeadDeps]) -> str | None:
    plan = ctx.deps.state.domain.active_plan
    if plan is None or not ctx.deps.state.plan_execute:
        return None
    return format_plan_instructions(plan)


@lru_cache(maxsize=1)
def build_single_agent() -> SingleAgent:
    toolsets: list[AgentToolset[LeadDeps]] = [
        build_single_toolset(),
        eda.build_toolset(),
        build_sweep_toolset().filtered(sweep_may_call),
        turn_tool_sources,
    ]
    agent: SingleAgent = Agent(
        SINGLE_MODEL,
        output_type=[str, DeferredToolRequests],
        deps_type=LeadDeps,
        instructions=with_site_map(SINGLE_INSTRUCTIONS),
        toolsets=toolsets,
        capabilities=agent_capabilities(
            [
                ToolReasons[LeadDeps](),
                ReadOnce[LeadDeps].of(),
                SiteReadFailures[LeadDeps](reads=READ_ONLY_TOOLS),
                *(ProcessHistory[LeadDeps](p) for p in HISTORY_PROCESSORS),
            ],
            toolsets=toolsets,
        ),
        retries=3,
        name="single",
        defer_model_check=True,
    )
    for fn in (
        pinned_user_memories,
        pinned_memory_index,
        pinned_user_prompt,
        pinned_linked_pages,
        pinned_focused_step,
        pinned_eda_sheet,
        pinned_research_reads,
        pinned_gene_record_rule,
        pinned_site_catalog_summary,
        pinned_code_execution_rule,
        pinned_staged_tables,
        pinned_code_outputs,
        pinned_execution_plan,
        pinned_unreadable_strategy,
        pinned_limit_warning,
        pinned_open_rows,
        pinned_row_outcome,
        pinned_unshown_prose_notice,
    ):
        agent.instructions(name=fn.__name__, on_change="append")(fn)
    return agent
