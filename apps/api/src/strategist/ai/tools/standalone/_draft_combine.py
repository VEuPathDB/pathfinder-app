"""Cohesive local-combine folding and anchor-drop check helpers."""

from __future__ import annotations

from veupathdb.domain.strategy import (
    COMBINE_SEARCH_NAME,
    CombineOp,
    StrategyStepNode,
)

from strategist.ai.tools.standalone._draft_helpers import (
    CombineFunnelStep,
    CombineSide,
    check_entry_anchors,
    set_combine,
)
from strategist.domain.strategy.draft import (
    DraftFlag,
    DraftWorkspace,
    combine_sanity_flags,
)

_PAIR_COUNT = 2


def fold_combine(
    sides: list[CombineSide], op: CombineOp, handle: str, final_label: str
) -> tuple[
    StrategyStepNode,
    frozenset[tuple[str, ...]],
    frozenset[str],
    list[DraftFlag],
    list[CombineFunnelStep],
]:
    """Fold sides left-to-right into a combined AST node, keys, genes, flags, and funnel."""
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

    seen_flags: set[tuple[str, str]] = set()

    def _add_flags(batch: list[DraftFlag]) -> None:
        for flag in batch:
            key = (flag.kind, flag.message)
            if key not in seen_flags:
                seen_flags.add(key)
                flags.append(flag)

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
        _add_flags(
            combine_sanity_flags(
                operator=op,
                left_count=prev_count,
                right_count=len(side.gene_ids),
                combined_count=after_count,
                left_organisms=organisms,
                right_organisms=side.organisms,
            )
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
        _add_flags(
            combine_sanity_flags(
                operator=op,
                left_count=len(sides[0].gene_ids),
                right_count=len(sides[-1].gene_ids),
                combined_count=len(genes),
                left_organisms=sides[0].organisms,
                right_organisms=sides[-1].organisms,
            )
        )
    return ast, keys, genes, flags, funnel


def evaluate_combine_anchors(
    workspace: DraftWorkspace,
    handle: str,
    check_gene_ids: list[str] | None,
    flags: list[DraftFlag],
) -> tuple[list[str], list[str], list[str], list[DraftFlag]]:
    """Verify anchor genes after a local combine and append a warning when none survive."""
    held, not_held, unread = check_entry_anchors(workspace, handle, check_gene_ids)
    if not (check_gene_ids and not held and not_held):
        return held, not_held, unread, flags
    anchor_flag = DraftFlag(
        kind="no_anchors_held",
        severity="warn",
        message=(
            f"0 of {len(not_held)} checked anchor genes survived this "
            f"combine ({', '.join(not_held[:5])})."
        ),
    )
    workspace.append_flags(handle, [anchor_flag])
    return held, not_held, unread, [*flags, anchor_flag]
