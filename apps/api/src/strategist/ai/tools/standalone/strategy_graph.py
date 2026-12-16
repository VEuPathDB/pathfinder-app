"""Standalone strategy graph inspection tools for pydantic-ai migration.

Each function takes ``RunContext[AgentDeps]`` and mirrors the original
:class:`StrategyGraphOps` methods exactly.
"""

from typing import Final

from assistant_core.graph.tool_summary import with_summary
from assistant_core.platform.logging import get_logger
from assistant_core.platform.pydantic_base import CamelModel
from pydantic import Field, JsonValue, field_serializer
from pydantic_ai import RunContext
from pydantic_ai.messages import ToolReturn
from veupathdb.domain.parameters import ParamValue
from veupathdb_mcp import ToolErrorPayload, tool_error

from strategist.ai.graph.runtime import AgentDeps
from strategist.ai.tools.standalone.graph_helpers import (
    count_summary,
    serialize_step,
)
from strategist.domain.strategy.build_outcome import built_counts, citable_count
from strategist.domain.strategy.expression_handles import stated_values
from strategist.domain.strategy.revision import strategy_revision
from strategist.domain.strategy.session import StrategyGraph, strategy_root_id
from strategist.domain.strategy.strategy_description import shown_description
from strategist.domain.strategy.types import SyncStateProtocol
from strategist.platform.errors import ErrorCode
from strategist.services.eda.analysis_kinds import (
    read_the_unread_kinds,
    unread_analyses,
)
from strategist.services.eda.export import (
    exported_analysis,
)
from strategist.services.strategies.live_counts import read_wdk_step_counts
from strategist.services.strategies.schemas import StepFields, StepResponse

logger = get_logger(__name__)

_READ: Final = "Read the strategy"
_NONE_YET: Final = "No strategy yet"


def _root_count(
    graph: StrategyGraph, sync_state: SyncStateProtocol | None
) -> int | None:
    """The strategy root's WDK count, or nothing when it carries none."""
    return built_counts(graph, sync_state).root_count


class ShownStep(StepFields):
    @field_serializer("parameters")
    def _stated(self, parameters: dict[str, ParamValue]) -> dict[str, JsonValue]:
        return stated_values(parameters)


class StrategySummaryResponse(CamelModel):
    """Summary metadata for a strategy graph."""

    graph_id: str
    graph_name: str | None = None
    record_type: str | None = None
    wdk_strategy_id: JsonValue = None
    is_built: bool = False
    step_count: int = 0
    root_count: int | None = None
    description: str | None = None
    steps: list[ShownStep] | None = None
    revision: str = ""
    """Fingerprint of the strategy's inputs; an edit passes it as its base revision.

    Hashes search names, parameters, operators and tree shape only, so a
    refreshed count never looks like an edit. Empty for no strategy.
    """
    # What each study step selects, by step id, read from its analysis document.
    analyses: dict[str, str] = Field(default_factory=dict)
    # The study steps whose analysis the site did not describe: pending checks.
    unread_analyses: list[str] = Field(default_factory=list)


def shown_step(step: StepResponse) -> ShownStep:
    return ShownStep.model_validate(step.model_dump())


async def get_strategy(
    ctx: RunContext[AgentDeps],
    *,
    summary_only: bool = True,
    live: bool = False,
) -> ToolReturn[StrategySummaryResponse | ToolErrorPayload]:
    """Get this conversation's strategy -- summary metadata or full step details.

    By default returns a lightweight summary (step count, record type, build status).
    Pass summary_only=false for per-step details including WDK step IDs and estimated
    result counts. Pass live=true to refresh step and root counts from the site.
    """
    deps = ctx.deps
    session = deps.strategy_session
    graph = session.graph
    if graph is None:
        return with_summary(
            tool_error(ErrorCode.NOT_FOUND, "This conversation holds no strategy yet."),
            action=_READ,
            result=_NONE_YET,
            ctx=ctx,
            status="empty",
        )

    sync_state = session.sync_state
    wdk_strategy_id = sync_state.wdk_strategy_id if sync_state else None
    await read_the_unread_kinds(site_id=deps.site_id, graph=graph)

    live_counts: dict[str, int | None] | None = None
    if live:
        live_counts = (
            await read_wdk_step_counts(sync_state, deps.site_id) if sync_state else {}
        )
    refused = sync_state.wdk_push_errors if sync_state else {}
    root_id = strategy_root_id(graph, sync_state)
    root_count = (
        (
            citable_count(root_id, counts=live_counts, refused=refused)
            if root_id is not None
            else None
        )
        if live_counts is not None
        else _root_count(graph, sync_state)
    )

    steps: list[ShownStep] | None = None
    if not summary_only:
        steps = [
            shown_step(
                serialize_step(graph, step, sync_state).model_copy(
                    update={
                        "estimated_size": citable_count(
                            step.id, counts=live_counts, refused=refused
                        )
                    }
                )
                if live_counts is not None
                else serialize_step(graph, step, sync_state)
            )
            for step in graph.steps.values()
        ]

    summary = StrategySummaryResponse(
        graph_id=graph.id,
        graph_name=graph.name,
        record_type=graph.record_type,
        wdk_strategy_id=wdk_strategy_id,
        is_built=wdk_strategy_id is not None,
        step_count=graph.site_step_count(),
        root_count=root_count,
        description=shown_description(graph),
        steps=steps,
        revision=strategy_revision(graph.to_strategy_ast(sync_state=sync_state)),
        analyses={
            step_id: binding.words
            for step_id, step in graph.steps.items()
            if (
                binding := exported_analysis(
                    graph.analysis_kind_of(step_id), step.parameters
                )
            )
            is not None
        },
        unread_analyses=unread_analyses(graph),
    )
    if not graph.steps:
        return with_summary(
            summary, action=_READ, result=_NONE_YET, ctx=ctx, status="empty"
        )
    line, status = count_summary(graph.site_step_count(), root_count, graph.record_type)
    return with_summary(summary, action=_READ, result=line, ctx=ctx, status=status)
