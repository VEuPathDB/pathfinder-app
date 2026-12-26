"""Materialize a Python-filtered or pasted gene list into a native strategy step."""

from __future__ import annotations

from typing import Annotated
from uuid import uuid4

from assistant_core.graph.tool_summary import with_summary
from assistant_core.platform.types import JSONObject
from pydantic import Field
from pydantic_ai import ModelRetry, RunContext
from pydantic_ai.messages import ToolReturn
from veupathdb.domain.strategy import (
    COMBINE_SEARCH_NAME,
    CombineOp,
    StrategyStepNode,
    rebuild_tree,
)
from veupathdb_mcp.wdk import (
    EmptyIdListError,
    IdListRecordType,
    IdListStepCountError,
    counted_id_list,
)

from strategist.ai.graph.turn_records import CommittedGeneList
from strategist.ai.lead.deps import LeadDeps
from strategist.ai.lead.dispatch_context import inner_context
from strategist.ai.single.replacing import ask_before_replacing
from strategist.ai.tools.standalone.strategy import written_tree
from strategist.ai.tools.standalone.strategy_refusals import no_graph
from strategist.services.gene_sets.homes import site_kind

MAX_COMMIT_GENE_IDS = 50_000


def _clean_ids(gene_ids: list[str]) -> list[str]:
    seen: dict[str, None] = {}
    for raw in gene_ids:
        cleaned = raw.strip()
        if cleaned:
            seen[cleaned] = None
    return list(seen)


async def commit_gene_list(
    ctx: RunContext[LeadDeps],
    gene_ids: Annotated[list[str], Field(min_length=1)],
    *,
    label: Annotated[str, Field(min_length=1)],
    description: str | None = None,
    combine_with_current: CombineOp | None = None,
) -> ToolReturn[JSONObject]:
    """Save an explicit list of gene or group IDs as a native strategy step.

    Use this after ranking or filtering a cohort in Python so the resulting IDs
    become a real VEuPathDB step the researcher can open, export, or combine.
    When ``combine_with_current`` is omitted and a strategy already exists, the
    researcher is asked before replacing it. Pass ``combine_with_current``
    (``INTERSECT``, ``UNION``, or ``MINUS``) to join onto the current root step.
    """
    clean_ids = _clean_ids(gene_ids)
    if not clean_ids:
        msg = "Pass at least one non-empty ID in gene_ids."
        raise ModelRetry(msg)
    if len(clean_ids) > MAX_COMMIT_GENE_IDS:
        msg = (
            f"At most {MAX_COMMIT_GENE_IDS:,} IDs can be committed in one list "
            f"(got {len(clean_ids):,})."
        )
        raise ModelRetry(msg)
    clean_label = label.strip()
    if not clean_label:
        msg = "label must be non-empty."
        raise ModelRetry(msg)

    site_id = ctx.deps.runtime.site_id
    graph = ctx.deps.runtime.strategy_session.get_graph(None)
    if combine_with_current is not None:
        if graph is None or not graph.steps:
            msg = (
                "There is no current strategy to combine with. Omit "
                "combine_with_current to save this list as a new strategy."
            )
            raise ModelRetry(msg)
        root_id = graph.primary_root_id()
        if root_id is None:
            msg = "The current strategy has no root step to combine with."
            raise ModelRetry(msg)
        current_root = rebuild_tree(root_id, graph.steps)
    else:
        current_root = None
        ask_before_replacing(ctx)

    record_type: IdListRecordType = (
        "group" if site_kind(site_id) == "orthomcl" else "transcript"
    )
    try:
        dataset = await counted_id_list(
            site_id,
            clean_ids,
            record_type=record_type,
            strategy_name=clean_label,
        )
    except (EmptyIdListError, IdListStepCountError) as exc:
        raise ModelRetry(str(exc)) from exc
    leaf = StrategyStepNode(
        id=f"gene_list_{uuid4().hex[:8]}",
        search_name=dataset.search_name,
        display_name=clean_label,
        parameters=dataset.params(),
    )
    root = (
        leaf
        if combine_with_current is None or current_root is None
        else StrategyStepNode(
            id=f"combine_{uuid4().hex[:8]}",
            search_name=COMBINE_SEARCH_NAME,
            operator=combine_with_current,
            primary_input=current_root,
            secondary_input=leaf,
        )
    )
    written = await written_tree(inner_context(ctx), root, description=description)
    if written is None:
        return no_graph(inner_context(ctx), None)
    ctx.deps.state.turn_markers.committed_gene_lists.append(
        CommittedGeneList(
            step_id=leaf.id,
            label=clean_label,
            submitted_count=len(clean_ids),
            description=(description or "").strip(),
        )
    )
    payload: JSONObject = {**written.payload, "submittedCount": len(clean_ids)}
    return with_summary(
        payload,
        action=f"Saved {len(clean_ids):,} IDs as strategy step",
        result=written.size,
        ctx=ctx,
        status=written.status,
        extra=written.chunks,
    )
