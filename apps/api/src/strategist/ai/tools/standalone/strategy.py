"""Declarative strategy tools.

A build takes one complete step tree. Every later edit builds a graph
operation and applies it through the single commit path.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Annotated, cast

from assistant_core.graph.stream_events import ToolSummaryStatus
from assistant_core.graph.tool_summary import count_noun, with_summary
from assistant_core.platform.logging import get_logger
from assistant_core.platform.types import JSONArray, JSONObject
from pydantic import Field
from pydantic_ai import RunContext
from pydantic_ai.exceptions import ModelRetry
from pydantic_ai.messages import ToolReturn
from pydantic_ai.ui.vercel_ai.response_types import BaseChunk
from veupathdb.domain.strategy import StrategyStepNode
from veupathdb.errors import ValidationError

from strategist.ai.graph.runtime import AgentDeps
from strategist.ai.tools.standalone._edit_refusal import batch_refusal_context
from strategist.ai.tools.standalone._validation_helpers import (
    OperationPayload,
    StepTreePayload,
    get_graph,
    validation_model_retry,
)
from strategist.ai.tools.standalone.graph_helpers import count_summary
from strategist.ai.tools.standalone.stated_typing import typed_operations, typed_tree
from strategist.ai.tools.standalone.strategy_refusals import (
    _refused,
    departures_refused,
    no_graph,
    operation_refused_message,
    wdk_refused_the_edit,
)
from strategist.ai.tools.standalone.stream_parts import graph_snapshot_chunk
from strategist.domain.count_words import counted_in
from strategist.domain.strategy.build_outcome import (
    BuildOutcome,
    BuiltCounts,
    built_counts,
)
from strategist.domain.strategy.operations.apply import ApplyError
from strategist.domain.strategy.revision import strategy_revision
from strategist.domain.strategy.session import StrategyGraph
from strategist.domain.strategy.step_words import StepWords
from strategist.services.eda.analysis_document import AnalysisDocument
from strategist.services.strategies.commit import apply_operations_and_commit
from strategist.services.strategies.result_list import live_result_list_url
from strategist.services.strategies.tree_build import build_the_tree

logger = get_logger(__name__)


def _build_outcome_payload(
    outcome: BuildOutcome, graph: StrategyGraph, url: str | None, counts: BuiltCounts
) -> JSONObject:
    """Serializes a build outcome into the tool response payload, with the link
    and the counts of the strategy the session holds now."""
    payload: JSONObject = {
        "ok": outcome.fully_succeeded,
        "wdkStrategyId": outcome.wdk_strategy_id,
        "wdkUrl": url,
        "rootCount": counts.root_count,
        "countedIn": counted_in(graph.record_type),
        "stepCount": len(graph.steps),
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
            "delete_step / replace_subtree to restructure. The build will "
            "retry on next mutation."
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

    Use this to build a strategy from nothing. To CHANGE a strategy that
    already exists, use `apply_operations` instead -- this replaces the whole
    graph, so it costs the entire strategy in tokens and overwrites anything
    the researcher edited in the meantime.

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
    """
    deps = ctx.deps
    session = deps.strategy_session
    graph = get_graph(session, graph_id)
    if graph is None:
        return no_graph(ctx, graph_id)

    current = _current_revision(graph)
    if current and base_revision != current:
        msg = (
            f"CONFLICT: this strategy already has {len(graph.steps)} step(s), and "
            f"build_strategy replaces all of them. If you meant to change it, "
            f"call apply_operations with base_revision={current!r} and send only "
            f"the edits. If you really do mean to replace the whole strategy, "
            f"re-call build_strategy with base_revision={current!r}."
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
    return WrittenTree(
        payload=_build_outcome_payload(outcome, graph, url, counts),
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


async def apply_operations(
    ctx: RunContext[AgentDeps],
    base_revision: str,
    operations: Annotated[list[OperationPayload], Field(min_length=1)],
    graph_id: str | None = None,
) -> ToolReturn[JSONObject]:
    """Edit the strategy with a batch of operations, not a whole new tree.

    Prefer this over `build_strategy` for any change to a strategy that
    already exists: it sends only what changes, so adding one step does not
    mean restating every existing step's parameters.

    `base_revision` is the `revision` from the most recent `get_strategy`.
    If the strategy changed since then -- typically because the researcher
    edited it on the VEuPathDB website -- nothing is applied and you are told the
    current revision, so you can re-read and decide whether your edit still
    makes sense. Use `""` for a strategy that does not exist yet.

    Operations apply in order and all land together; if one is rejected the
    strategy is left exactly as it was.

    A batch never removes a step. Two tools here do, and each asks the
    researcher first: ``delete_step`` for one step, which chooses how the tree
    is re-wired, and ``replace_subtree`` for one branch. A batch that overwrites an input slot
    is refused for the same reason, so remove the step that slot holds with
    ``delete_step`` first, or wire it back in under the step that replaces it.
    """
    deps = ctx.deps
    session = deps.strategy_session
    graph = get_graph(session, graph_id)
    if graph is None:
        return no_graph(ctx, graph_id)

    current = _current_revision(graph)
    if base_revision != current:
        msg = (
            f"CONFLICT: the strategy changed since you last read it "
            f"(you passed base_revision={base_revision!r}, current is "
            f"{current!r}). Nothing was applied. Call get_strategy to see the "
            f"current state, then re-issue only the edits that still apply -- "
            f"the researcher may have already made this change themselves."
        )
        raise ModelRetry(msg)

    typed = await typed_operations(deps.resolving(), graph, operations)
    try:
        with departures_refused():
            result = await apply_operations_and_commit(
                deps=deps.to_strategy_context(),
                ops=typed,
            )
    except ApplyError as exc:
        # A refused batch rolls back, so the base revision stays valid.
        msg = (
            f"{operation_refused_message(str(exc), wrote='batch')} "
            f"base_revision={current!r} is still valid."
        )
        raise ModelRetry(msg) from exc
    except ValidationError as exc:
        raise validation_model_retry(
            exc, **await batch_refusal_context(deps, typed)
        ) from exc
    refusal = wdk_refused_the_edit(result)
    if refusal is not None:
        return _refused(
            ctx,
            refusal,
            action="Change the strategy",
            result="VEuPathDB refused this batch",
        )
    payload: JSONObject = {
        "applied": len(operations),
        "description": result.description,
        "droppedStepIds": cast("JSONArray", list(result.dropped_step_ids)),
        "revision": _current_revision(graph),
    }
    return with_summary(
        payload,
        action="Changed the strategy",
        result=(
            f"{count_noun(len(operations), 'change')}, "
            f"{count_noun(len(graph.steps), 'step')}"
        ),
        ctx=ctx,
        extra=[graph_snapshot_chunk(session, graph)],
    )
