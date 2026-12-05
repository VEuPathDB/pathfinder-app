"""Per-step edits of an existing strategy, each applied through the commit path."""

from __future__ import annotations

from typing import cast

from assistant_core.graph.tool_summary import count_noun, with_summary
from assistant_core.platform.types import JSONArray, JSONObject
from pydantic import JsonValue
from pydantic_ai import RunContext
from pydantic_ai.exceptions import ModelRetry
from pydantic_ai.messages import ToolReturn
from veupathdb.domain.strategy import ColocationParams, CombineOp, StepFilter, StepKind
from veupathdb.errors import ValidationError
from veupathdb_mcp import ToolErrorPayload, tool_error

from strategist.ai.graph.runtime import AgentDeps
from strategist.ai.lead.delete_rules import (
    delete_resolution,
    refuse_a_delete_the_graph_cannot_place,
)
from strategist.ai.tools.standalone._edit_refusal import refusal_context
from strategist.ai.tools.standalone._step_read import held_step
from strategist.ai.tools.standalone._validation_helpers import (
    StepOkResponse,
    StepTreePayload,
    get_graph,
    get_graph_and_step,
    validation_model_retry,
)
from strategist.ai.tools.standalone.graph_helpers import (
    step_ok_response,
    with_full_graph,
)
from strategist.ai.tools.standalone.stated_typing import typed_tree, typed_values
from strategist.ai.tools.standalone.strategy_refusals import (
    _graph_missing,
    _refused,
    _step_edit_refused,
    departures_refused,
    no_graph,
    operation_refused_message,
    wdk_refused_the_edit,
)
from strategist.ai.tools.standalone.stream_parts import (
    graph_snapshot_chunk,
    strategy_link_chunk,
)
from strategist.domain.strategy.operations import (
    DeleteStepOp,
    GraphOperation,
    ReplaceSubtreeOp,
    SetStepFilterOp,
    UpdateCombineOperatorOp,
    UpdateStepMetaOp,
    UpdateStepParamsOp,
)
from strategist.domain.strategy.operations.apply import ApplyError
from strategist.platform.errors import ErrorCode
from strategist.services.strategies.commit import CommitResult, apply_and_commit
from strategist.services.strategies.insert_saved import (
    insert_saved_into_conversation,
)


async def _commit_or_retry(deps: AgentDeps, op: GraphOperation) -> CommitResult:
    """Apply one operation, or answer with why the strategy refused it.

    The commit puts every value it writes in the catalog's form, so a value
    the catalog turns down is answered here.
    """
    try:
        with departures_refused():
            return await apply_and_commit(deps=deps.to_strategy_context(), op=op)
    except ApplyError as exc:
        msg = operation_refused_message(str(exc), wrote="edit")
        raise ModelRetry(msg) from exc
    except ValidationError as exc:
        raise validation_model_retry(exc, **await refusal_context(deps, op)) from exc


async def update_leaf_params(
    ctx: RunContext[AgentDeps],
    step_id: str,
    parameters: dict[str, JsonValue],
    *,
    graph_id: str | None = None,
) -> ToolReturn[StepOkResponse | ToolErrorPayload]:
    """Update a leaf step's parameters - a partial patch.

    Only the params you pass are changed; the step's other params are kept, so
    you can update one param without re-supplying the whole search config. Each
    value takes the shape its parameter's ``statedSchema`` gives, for example
    ``{"organism": ["Plasmodium falciparum 3D7"]}``.
    """
    deps = ctx.deps
    session = deps.strategy_session
    resolved = get_graph_and_step(session, graph_id, step_id)
    if isinstance(resolved, ToolErrorPayload):
        return _graph_missing(ctx, resolved)
    graph, step = resolved

    if step.kind is not StepKind.SEARCH:
        msg = (
            f"VALIDATION_ERROR: update_leaf_params only applies to leaf "
            f"steps; step {step_id!r} is a "
            f"{step.kind.value}. Use update_combine_operator (combine) "
            f"or replace_subtree to change a non-leaf step."
        )
        raise ModelRetry(msg)

    values = await typed_values(
        deps.resolving(), step.search_name or "", parameters, bound=step.parameters
    )
    result = await _commit_or_retry(
        deps, UpdateStepParamsOp(step_id=step_id, parameters=dict(values))
    )
    refusal = wdk_refused_the_edit(result)
    if refusal is not None:
        return _step_edit_refused(ctx, refusal, step)
    return with_summary(
        step_ok_response(session, graph, step),
        action=f"Changed the values of {step.display_label}",
        result=f"{count_noun(len(parameters), 'parameter')} changed",
        ctx=ctx,
        extra=[graph_snapshot_chunk(session, graph)],
    )


async def update_combine_operator(
    ctx: RunContext[AgentDeps],
    step_id: str,
    operator: CombineOp,
    colocation_params: ColocationParams | None = None,
    *,
    graph_id: str | None = None,
) -> ToolReturn[StepOkResponse | ToolErrorPayload]:
    """Update a combine step's operator (and colocation params if COLOCATE)."""
    deps = ctx.deps
    session = deps.strategy_session
    resolved = get_graph_and_step(session, graph_id, step_id)
    if isinstance(resolved, ToolErrorPayload):
        return _graph_missing(ctx, resolved)
    graph, step = resolved

    if step.kind is not StepKind.COMBINE:
        msg = (
            f"VALIDATION_ERROR: update_combine_operator only applies to "
            f"combine steps; step {step_id!r} is a {step.kind.value}."
        )
        raise ModelRetry(msg)

    if operator == CombineOp.COLOCATE and colocation_params is None:
        msg = "VALIDATION_ERROR: COLOCATE operator requires colocation_params."
        raise ModelRetry(msg)
    if operator != CombineOp.COLOCATE and colocation_params is not None:
        msg = "VALIDATION_ERROR: colocation_params is only valid for COLOCATE."
        raise ModelRetry(msg)
    result = await _commit_or_retry(
        deps,
        UpdateCombineOperatorOp(
            step_id=step_id,
            operator=operator,
            colocation_params=colocation_params,
        ),
    )
    refusal = wdk_refused_the_edit(result)
    if refusal is not None:
        return _step_edit_refused(ctx, refusal, step)
    return with_summary(
        step_ok_response(session, graph, step),
        action=f"Changed how {step.display_label} combines",
        result=f"Now {operator.value}",
        ctx=ctx,
        extra=[graph_snapshot_chunk(session, graph)],
    )


async def update_step_metadata(
    ctx: RunContext[AgentDeps],
    step_id: str,
    display_name: str,
    *,
    graph_id: str | None = None,
) -> ToolReturn[StepOkResponse | ToolErrorPayload]:
    """Rename a step, on the site as well as here."""
    deps = ctx.deps
    session = deps.strategy_session
    resolved = get_graph_and_step(session, graph_id, step_id)
    if isinstance(resolved, ToolErrorPayload):
        return _graph_missing(ctx, resolved)
    graph, step = resolved

    result = await _commit_or_retry(
        deps, UpdateStepMetaOp(step_id=step_id, display_name=display_name)
    )
    refusal = wdk_refused_the_edit(result)
    if refusal is not None:
        return _step_edit_refused(ctx, refusal, step)
    return with_summary(
        step_ok_response(session, graph, step),
        action=f"Renamed a step to {display_name}",
        ctx=ctx,
        extra=[graph_snapshot_chunk(session, graph)],
    )


async def add_step_filter(
    ctx: RunContext[AgentDeps],
    step_id: str,
    filter_name: str,
    value: JsonValue,
    *,
    disabled: bool = False,
    graph_id: str | None = None,
) -> ToolReturn[StepOkResponse | ToolErrorPayload]:
    """Attach or update a WDK filter on a step.

    Filters narrow a step's results without changing its search.
    If a filter with the same name already exists it is replaced.

    Args:
        step_id: ID of the step to filter.
        filter_name: WDK filter name (e.g. 'gene_boolean_filter_array').
        value: Filter value (shape depends on the filter type).
        disabled: If True the filter is stored but not applied.
        graph_id: Target graph. Uses the active graph if omitted.
    """
    deps = ctx.deps
    session = deps.strategy_session
    resolved = get_graph_and_step(session, graph_id, step_id)
    if isinstance(resolved, ToolErrorPayload):
        return _graph_missing(ctx, resolved)
    graph, step = resolved

    stated = StepFilter(name=filter_name, value=value, disabled=disabled)
    result = await _commit_or_retry(
        deps, SetStepFilterOp(step_id=step_id, filter=stated)
    )
    refusal = wdk_refused_the_edit(result)
    if refusal is not None:
        return _step_edit_refused(ctx, refusal, step)
    return with_summary(
        step_ok_response(session, graph, step),
        action=f"Filtered {step.display_label}",
        ctx=ctx,
        extra=[graph_snapshot_chunk(session, graph)],
    )


async def delete_the_step(
    ctx: RunContext[AgentDeps],
    step_id: str,
    *,
    graph_id: str | None = None,
) -> ToolReturn[JSONObject]:
    """Delete a step and re-wire the tree around it.

    A step under a combine takes that combine with it and its sibling takes
    their place; a combine under a transform leaves with its secondary branch;
    a root leaves with whatever hangs under it. A transform nothing can take
    the place of, and a root of a conversation whose strategy no push names, are
    refused rather than guessed at.
    """
    deps = ctx.deps
    session = deps.strategy_session
    graph = get_graph(session, graph_id)
    if graph is None:
        return no_graph(ctx, graph_id)
    named = held_step(graph, step_id).display_label
    refuse_a_delete_the_graph_cannot_place(graph, session.sync_state, step_id)
    resolution = delete_resolution(graph, session.sync_state, step_id)

    result = await _commit_or_retry(
        deps, DeleteStepOp(step_id=step_id, resolution=resolution)
    )
    refusal = wdk_refused_the_edit(result)
    if refusal is not None:
        return _refused(
            ctx,
            refusal,
            action=f"Remove {named}",
            result="VEuPathDB refused the delete",
        )
    response: JSONObject = {
        "ok": True,
        "deleted": cast("JSONArray", result.dropped_step_ids),
        "graphId": graph.id,
    }
    return with_summary(
        with_full_graph(session, graph, response),
        action=f"Removed {named}",
        result=f"{count_noun(len(graph.steps), 'step')} left",
        ctx=ctx,
        extra=[graph_snapshot_chunk(session, graph)],
    )


async def replace_subtree(
    ctx: RunContext[AgentDeps],
    step_id: str,
    new_subtree: StepTreePayload,
    *,
    graph_id: str | None = None,
) -> ToolReturn[JSONObject]:
    """Replace the subtree rooted at ``step_id`` with a new tree."""
    deps = ctx.deps
    session = deps.strategy_session
    graph = get_graph(session, graph_id)
    if graph is None:
        return no_graph(ctx, graph_id)
    named = held_step(graph, step_id).display_label

    subtree = await typed_tree(deps.resolving(), new_subtree)
    op = ReplaceSubtreeOp(step_id=step_id, subtree=subtree)
    result = await _commit_or_retry(deps, op)
    refusal = wdk_refused_the_edit(result)
    if refusal is not None:
        return _refused(
            ctx,
            refusal,
            action=f"Replace {named}",
            result="VEuPathDB refused the new steps",
        )
    payload: JSONObject = {
        "ok": True,
        "replacedStepId": step_id,
        "droppedStepIds": cast("JSONArray", result.dropped_step_ids),
        "graphId": graph.id,
    }
    metadata = [graph_snapshot_chunk(session, graph)]
    sync_result = result.sync_result
    if sync_result is not None and sync_result.wdk_url is not None:
        metadata.append(
            strategy_link_chunk(
                strategy_id=graph.id,
                url=sync_result.wdk_url,
                title=graph.name,
            ),
        )
    return with_summary(
        with_full_graph(session, graph, payload),
        action=f"Replaced {named}",
        result=count_noun(len(graph.steps), "step"),
        ctx=ctx,
        extra=metadata,
    )


async def insert_saved_strategy(
    ctx: RunContext[AgentDeps],
    target_step_id: str,
    saved_wdk_strategy_id: int,
    *,
    operator: CombineOp = CombineOp.INTERSECT,
    graph_id: str | None = None,
) -> ToolReturn[JSONObject]:
    """Insert a saved WDK strategy as a new combine input next to ``target_step_id``."""
    deps = ctx.deps
    session = deps.strategy_session
    graph = get_graph(session, graph_id)
    if graph is None:
        return no_graph(ctx, graph_id)
    target = held_step(graph, target_step_id).display_label

    if deps.conversation_id is None or deps.db_session_factory is None:
        return with_summary(
            cast(
                "JSONObject",
                tool_error(
                    ErrorCode.INTERNAL_ERROR,
                    "insert_saved_strategy requires a persistent conversation context",
                ).model_dump(by_alias=True, mode="json"),
            ),
            action="Insert a saved strategy",
            result="This conversation cannot insert one",
            ctx=ctx,
            status="warn",
        )

    try:
        with departures_refused():
            result = await insert_saved_into_conversation(
                deps=deps.to_strategy_context(),
                target_step_id=target_step_id,
                saved_wdk_strategy_id=saved_wdk_strategy_id,
                operator=operator,
            )
    except ApplyError as exc:
        msg = operation_refused_message(str(exc), wrote="insert")
        raise ModelRetry(msg) from exc

    payload: JSONObject = {
        "ok": True,
        "insertedSavedStrategyId": result.inserted_saved_wdk_strategy_id,
        "insertedSavedStrategyName": result.inserted_saved_name,
        "combineStepId": result.combine_step_id,
        "wdkStrategyId": result.wdk_strategy_id,
        "graphId": graph.id,
    }
    return with_summary(
        with_full_graph(session, graph, payload),
        action=f"Inserted {result.inserted_saved_name} beside {target}",
        ctx=ctx,
        extra=[graph_snapshot_chunk(session, graph)],
    )
