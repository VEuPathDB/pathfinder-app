"""First-class orthology transform tool wrapping GenesByOrthologs."""

from __future__ import annotations

from typing import Annotated, Literal

from assistant_core.graph.tool_summary import with_summary
from assistant_core.platform.types import JSONObject
from pydantic import Field, JsonValue
from pydantic_ai import ModelRetry, RunContext
from pydantic_ai.messages import ToolReturn
from pydantic_ai.tools import ToolDefinition
from veupathdb.domain.strategy import (
    COMBINE_SEARCH_NAME,
    CombineOp,
    StrategyStepNode,
    clone_with_fresh_ids,
    extract_output_organisms,
    generate_step_id,
    rebuild_tree,
    walk,
)
from veupathdb.errors import VEuPathDBError
from veupathdb_mcp.catalog import organism_parameter_of

from strategist.ai.lead.deps import LeadDeps
from strategist.ai.lead.dispatch_context import inner_context
from strategist.ai.tools.standalone._step_read import held_step
from strategist.ai.tools.standalone.stated_typing import StatedStepNode, typed_tree
from strategist.ai.tools.standalone.strategy import written_tree
from strategist.ai.tools.standalone.strategy_refusals import (
    departures_refused,
    no_graph,
)
from strategist.domain.strategy.organism_remedy import ORTHOLOGY_TRANSFORM
from strategist.domain.strategy.session import not_a_step
from strategist.services.strategies.organism_params import (
    organism_parameters,
    tree_dataset_organisms,
)
from strategist.services.strategies.record_classes import (
    search_record_types,
    site_transforms,
)
from strategist.services.strategies.sheet_params import catalog_search_definition


async def offered_where_orthology_transform_exists(
    ctx: RunContext[LeadDeps], tool_def: ToolDefinition
) -> ToolDefinition | None:
    """Offer ``map_orthologs`` when the conversation has a strategy and the site serves ``GenesByOrthologs``."""
    graph = ctx.deps.runtime.strategy_session.get_graph(None)
    if graph is None or not graph.steps:
        return None
    try:
        transforms = await site_transforms(ctx.deps.site_id)
    except VEuPathDBError:
        return tool_def
    return tool_def if ORTHOLOGY_TRANSFORM in transforms else None


async def _ortholog_param_names(site_id: str) -> tuple[str, str | None]:
    listed = await search_record_types(site_id, [ORTHOLOGY_TRANSFORM])
    record_type = listed.get(ORTHOLOGY_TRANSFORM)
    if record_type is None:
        msg = f"{site_id} does not serve {ORTHOLOGY_TRANSFORM}."
        raise ModelRetry(msg)
    definition = await catalog_search_definition(
        site_id, record_type, ORTHOLOGY_TRANSFORM
    )
    params = definition.parameters or []
    org_param = await organism_parameter_of(site_id, params) or "organism"
    synteny_param = next((p.name for p in params if "synten" in p.name.lower()), None)
    return org_param, synteny_param


async def _infer_source_organisms(
    site_id: str, source_node: StrategyStepNode
) -> list[str]:
    search_names = {
        node.search_name
        for node in walk(source_node)
        if node.search_name and node.infer_kind() != "combine"
    }
    org_marks = await organism_parameters(site_id, search_names)
    datasets = await tree_dataset_organisms(site_id, source_node, org_marks)
    inferred = extract_output_organisms(source_node, org_marks, datasets)
    if not inferred:
        msg = (
            "Could not infer source organisms from the current strategy; pass "
            "source_organisms explicitly (for example ['Plasmodium falciparum 3D7'])."
        )
        raise ModelRetry(msg)
    return sorted(inferred)


async def map_orthologs(
    ctx: RunContext[LeadDeps],
    target_organisms: Annotated[list[str], Field(min_length=1)],
    *,
    return_mode: Literal["target_genes", "source_genes_with_ortholog"] = "target_genes",
    syntenic_only: bool = False,
    source_organisms: list[str] | None = None,
    step_id: str | None = None,
) -> ToolReturn[JSONObject]:
    """Transform the current strategy's genes to orthologs in target organisms.

    In ``target_genes`` mode (default), wraps the step in ``GenesByOrthologs``
    so the result holds the orthologs in ``target_organisms``. In
    ``source_genes_with_ortholog`` mode, transforms forward to
    ``target_organisms``, back to ``source_organisms``, and intersects with the
    original genes to keep only source-organism genes that have orthologs in the
    target organisms. This wraps ``GenesByOrthologs`` (OrthoMCL group
    expansion, which includes paralogs); for per-organism single-copy or
    paralog-count filtering on organisms held here, compose with
    ``GenesByParalogCount``.

    Args:
        target_organisms: One or more target organisms (from the site's organism
            vocabulary).
        return_mode: ``'target_genes'`` to switch to target-organism orthologs,
            or ``'source_genes_with_ortholog'`` to filter source genes that have
            orthologs in ``target_organisms``.
        syntenic_only: Require syntenic orthologs when supported by the site.
        source_organisms: Optional source organism names for
            ``source_genes_with_ortholog`` when not uniquely implied by the step.
        step_id: Optional strategy step ID to transform; defaults to the root.
    """
    inner = inner_context(ctx)
    session = ctx.deps.strategy_session
    graph = session.get_graph(None)
    if graph is None:
        return no_graph(inner, None)
    target_id = step_id if step_id is not None else graph.primary_root_id()
    if target_id is None:
        raise ModelRetry(not_a_step("root", sorted(graph.steps)))
    held_step(graph, target_id)

    org_param, synteny_param = await _ortholog_param_names(ctx.deps.site_id)
    if syntenic_only and synteny_param is None:
        msg = f"{ctx.deps.site_id}'s {ORTHOLOGY_TRANSFORM} does not support synteny filtering."
        raise ModelRetry(msg)

    def _raw_params(organisms: list[str]) -> dict[str, JsonValue]:
        raw: dict[str, JsonValue] = {org_param: list(organisms)}
        if syntenic_only and synteny_param is not None:
            raw[synteny_param] = "yes"
        return raw

    source_node = rebuild_tree(target_id, graph.steps)
    with departures_refused():
        typed_forward = await typed_tree(
            inner.deps.resolving(),
            StatedStepNode(
                search_name=ORTHOLOGY_TRANSFORM,
                parameters=_raw_params(target_organisms),
            ),
        )
    if return_mode == "source_genes_with_ortholog":
        # Clone the transformed branch so source_node keeps its step IDs on the
        # primary combine input without duplicating IDs across both branches.
        forward_node = typed_forward.model_copy(
            update={"primary_input": clone_with_fresh_ids(source_node)}
        )
        src_orgs = (
            list(source_organisms)
            if source_organisms is not None
            else await _infer_source_organisms(ctx.deps.site_id, source_node)
        )
        with departures_refused():
            typed_reverse = await typed_tree(
                inner.deps.resolving(),
                StatedStepNode(
                    search_name=ORTHOLOGY_TRANSFORM,
                    parameters=_raw_params(src_orgs),
                ),
            )
        reverse_node = typed_reverse.model_copy(update={"primary_input": forward_node})
        next_root = StrategyStepNode(
            id=generate_step_id(),
            search_name=COMBINE_SEARCH_NAME,
            operator=CombineOp.INTERSECT,
            primary_input=source_node,
            secondary_input=reverse_node,
        )
        action = (
            f"Filtered to source genes with orthologs in {', '.join(target_organisms)}"
        )
    else:
        next_root = typed_forward.model_copy(update={"primary_input": source_node})
        action = f"Mapped orthologs to {', '.join(target_organisms)}"

    written = await written_tree(inner, next_root)
    if written is None:
        return no_graph(inner, None)
    return with_summary(
        written.payload,
        action=action,
        result=written.size,
        ctx=ctx,
        status=written.status,
        extra=written.chunks,
    )


__all__ = ["map_orthologs", "offered_where_orthology_transform_exists"]
