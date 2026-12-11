"""In-turn draft workspace tools: probe searches, combine sets, inspect samples, and commit."""

from __future__ import annotations

from assistant_core.graph.stream_events import ToolSummaryStatus
from assistant_core.graph.tool_summary import with_summary
from assistant_core.platform.types import JSONObject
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
    SUPPORTED_COMBINE_OPS,
    CombineDraftsResult,
    InspectDraftResult,
    ProbeSearchResult,
    current_strategy_side,
    draft_side,
    fetch_samples,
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
    DraftSampleRecord,
    DraftStepSummary,
    combine_sanity_flags,
)
from strategist.services.evidence.comparisons import run_probe_search
from strategist.services.experiment.variant_comparison import VariantInput
from strategist.services.strategies.reconcile_draft import reconcile_committed_draft

_MAX_INSPECT_LIMIT = 20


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


async def combine_drafts(
    ctx: RunContext[LeadDeps],
    left_handle: str,
    right_handle: str,
    operator: CombineOp,
    label: str | None = None,
) -> ToolReturn[CombineDraftsResult]:
    """Combine two drafted steps (or ``"current_strategy"`` with a draft) locally
    using exact set operations, returning attrition, flags, and sample genes.
    """
    if operator not in SUPPORTED_COMBINE_OPS:
        msg = (
            f"combine_drafts supports INTERSECT, UNION, and MINUS, not "
            f"{operator.value}. Use build_strategy or apply_operations."
        )
        raise ModelRetry(msg)
    if left_handle == right_handle:
        msg = "Cannot combine a draft with itself; pass two distinct handles."
        raise ModelRetry(msg)
    right = draft_side(require_draft(ctx.deps.drafts, right_handle))
    left = (
        await current_strategy_side(ctx)
        if left_handle == "current_strategy"
        else draft_side(require_draft(ctx.deps.drafts, left_handle))
    )
    if left.record_keys and right.record_keys:
        combined_keys = set_combine(operator, left.record_keys, right.record_keys)
        combined_genes = frozenset(k[0] for k in combined_keys if k and k[0])
    else:
        combined_keys = frozenset()
        combined_genes = set_combine(operator, left.gene_ids, right.gene_ids)

    left_count, right_count = len(left.gene_ids), len(right.gene_ids)
    combined_count = len(combined_genes)
    kept_percent = (
        round((combined_count / left_count) * 100.0, 2) if left_count > 0 else None
    )
    flags = combine_sanity_flags(
        operator=operator,
        left_count=left_count,
        right_count=right_count,
        combined_count=combined_count,
        left_organisms=left.organisms,
        right_organisms=right.organisms,
    )
    target_ids = sorted(combined_genes)[:SAMPLE_LIMIT]
    known: dict[str, DraftSampleRecord] = {**right.samples_by_id, **left.samples_by_id}
    missing = [gid for gid in target_ids if gid not in known]
    if missing:
        known.update(await fetch_samples(ctx.deps.site_id, right.record_type, missing))
    sample_genes = [known[gid] for gid in target_ids if gid in known]
    handle = ctx.deps.drafts.next_handle()
    effective_label = label or f"{left.label} {operator.value} {right.label}"
    combined_ast = StrategyStepNode(
        id=handle,
        search_name=COMBINE_SEARCH_NAME,
        display_name=effective_label,
        operator=operator,
        primary_input=left.ast,
        secondary_input=right.ast,
    )
    summary = DraftStepSummary(
        handle=handle,
        kind="combine",
        label=effective_label,
        record_type=right.record_type,
        operator=operator,
        left_handle=left_handle,
        right_handle=right_handle,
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
        operator=operator,
        left_handle=left_handle,
        right_handle=right_handle,
        left_count=left_count,
        right_count=right_count,
        combined_count=combined_count,
        kept_percent=kept_percent,
        sample_genes=sample_genes,
        flags=flags,
    )
    status: ToolSummaryStatus = (
        "empty" if combined_count == 0 else ("warn" if flags else "ok")
    )
    return with_summary(
        result,
        action=f"Combined {left_handle} and {right_handle}",
        result=counted_records(combined_count, right.record_type),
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
        extra=[draft_snapshot_chunk(ctx.deps.drafts, active_handle=handle)],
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
