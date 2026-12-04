from __future__ import annotations

from pydantic import TypeAdapter

from strategist.ai.graph.state import PipelineState
from strategist.domain.strategy.computed_groups import HeldComparison
from strategist.domain.strategy.expression_handles import handles_in

_PENDING: TypeAdapter[object] = TypeAdapter(object)


def _pending(state: PipelineState) -> str:
    domain = state.domain
    return _PENDING.dump_json(
        [
            domain.open_questions,
            domain.offered_readings,
            domain.separation_offers,
            state.pending_approval,
        ]
    ).decode()


def kept_comparisons(state: PipelineState) -> dict[str, HeldComparison]:
    referenced = handles_in(_pending(state))
    return {
        handle: held
        for handle, held in state.domain.computed_comparisons.items()
        if handle in referenced
    }


__all__ = ["kept_comparisons"]
