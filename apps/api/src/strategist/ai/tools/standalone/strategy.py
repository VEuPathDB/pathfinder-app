"""Declarative strategy tools.

A build takes one complete step tree. Every later edit builds a graph
operation and applies it through the single commit path.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import cast

from assistant_core.graph.stream_events import ToolSummaryStatus
from assistant_core.graph.tool_summary import with_summary
from assistant_core.platform.logging import get_logger
from assistant_core.platform.types import JSONArray, JSONObject
from pydantic_ai import RunContext
from pydantic_ai.exceptions import ModelRetry
from pydantic_ai.messages import ToolReturn
from pydantic_ai.ui.vercel_ai.response_types import BaseChunk
from veupathdb.domain.strategy import StrategyStepNode

from strategist.ai.graph.runtime import AgentDeps
from strategist.ai.tools.standalone._validation_helpers import (
    StepTreePayload,
    get_graph,
)
from strategist.ai.tools.standalone.graph_helpers import count_summary
from strategist.ai.tools.standalone.stated_typing import typed_tree
from strategist.ai.tools.standalone.strategy_refusals import (
    departures_refused,
    no_graph,
)
from strategist.ai.tools.standalone.stream_parts import graph_snapshot_chunk
from strategist.domain.count_words import counted_in
from strategist.domain.strategy.build_outcome import (
    BuildOutcome,
    BuiltCounts,
    built_counts,
)
from strategist.domain.strategy.revision import strategy_revision
from strategist.domain.strategy.session import StrategyGraph
from strategist.domain.strategy.step_words import StepWords
from strategist.services.eda.analysis_document import AnalysisDocument
from strategist.services.strategies.result_list import live_result_list_url
from strategist.services.strategies.tree_build import build_the_tree

logger = get_logger(__name__)


def _build_outcome_payload(
    outcome: BuildOutcome,
    graph: StrategyGraph,
    url: str | None,
    counts: BuiltCounts,
    *,
    wdk_root_step_id: int | None = None,
) -> JSONObject:
    """Serializes a build outcome into the tool response payload, with the link
    and the counts of the strategy the session holds now."""
    payload: JSONObject = {
        "ok": outcome.fully_succeeded,
        "wdkStrategyId": outcome.wdk_strategy_id,
        "wdkRootStepId": wdk_root_step_id,
        "wdkUrl": url,
        "rootCount": counts.root_count,
        "countedIn": counted_in(graph.record_type),
        "stepCount": graph.site_step_count(),
        "pushedStepIds": cast("JSONArray", outcome.pushed_step_ids),
        "failedSteps": cast(
            "JSONArray",
            [
                {
                    "stepId": f.step_id,
                    "searchName": f.search_name,
                    "error": f.error,
                }
                for f in outcome.failed_steps
            ],
        ),
        "skippedStepIds": cast("JSONArray", outcome.skipped_step_ids),
        "zeroStepIds": cast("JSONArray", outcome.zero_step_ids),
        "counts": cast("JSONObject", dict(counts.by_step)),
    }
    if outcome.failed_steps:
        payload["hint"] = (
            "Some steps failed to push to WDK. Local AST is intact - use "
            "update_leaf_params to fix the failed step's parameters, or "
            "delete_step to remove a broken branch. The build will retry on "
            "next mutation."
        )
    return payload


async def build_strategy(
    ctx: RunContext[AgentDeps],
    root: StepTreePayload,
    *,
    description: str | None = None,
    graph_id: str | None = None,
    base_revision: str | None = None,
) -> ToolReturn[JSONObject]:
    """Materialize a complete strategy from a single declarative tree.

    Use this to build a strategy from nothing or rebuild after prototyping
    with probe_search and combine_drafts. When a strategy already exists, prefer
    update_leaf_params or delete_step for single-step edits, or probe_search +
    combine_drafts + commit_strategy to extend it.

    Replacing a non-empty strategy requires `base_revision` (the `revision`
    from `get_strategy`), so a replacement is always something you chose
    rather than something that happened.

    The ENTIRE strategy is passed as a single `root` argument - a recursive
    StrategyStepNode where every combine has its inputs nested inside it.
    Do NOT put `primaryInput`, `secondaryInput`, `searchName`, or
    `parameters` at the top level of the tool args - they ONLY exist
    inside `root` (and inside nodes within `root`).

    Example - INTERSECT(UNION(A, B), C) where A, B, C are leaf searches::

        build_strategy(
            root={
                "operator": "INTERSECT",
                "primaryInput": {
                    "operator": "UNION",
                    "primaryInput":   {"searchName": "A", "parameters": {...}},
                    "secondaryInput": {"searchName": "B", "parameters": {...}},
                },
                "secondaryInput": {"searchName": "C", "parameters": {...}},
            },
        )

    Each parameter value takes the shape its ``statedSchema`` gives.

    To add a NEW set as a sibling of an existing tree, wrap the existing
    tree in a new combine: the existing tree becomes `primaryInput`, the
    new set becomes `secondaryInput`, and the new combine replaces `root`.
    When `secondaryInput` is a nested combine sub-tree, optional `expandedName`
    names that nested substrategy.
    """
    deps = ctx.deps
    session = deps.strategy_session
    graph = get_graph(session, graph_id)
    if graph is None:
        return no_graph(ctx, graph_id)

    current = _current_revision(graph)
    if current and base_revision != current:
        step_total = graph.site_step_count()
        msg = (
            f"CONFLICT: this strategy already has {step_total} step(s), and "
            f"build_strategy replaces all of them. Use update_leaf_params or "
            f"delete_step for single-step changes; if you really mean to replace the "
            f"whole strategy, re-call build_strategy with base_revision={current!r}."
        )
        raise ModelRetry(msg)

    typed = await typed_tree(deps.resolving(), root)
    return await write_tree(ctx, typed, description=description, graph_id=graph_id)


@dataclass(frozen=True)
class WrittenTree:
    payload: JSONObject
    chunks: list[BaseChunk]
    size: str
    status: ToolSummaryStatus


async def written_tree(
    ctx: RunContext[AgentDeps],
    root: StrategyStepNode,
    *,
    description: str | None = None,
    graph_id: str | None = None,
    words: StepWords | None = None,
    vouched: frozenset[AnalysisDocument] = frozenset(),
) -> WrittenTree | None:
    session = ctx.deps.strategy_session
    graph = get_graph(session, graph_id)
    if graph is None:
        return None
    with departures_refused():
        deps = replace(ctx.deps.to_strategy_context(), vouched_documents=vouched)
        outcome = await build_the_tree(
            deps=deps if words is None else replace(deps, step_words=words),
            root=root,
            description=description,
        )
    url = live_result_list_url(session.site_id, session.sync_state)
    counts = built_counts(graph, session.sync_state)
    chunks: list[BaseChunk] = [graph_snapshot_chunk(session, graph)]
    size, status = count_summary(
        graph.site_step_count(), counts.root_count, graph.record_type
    )
    wdk_root_step_id = (
        session.sync_state.wdk_root_step_id if session.sync_state is not None else None
    )
    return WrittenTree(
        payload=_build_outcome_payload(
            outcome, graph, url, counts, wdk_root_step_id=wdk_root_step_id
        ),
        chunks=chunks,
        size=size,
        status=status,
    )


async def write_tree(
    ctx: RunContext[AgentDeps],
    root: StrategyStepNode,
    *,
    description: str | None = None,
    graph_id: str | None = None,
) -> ToolReturn[JSONObject]:
    written = await written_tree(ctx, root, description=description, graph_id=graph_id)
    if written is None:
        return no_graph(ctx, graph_id)
    return with_summary(
        written.payload,
        action="Built the strategy",
        result=written.size,
        ctx=ctx,
        status=written.status,
        extra=written.chunks,
    )


def _current_revision(graph: StrategyGraph) -> str:
    return strategy_revision(graph.to_strategy_ast())
