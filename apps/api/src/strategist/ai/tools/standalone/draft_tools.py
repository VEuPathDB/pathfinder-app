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
from veupathdb.domain.strategy import CombineOp
from veupathdb.errors import VEuPathDBError, WDKError

from strategist.ai.lead.deps import LeadDeps
from strategist.ai.lead.dispatch_context import inner_context
from strategist.ai.single.replacing import ask_before_replacing
from strategist.ai.tools.standalone._draft_combine import (
    evaluate_combine_anchors,
    fold_combine,
)
from strategist.ai.tools.standalone._draft_helpers import (
    MAX_SAMPLE_CAP,
    SAMPLE_LIMIT,
    CombineDraftsResult,
    DraftOverlap,
    ProbeBatchResult,
    ProbeSearchEntry,
    fetch_samples,
    normalize_combine_op,
    pairwise_overlaps,
    require_draft,
    resolve_combine_sides,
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
    DraftSampleRecord,
    DraftStepSummary,
    redundant_commit_reason,
)
from strategist.domain.strategy.draft_guardrails import duplicated_subtree_commit_reason
from strategist.platform.refusals import ProblemsRefusal
from strategist.services.evidence.comparisons import run_probe_search
from strategist.services.experiment.draft_probe import ProbedSearch
from strategist.services.experiment.variant_comparison import VariantInput, VariantSpec
from strategist.services.strategies.reconcile_draft import reconcile_committed_draft

_MAX_PROBE_BATCH = 8
_PAIR_COUNT = 2
_SHOWN_BATCH_ENTRIES = 3
_HTTP_BAD_REQUEST = 400
_HTTP_UNPROCESSABLE = 422
_HTTP_SERVER_ERROR = 500
_COMBINE_VERBS: dict[CombineOp, str] = {
    CombineOp.INTERSECT: "Intersected",
    CombineOp.UNION: "Unioned",
    CombineOp.MINUS: "Subtracted",
}


def _batch_probe_result_line(entries: list[ProbeSearchEntry]) -> str:
    parts: list[str] = []
    for entry in entries[:_SHOWN_BATCH_ENTRIES]:
        shown = entry.search_display_name or entry.label
        if entry.total_count is None:
            parts.append(f"{shown}: failed")
        else:
            parts.append(f"{shown}: {entry.total_count:,}")
    extra = len(entries) - len(parts)
    if extra > 0:
        parts.append(f"+{extra} more")
    return ", ".join(parts)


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
    probing = False
    try:
        spec = await build_search(ctx, search, record_type=TRANSCRIPT_RECORD_CLASS)
        probing = True
        probed = await run_probe_search(
            ctx.deps.site_id,
            spec,
            sample_limit=sample_limit,
            extra_columns=extra_columns,
        )
    except WDKError as exc:
        if exc.status in {_HTTP_BAD_REQUEST, _HTTP_UNPROCESSABLE}:
            return _FailedProbe(error=str(exc), exc=exc)
        if probing and exc.status == _HTTP_SERVER_ERROR:
            return _FailedProbe(
                error=(
                    f"Temporary probe failed on the site (HTTP {exc.status}); "
                    "materialize this search with build_strategy instead of "
                    "retrying probe_search."
                ),
                exc=exc,
            )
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
        shown = only.search_display_name or only.label
        action = f'Checked search "{shown}"'
        count = only.total_count or 0
        res_line = counted_records(count, stored_entries[0].summary.record_type)
        status: ToolSummaryStatus = (
            "empty" if count == 0 else ("warn" if has_warn else "ok")
        )
    else:
        action = f"Checked {len(entries)} searches"
        res_line = _batch_probe_result_line(entries)
        status = "warn" if has_warn else "ok"
    return with_summary(
        ProbeBatchResult(probes=entries, overlaps=overlaps),
        action=action,
        result=res_line,
        ctx=ctx,
        status=status,
        extra=[draft_snapshot_chunk(ctx.deps.drafts, active_handle=last_handle)],
    )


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
    combined_ast, combined_keys, combined_genes, flags, funnel = fold_combine(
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
    held, not_held, unread, flags = evaluate_combine_anchors(
        ctx.deps.drafts, handle, check_gene_ids, flags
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
    verb = _COMBINE_VERBS.get(op, "Combined")
    action = (
        f"{verb} {sides[0].label} and {sides[1].label}"
        if len(sides) == _PAIR_COUNT
        else f"{verb} {len(sides)} steps: {effective_label}"
    )
    res_line = counted_records(combined_count, sides[-1].record_type)
    if kept_percent is not None and combined_count > 0:
        res_line = f"{res_line} ({kept_percent:.0f}% kept)"
    elif added_count is not None:
        res_line = f"{res_line} (+{added_count:,})"
    return with_summary(
        result,
        action=action,
        result=res_line,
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
    require_draft(ctx.deps.drafts, draft_handle)
    tree, expected_counts = ctx.deps.drafts.materialize_for_commit(draft_handle)
    if (
        reason := redundant_commit_reason(ctx.deps.drafts, draft_handle, tree)
    ) is not None:
        raise ModelRetry(reason)
    if (reason := duplicated_subtree_commit_reason(draft_handle, tree)) is not None:
        raise ModelRetry(reason)
    ask_before_replacing(ctx)
    inner = inner_context(ctx)
    written = await written_tree(inner, tree, description=description)
    if written is None:
        return no_graph(inner, None)
    session = ctx.deps.strategy_session
    graph = session.get_graph(None)
    actual_counts = built_counts(graph, session.sync_state).by_step
    reconciliation = reconcile_committed_draft(expected_counts, actual_counts)
    ctx.deps.drafts.mark_committed()
    payload: JSONObject = {
        **written.payload,
        "reconciliation": reconciliation.model_dump(by_alias=True, mode="json"),
    }
    return with_summary(
        payload,
        action="Saved the strategy",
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
