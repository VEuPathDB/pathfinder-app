from __future__ import annotations

from veupathdb.domain.strategy import StrategyStepNode

from strategist.domain.strategy.operational_spec import OperationalSpec
from strategist.domain.strategy.spec_tree import build_step_tree


def minted_root(spec: OperationalSpec) -> StrategyStepNode | None:
    if not spec.ready_to_build:
        return None
    return build_step_tree(spec)
