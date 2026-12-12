"""In-turn draft workspace tools: batched probing, local combines, and commit."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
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
from veupathdb.errors import VEuPathDBError, WDKError

from strategist.ai.lead.deps import LeadDeps
from strategist.ai.lead.dispatch_context import inner_context
from strategist.ai.single.replacing import ask_before_replacing
from strategist.ai.tools.standalone._draft_helpers import (
    MAX_SAMPLE_CAP,
    SAMPLE_LIMIT,
    CombineDraftsResult,
    CombineFunnelStep,
    CombineSide,
    DraftOverlap,
    ProbeBatchResult,
    ProbeSearchEntry,
    check_entry_anchors,
    fetch_samples,
    normalize_combine_op,
    pairwise_overlaps,
    require_draft,
    resolve_combine_sides,
    set_combine,
    store_probed_draft,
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
from strategist.platform.refusals import ProblemsRefusal
from strategist.services.evidence.comparisons import run_probe_search
from strategist.services.experiment.draft_probe import ProbedSearch
from strategist.services.experiment.variant_comparison import VariantInput, VariantSpec
from strategist.services.strategies.reconcile_draft import reconcile_committed_draft

_MAX_PROBE_BATCH = 8
_PAIR_COUNT = 2
_HTTP_BAD_REQUEST = 400
_HTTP_UNPROCESSABLE = 422


@dataclass(frozen=True, slots=True)
class _ProbedItem:
    spec: VariantSpec
    probed: ProbedSearch


@dataclass(frozen=True, slots=True)
class _FailedProbe:
    error: str
    exc: Exception


async def _run_one_probe(
    ctx: RunContext[LeadDeps],
    search: VariantInput,
    *,
    sample_limit: int,
    extra_columns: tuple[str, ...],
) -> _ProbedItem | _FailedProbe:
    try:
        spec = await build_search(ctx, search, record_type=TRANSCRIPT_RECORD_CLASS)
        probed = await run_probe_search(
            ctx.deps.site_id,
            spec,
            sample_limit=sample_limit,
            extra_columns=extra_columns,
        )
    except WDKError as exc:
        if exc.status in {_HTTP_BAD_REQUEST, _HTTP_UNPROCESSABLE}:
            return _FailedProbe(error=str(exc), exc=exc)
        raise
    except (ModelRetry, VEuPathDBError) as exc:
        return _FailedProbe(error=str(exc), exc=exc)
    return _ProbedItem(spec=spec, probed=probed)


async def probe_search(
    ctx: RunContext[LeadDeps],
    searches: Annotated[
        list[VariantInput], Field(min_length=1, max_length=_MAX_PROBE_BATCH)
    ],
    extra_columns: list[str] | None = None,
    check_gene_ids: list[str] | None = None,
    sample_limit: Annotated[int, Field(ge=0, le=MAX_SAMPLE_CAP)] = SAMPLE_LIMIT,
) -> ToolReturn[ProbeBatchResult]:
    """Run 1 to 8 searches concurrently without creating strategy steps, keeping
    each result in this turn's draft workspace.

    Inspect counts, genome percentage, organism spread, sample genes, anchor
    checks, pairwise overlaps, and sanity flags before combining or committing.

    Args:
        searches: 1 to 8 searches (or variants of one search) to probe.
        extra_columns: Optional extra columns to include on sample gene records.
        check_gene_ids: Optional known anchor gene IDs to check for presence in
            each probed draft.
        sample_limit: Max sample genes returned per probe (0 to 20, default 12).
    """
    cols = tuple(extra_columns or ())
    outcomes = await asyncio.gather(
        *(
            _run_one_probe(ctx, search, sample_limit=sample_limit, extra_columns=cols)
            for search in searches
        )
    )
    entries: list[ProbeSearchEntry] = []
    stored_entries: list[DraftEntry] = []
    failed_probes: list[_FailedProbe] = []
    last_handle: str | None = None
    for search, outcome in zip(searches, outcomes, strict=True):
        if isinstance(outcome, _FailedProbe):
            failed_probes.append(outcome)
            entries.append(ProbeSearchEntry(label=search.label, error=outcome.error))
            continue
        draft_entry, entry = store_probed_draft(
            ctx.deps.drafts, outcome.spec, outcome.probed, check_gene_ids
        )
        last_handle = draft_entry.summary.handle
        stored_entries.append(draft_entry)
        entries.append(entry)

    if not stored_entries:
        if len(failed_probes) == 1 and isinstance(
            failed_probes[0].exc, ProblemsRefusal
        ):
            raise failed_probes[0].exc
        errors = "; ".join(f"{e.label}: {e.error}" for e in entries if e.error)
        raise ModelRetry(errors)

    overlaps = (
        pairwise_overlaps(stored_entries) if len(stored_entries) >= _PAIR_COUNT else []
    )
    has_error = any(e.error is not None for e in entries)
    has_warn = has_error or any(bool(e.flags) for e in entries)
    if len(stored_entries) == 1 and len(entries) == 1:
        only = entries[0]
        action = f"Probed {only.label}"
        count = only.total_count or 0
        res_line = counted_records(count, stored_entries[0].summary.record_type)
        status: ToolSummaryStatus = (
            "empty" if count == 0 else ("warn" if has_warn else "ok")
        )
    else:
        action = f"Probed {len(entries)} searches"
        res_line = f"{len(stored_entries)} of {len(entries)} drafted"
        status = "warn" if has_warn else "ok"
    return with_summary(
        ProbeBatchResult(probes=entries, overlaps=overlaps),
        action=action,
        result=res_line,
        ctx=ctx,
        status=status,
        extra=[draft_snapshot_chunk(ctx.deps.drafts, active_handle=last_handle)],
    )


def _fold_combine(
    sides: list[CombineSide], op: CombineOp, handle: str, final_label: str
) -> tuple[
    StrategyStepNode,
    frozenset[tuple[str, ...]],
    frozenset[str],
    list[DraftFlag],
    list[CombineFunnelStep],
]:
    use_keys = all(bool(side.record_keys) for side in sides)
    keys = sides[0].record_keys if use_keys else frozenset()
    genes = sides[0].gene_ids
    ast = sides[0].ast
    organisms = list(sides[0].organisms)
    flags: list[DraftFlag] = []
    funnel: list[CombineFunnelStep] = [
        CombineFunnelStep(
            handle=sides[0].handle,
            label=sides[0].label,
            input_count=len(genes),
            cumulative_count=len(genes),
        )
    ]

    for idx, side in enumerate(sides[1:], start=1):
        prev_count = len(genes)
        if use_keys:
            keys = set_combine(op, keys, side.record_keys)
            genes = frozenset(k[0] for k in keys if k and k[0])
        else:
            genes = set_combine(op, genes, side.gene_ids)
        after_count = len(genes)
        funnel.append(
            CombineFunnelStep(
                handle=side.handle,
                label=side.label,
                input_count=len(side.gene_ids),
                cumulative_count=after_count,
                kept_percent=(
                    round((after_count / prev_count) * 100.0, 2)
                    if op != CombineOp.UNION and prev_count > 0
                    else None
                ),
                added_count=(after_count - prev_count)
                if op == CombineOp.UNION
                else None,
            )
        )
        is_last = idx == len(sides) - 1
        flags = combine_sanity_flags(
            operator=op,
            left_count=prev_count,
            right_count=len(side.gene_ids),
            combined_count=after_count,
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
    return ast, keys, genes, flags, funnel


async def combine_drafts(
    ctx: RunContext[LeadDeps],
    handles: Annotated[list[str], Field(min_length=2)],
    operator: CombineOp,
    *,
    label: str | None = None,
    check_gene_ids: list[str] | None = None,
    extra_columns: list[str] | None = None,
    sample_limit: Annotated[int, Field(ge=0, le=MAX_SAMPLE_CAP)] = SAMPLE_LIMIT,
) -> ToolReturn[CombineDraftsResult]:
    """Combine two or more drafted steps locally using INTERSECT, UNION, or MINUS.

    Pass 3+ handles in one call for same-operator UNION or INTERSECT chains;
    ``funnel`` reports the cumulative count after every input handle.
    """
    op = normalize_combine_op(operator)
    sides = await resolve_combine_sides(ctx, handles)
    handle = ctx.deps.drafts.next_handle()
    effective_label = label or f" {op.value} ".join(side.label for side in sides)
    combined_ast, combined_keys, combined_genes, flags, funnel = _fold_combine(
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

    target_ids = sorted(combined_genes)[:sample_limit]
    known: dict[str, DraftSampleRecord] = {}
    if not extra_columns:
        for side in reversed(sides):
            known.update(side.samples_by_id)
    missing = [gid for gid in target_ids if gid not in known]
    if missing:
        known.update(
            await fetch_samples(
                ctx.deps.site_id,
                sides[-1].record_type,
                missing,
                extra_columns=extra_columns or (),
            )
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
        kept_percent=kept_percent,
        added_count=added_count,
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
    held, not_held, unread = check_entry_anchors(
        ctx.deps.drafts, handle, check_gene_ids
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
        funnel=funnel,
        held_anchors=held,
        not_held_anchors=not_held,
        unread_anchors=unread,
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
    "DraftOverlap",
    "ProbeBatchResult",
    "ProbeSearchEntry",
    "combine_drafts",
    "commit_strategy",
    "probe_search",
]
