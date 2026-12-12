"""Read-only comparison between any two draft handles or built strategy steps."""

from __future__ import annotations

from typing import Annotated

from assistant_core.graph.tool_summary import with_summary
from assistant_core.platform.pydantic_base import CamelModel
from pydantic import ConfigDict, Field
from pydantic_ai import ModelRetry, RunContext
from pydantic_ai.messages import ToolReturn

from strategist.ai.lead.deps import LeadDeps
from strategist.ai.tools.standalone._draft_helpers import (
    current_strategy_side,
    fetch_samples,
)
from strategist.domain.gene_homes import TRANSCRIPT_RECORD_CLASS
from strategist.domain.root_genes import STEP_IDS_CAP
from strategist.domain.strategy.draft import DraftSampleRecord
from strategist.services.gene_sets.step_genes import first_step_gene_ids

_MAX_DIFF_SAMPLES = 25


class DiffSide(CamelModel):
    model_config = ConfigDict(frozen=True)

    ref: str
    label: str
    count: int


class StepDiffResult(CamelModel):
    """Exact set difference between two drafted or built gene sets."""

    model_config = ConfigDict(frozen=True)

    side_a: DiffSide
    side_b: DiffSide
    overlap_count: int
    only_a_count: int
    only_b_count: int
    jaccard: float
    overlap_samples: list[DraftSampleRecord] = Field(default_factory=list)
    only_a_samples: list[DraftSampleRecord] = Field(default_factory=list)
    only_b_samples: list[DraftSampleRecord] = Field(default_factory=list)


async def _resolve_side(
    ctx: RunContext[LeadDeps], ref: str | int
) -> tuple[str, str, str, frozenset[str], dict[str, DraftSampleRecord]]:
    if ref == "current_strategy":
        side = await current_strategy_side(ctx)
        return (
            "current_strategy",
            side.label,
            side.record_type,
            side.gene_ids,
            dict(side.samples_by_id),
        )

    if isinstance(ref, str) and (draft := ctx.deps.drafts.get(ref)) is not None:
        if draft.summary.read_to_cap:
            msg = (
                f"Draft {ref!r} ({draft.summary.label}) exceeded the local read cap "
                "and cannot be diffed exactly."
            )
            raise ModelRetry(msg)
        return (
            ref,
            draft.summary.label,
            draft.summary.record_type,
            draft.gene_ids,
            dict(draft.samples_by_id),
        )

    session = ctx.deps.strategy_session
    sync = session.sync_state
    wdk_step_id: int | None = None
    match ref:
        case int():
            wdk_step_id = ref
        case str() if ref.isdigit():
            wdk_step_id = int(ref)
        case str() if sync is not None and ref in sync.wdk_step_ids:
            wdk_step_id = sync.wdk_step_ids[ref]

    step = None if wdk_step_id is None else session.held_wdk_step(wdk_step_id)
    if step is None or wdk_step_id is None:
        msg = (
            f"Unknown draft handle or built WDK step {ref!r}. Pass a draft handle "
            "from probe_search/combine_drafts, 'current_strategy', or a built WDK step ID."
        )
        raise ModelRetry(msg)

    read = await first_step_gene_ids(ctx.deps.site_id, wdk_step_id, limit=STEP_IDS_CAP)
    if read.total > len(read.gene_ids):
        msg = (
            f"Step {wdk_step_id} holds {read.total:,} genes, over the exact diff cap "
            f"of {STEP_IDS_CAP:,}."
        )
        raise ModelRetry(msg)
    return (
        f"{wdk_step_id}",
        step.display_label,
        TRANSCRIPT_RECORD_CLASS,
        frozenset(read.gene_ids),
        {},
    )


async def diff_steps(
    ctx: RunContext[LeadDeps],
    step_a: str | int,
    step_b: str | int,
    sample_limit: Annotated[int, Field(ge=0, le=_MAX_DIFF_SAMPLES)] = 10,
) -> ToolReturn[StepDiffResult]:
    """Compare the gene sets of any two draft handles or built steps without editing
    the strategy.

    Returns exact counts for overlap, A-only, and B-only, Jaccard similarity,
    and sample gene records from each bucket.

    Args:
        step_a: First draft handle (e.g. ``'d1'``), ``'current_strategy'``, or
            built step ID.
        step_b: Second draft handle, ``'current_strategy'``, or built step ID.
        sample_limit: Max sample genes to return per bucket (0 to 25, default 10).
    """
    ref_a, label_a, rtype_a, genes_a, known_a = await _resolve_side(ctx, step_a)
    ref_b, label_b, rtype_b, genes_b, known_b = await _resolve_side(ctx, step_b)
    if ref_a == ref_b:
        msg = "Pass two distinct steps or drafts to diff."
        raise ModelRetry(msg)

    overlap = sorted(genes_a & genes_b)
    only_a = sorted(genes_a - genes_b)
    only_b = sorted(genes_b - genes_a)
    union_count = len(genes_a | genes_b)
    jaccard = round(len(overlap) / union_count, 4) if union_count else 0.0

    wanted = [
        *overlap[:sample_limit],
        *only_a[:sample_limit],
        *only_b[:sample_limit],
    ]
    known = {**known_a, **known_b}
    missing = list(dict.fromkeys(gid for gid in wanted if gid not in known))
    if missing:
        known.update(await fetch_samples(ctx.deps.site_id, rtype_a or rtype_b, missing))

    result = StepDiffResult(
        side_a=DiffSide(ref=ref_a, label=label_a, count=len(genes_a)),
        side_b=DiffSide(ref=ref_b, label=label_b, count=len(genes_b)),
        overlap_count=len(overlap),
        only_a_count=len(only_a),
        only_b_count=len(only_b),
        jaccard=jaccard,
        overlap_samples=[known[g] for g in overlap[:sample_limit] if g in known],
        only_a_samples=[known[g] for g in only_a[:sample_limit] if g in known],
        only_b_samples=[known[g] for g in only_b[:sample_limit] if g in known],
    )
    return with_summary(
        result,
        action=f"Diffed {label_a} and {label_b}",
        result=f"{len(overlap):,} overlap, {len(only_a):,} A-only, {len(only_b):,} B-only",
        ctx=ctx,
    )


__all__ = ["DiffSide", "StepDiffResult", "diff_steps"]
