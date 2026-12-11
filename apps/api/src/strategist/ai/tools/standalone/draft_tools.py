"""In-turn draft workspace tools: probe searches, combine sets, inspect samples, and commit."""

from __future__ import annotations

from typing import Annotated

from assistant_core.graph.stream_events import ToolSummaryStatus
from assistant_core.graph.tool_summary import with_summary
from assistant_core.platform.types import JSONObject
from pydantic import Field
from pydantic_ai import ModelRetry, RunContext
from pydantic_ai.messages import ToolReturn
from veupathdb.domain.strategy import (
    COMBINE_SEARCH_NAME,
    CombineOp,
    StrategyStepNode,
)

from strategist.ai.lead.deps import LeadDeps
from strategist.ai.lead.dispatch_context import inner_context
from strategist.ai.single.replacing import ask_before_replacing
from strategist.ai.tools.standalone._draft_helpers import (
    SAMPLE_LIMIT,
    CombineDraftsResult,
    CombineSide,
    InspectDraftResult,
    ProbeSearchResult,
    current_strategy_side,
    draft_side,
    fetch_samples,
    normalize_combine_op,
    require_draft,
    set_combine,
)
from strategist.ai.tools.standalone.search_reads import build_search
from strategist.ai.tools.standalone.strategy import written_tree
from strategist.ai.tools.standalone.strategy_refusals import no_graph
from strategist.ai.tools.standalone.stream_parts import draft_snapshot_chunk
from strategist.domain.count_words import counted_records
from strategist.domain.gene_homes import TRANSCRIPT_RECORD_CLASS
from strategist.domain.strategy.build_outcome import built_counts
from strategist.domain.strategy.draft import (
    DraftEntry,
    DraftFlag,
    DraftSampleRecord,
    DraftStepSummary,
    combine_sanity_flags,
)
from strategist.services.evidence.comparisons import run_probe_search
from strategist.services.experiment.variant_comparison import VariantInput
from strategist.services.strategies.reconcile_draft import reconcile_committed_draft

_MAX_INSPECT_LIMIT = 20
_PAIR_COUNT = 2


async def probe_search(
    ctx: RunContext[LeadDeps],
    search: VariantInput,
    extra_columns: list[str] | None = None,
) -> ToolReturn[ProbeSearchResult]:
    """Run one search against WDK without creating a strategy step, and keep it
    in this turn's draft workspace.

    Inspect the returned count, genome percentage, organism spread, sample gene
    products, and sanity flags before combining drafts or committing a strategy.
    """
    spec = await build_search(ctx, search, record_type=TRANSCRIPT_RECORD_CLASS)
    probed = await run_probe_search(
        ctx.deps.site_id, spec, extra_columns=extra_columns or ()
    )
    handle = ctx.deps.drafts.next_handle()
    ast_node = StrategyStepNode(
        id=handle,
        search_name=spec.search_name,
        display_name=spec.label,
        parameters=dict(spec.parameters),
    )
    summary = DraftStepSummary(
        handle=handle,
        kind="leaf",
        label=spec.label,
        search_name=spec.search_name,
        record_type=spec.record_type,
        total_count=probed.total_count,
        genome_percent=probed.genome_percent,
        read_to_cap=probed.read_to_cap,
        parameters=probed.effective_params,
        flags=probed.flags,
        sample_genes=probed.sample_genes,
        organisms=probed.organisms,
    )
    ctx.deps.drafts.add(
        DraftEntry(
            summary=summary,
            ast=ast_node,
            record_keys=probed.record_keys,
            gene_ids=probed.gene_ids,
            samples_by_id={s.gene_id: s for s in probed.sample_genes},
        )
    )
    result = ProbeSearchResult(
        handle=handle,
        label=spec.label,
        total_count=probed.total_count,
        genome_percent=probed.genome_percent,
        read_to_cap=probed.read_to_cap,
        effective_params=probed.effective_params,
        organisms=probed.organisms,
        sample_genes=probed.sample_genes,
        flags=probed.flags,
    )
    status: ToolSummaryStatus = (
        "empty" if probed.total_count == 0 else ("warn" if probed.flags else "ok")
    )
    return with_summary(
        result,
        action=f"Probed {spec.label}",
        result=counted_records(probed.total_count, spec.record_type),
        ctx=ctx,
        status=status,
        extra=[draft_snapshot_chunk(ctx.deps.drafts, active_handle=handle)],
    )


async def _resolve_combine_sides(
    ctx: RunContext[LeadDeps], handles: list[str]
) -> list[CombineSide]:
    if len(set(handles)) != len(handles):
        msg = "Cannot combine a draft with itself; pass distinct handles."
        raise ModelRetry(msg)
    if "current_strategy" in handles[1:]:
        msg = '"current_strategy" may only appear as the first handle in handles.'
        raise ModelRetry(msg)
    sides: list[CombineSide] = []
    for index, handle in enumerate(handles):
        if index == 0 and handle == "current_strategy":
            sides.append(await current_strategy_side(ctx))
        else:
            sides.append(draft_side(require_draft(ctx.deps.drafts, handle)))
    return sides


def _fold_combine(
    sides: list[CombineSide], op: CombineOp, handle: str, final_label: str
) -> tuple[
    StrategyStepNode,
    frozenset[tuple[str, ...]],
    frozenset[str],
    list[DraftFlag],
]:
    use_keys = all(bool(side.record_keys) for side in sides)
    keys = sides[0].record_keys if use_keys else frozenset()
    genes = sides[0].gene_ids
    ast = sides[0].ast
    organisms = list(sides[0].organisms)
    flags: list[DraftFlag] = []

    for idx, side in enumerate(sides[1:], start=1):
        prev_count = len(genes)
        if use_keys:
            keys = set_combine(op, keys, side.record_keys)
            genes = frozenset(k[0] for k in keys if k and k[0])
        else:
            genes = set_combine(op, genes, side.gene_ids)
        is_last = idx == len(sides) - 1
        flags = combine_sanity_flags(
            operator=op,
            left_count=prev_count,
            right_count=len(side.gene_ids),
            combined_count=len(genes),
            left_organisms=organisms,
            right_organisms=side.organisms,
        )
        organisms = list(dict.fromkeys([*organisms, *side.organisms]))
        ast = StrategyStepNode(
            id=handle if is_last else f"{handle}_part_{idx}",
            search_name=COMBINE_SEARCH_NAME,
            display_name=final_label
            if is_last
            else f"{sides[0].label} {op.value} ... ({idx + 1})",
            operator=op,
            primary_input=ast,
            secondary_input=side.ast,
        )
    if len(sides) > _PAIR_COUNT and op != CombineOp.UNION and len(genes) > 0:
        flags = combine_sanity_flags(
            operator=op,
            left_count=len(sides[0].gene_ids),
            right_count=len(sides[-1].gene_ids),
            combined_count=len(genes),
            left_organisms=sides[0].organisms,
            right_organisms=sides[-1].organisms,
        )
    return ast, keys, genes, flags


async def combine_drafts(
    ctx: RunContext[LeadDeps],
    handles: Annotated[list[str], Field(min_length=2)],
    operator: CombineOp,
    label: str | None = None,
) -> ToolReturn[CombineDraftsResult]:
    """Combine two or more drafted steps (or ``"current_strategy"`` first)
    locally using exact INTERSECT, UNION, or MINUS operations.
    """
    op = normalize_combine_op(operator)
    sides = await _resolve_combine_sides(ctx, handles)
    handle = ctx.deps.drafts.next_handle()
    effective_label = label or f" {op.value} ".join(side.label for side in sides)
    combined_ast, combined_keys, combined_genes, flags = _fold_combine(
        sides, op, handle, effective_label
    )

    input_counts = [len(side.gene_ids) for side in sides]
    combined_count = len(combined_genes)
    if op == CombineOp.UNION:
        kept_percent: float | None = None
        added_count: int | None = combined_count - input_counts[0]
    else:
        kept_percent = (
            round((combined_count / input_counts[0]) * 100.0, 2)
            if input_counts[0] > 0
            else None
        )
        added_count = None

    target_ids = sorted(combined_genes)[:SAMPLE_LIMIT]
    known: dict[str, DraftSampleRecord] = {}
    for side in reversed(sides):
        known.update(side.samples_by_id)
    missing = [gid for gid in target_ids if gid not in known]
    if missing:
        known.update(
            await fetch_samples(ctx.deps.site_id, sides[-1].record_type, missing)
        )
    sample_genes = [known[gid] for gid in target_ids if gid in known]

    summary = DraftStepSummary(
        handle=handle,
        kind="combine",
        label=effective_label,
        record_type=sides[-1].record_type,
        operator=op,
        left_handle=handles[0],
        right_handle=handles[-1],
        input_handles=list(handles),
        total_count=combined_count,
        flags=flags,
        sample_genes=sample_genes,
    )
    ctx.deps.drafts.add(
        DraftEntry(
            summary=summary,
            ast=combined_ast,
            record_keys=combined_keys,
            gene_ids=combined_genes,
            samples_by_id={
                gid: rec for gid, rec in known.items() if gid in combined_genes
            },
        )
    )
    result = CombineDraftsResult(
        handle=handle,
        label=effective_label,
        operator=op,
        handles=list(handles),
        input_counts=input_counts,
        combined_count=combined_count,
        kept_percent=kept_percent,
        added_count=added_count,
        sample_genes=sample_genes,
        flags=flags,
    )
    status: ToolSummaryStatus = (
        "empty" if combined_count == 0 else ("warn" if flags else "ok")
    )
    action = (
        f"Combined {sides[0].label} and {sides[1].label}"
        if len(sides) == _PAIR_COUNT
        else f"Combined {len(sides)} drafts: {effective_label}"
    )
    return with_summary(
        result,
        action=action,
        result=counted_records(combined_count, sides[-1].record_type),
        ctx=ctx,
        status=status,
        extra=[draft_snapshot_chunk(ctx.deps.drafts, active_handle=handle)],
    )


async def inspect_draft(
    ctx: RunContext[LeadDeps],
    handle: str,
    anchor_genes: list[str] | None = None,
    sample_limit: int = 20,
    extra_columns: list[str] | None = None,
) -> ToolReturn[InspectDraftResult]:
    """Check whether known anchor genes appear in a drafted step and inspect
    up to 20 sample gene records with optional extra columns.
    """
    entry = require_draft(ctx.deps.drafts, handle)
    anchors = list(dict.fromkeys(anchor_genes or ()))
    held_anchors = [gid for gid in anchors if gid in entry.gene_ids]
    if entry.summary.read_to_cap:
        not_held_anchors: list[str] = []
        unread_anchors = [gid for gid in anchors if gid not in entry.gene_ids]
    else:
        not_held_anchors = [gid for gid in anchors if gid not in entry.gene_ids]
        unread_anchors = []
    checked = {
        **dict.fromkeys(held_anchors, True),
        **dict.fromkeys(not_held_anchors, False),
    }
    if checked:
        entry = ctx.deps.drafts.update_anchors(handle, checked)

    limit = max(0, min(sample_limit, _MAX_INSPECT_LIMIT))
    candidate_ids = (
        sorted(entry.gene_ids)
        if entry.gene_ids
        else [s.gene_id for s in entry.summary.sample_genes]
    )
    target_ids = candidate_ids[:limit]
    if not target_ids:
        sample_genes: list[DraftSampleRecord] = []
    elif extra_columns:
        fetched = await fetch_samples(
            ctx.deps.site_id,
            entry.summary.record_type,
            target_ids,
            extra_columns=extra_columns,
        )
        sample_genes = [fetched[gid] for gid in target_ids if gid in fetched]
    else:
        known = dict(entry.samples_by_id)
        missing = [gid for gid in target_ids if gid not in known]
        if missing:
            known.update(
                await fetch_samples(
                    ctx.deps.site_id, entry.summary.record_type, missing
                )
            )
        sample_genes = [known[gid] for gid in target_ids if gid in known]

    result = InspectDraftResult(
        handle=handle,
        label=entry.summary.label,
        total_count=entry.summary.total_count,
        read_to_cap=entry.summary.read_to_cap,
        held_anchors=held_anchors,
        not_held_anchors=not_held_anchors,
        unread_anchors=unread_anchors,
        sample_genes=sample_genes,
        flags=entry.summary.flags,
    )
    return with_summary(
        result,
        action=f"Inspected {entry.summary.label}",
        result=f"{len(held_anchors)} held, {len(sample_genes)} sampled",
        ctx=ctx,
        extra=(
            []
            if ctx.deps.drafts.committed
            else [draft_snapshot_chunk(ctx.deps.drafts, active_handle=handle)]
        ),
    )


async def commit_strategy(
    ctx: RunContext[LeadDeps],
    draft_handle: str,
    description: str | None = None,
) -> ToolReturn[JSONObject]:
    """Materialize a drafted step tree on the VEuPathDB site and reconcile
    each committed step's live WDK count against the draft prediction.
    """
    entry = require_draft(ctx.deps.drafts, draft_handle)
    ask_before_replacing(ctx)
    inner = inner_context(ctx)
    written = await written_tree(inner, entry.ast, description=description)
    if written is None:
        return no_graph(inner, None)
    session = ctx.deps.strategy_session
    graph = session.get_graph(None)
    actual_counts = built_counts(graph, session.sync_state).by_step
    expected_counts = ctx.deps.drafts.expected_step_counts(draft_handle)
    reconciliation = reconcile_committed_draft(expected_counts, actual_counts)
    ctx.deps.drafts.mark_committed()
    payload: JSONObject = {
        **written.payload,
        "reconciliation": reconciliation.model_dump(by_alias=True, mode="json"),
    }
    return with_summary(
        payload,
        action="Built the strategy",
        result=written.size,
        ctx=ctx,
        status=written.status,
        extra=[
            *written.chunks,
            draft_snapshot_chunk(ctx.deps.drafts, active_handle=draft_handle),
        ],
    )


__all__ = [
    "CombineDraftsResult",
    "InspectDraftResult",
    "ProbeSearchResult",
    "combine_drafts",
    "commit_strategy",
    "inspect_draft",
    "probe_search",
]
