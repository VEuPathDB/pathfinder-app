"""Post-commit reconciliation between draft predictions and live WDK step counts."""

from __future__ import annotations

from collections.abc import Mapping

from assistant_core.platform.pydantic_base import CamelModel
from pydantic import ConfigDict

from strategist.domain.strategy.draft import DraftFlag, reconciliation_flags


class DraftReconciliation(CamelModel):
    """Comparison of draft step count predictions against committed WDK counts."""

    model_config = ConfigDict(frozen=True)

    matched: bool
    flags: list[DraftFlag]
    diffs: dict[str, tuple[int, int | None]]


def reconcile_committed_draft(
    draft_counts: Mapping[str, int],
    actual_counts: Mapping[str, int | None],
) -> DraftReconciliation:
    """Compare each drafted step's predicted count against WDK's committed count."""
    diffs = {
        step_id: (draft_count, actual_counts.get(step_id))
        for step_id, draft_count in draft_counts.items()
        if actual_counts.get(step_id) is None
        or actual_counts.get(step_id) != draft_count
    }
    flags = reconciliation_flags(
        draft_counts=draft_counts,
        wdk_counts=actual_counts,
    )
    return DraftReconciliation(
        matched=not diffs,
        flags=flags,
        diffs=diffs,
    )


__all__ = [
    "DraftReconciliation",
    "reconcile_committed_draft",
]
