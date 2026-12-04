from __future__ import annotations

from veupathdb.domain.strategy import StrategyStepNode

from strategist.domain.strategy.operational_spec import OperationalSpec
from strategist.domain.strategy.orthology import round_trip_refusal
from strategist.domain.strategy.spec_fold import fold_option_criteria
from strategist.domain.strategy.spec_reconciliation import (
    spec_without_pending_analyses,
)
from strategist.domain.strategy.spec_tree import build_step_tree


def minted_root(spec: OperationalSpec) -> StrategyStepNode | None:
    if not spec.ready_to_build:
        return None
    folded = fold_option_criteria(spec)
    if folded.unplaced or round_trip_refusal(folded.spec) is not None:
        return None
    return build_step_tree(spec_without_pending_analyses(folded.spec))
