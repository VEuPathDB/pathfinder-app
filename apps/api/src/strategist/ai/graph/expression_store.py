from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from pydantic import TypeAdapter

from strategist.ai.graph.state import PipelineState
from strategist.domain.strategy.computed_groups import HeldComparison
from strategist.domain.strategy.expression_handles import handles_in

_PENDING: TypeAdapter[object] = TypeAdapter(object)


@dataclass(frozen=True)
class HeldHandles:
    comparisons: dict[str, HeldComparison]
    expressions: dict[str, str]


def _pending(state: PipelineState) -> str:
    domain = state.domain
    return _PENDING.dump_json(
        [
            domain.open_questions,
            domain.offered_readings,
            domain.separation_offers,
            domain.follow_ups,
            state.pending_approval,
            state.pending_durable_call,
        ]
    ).decode()


def _named[T](held: Mapping[str, T], referenced: set[str]) -> dict[str, T]:
    return {handle: value for handle, value in held.items() if handle in referenced}


def held_by_handle(state: PipelineState) -> HeldHandles:
    referenced = handles_in(_pending(state))
    return HeldHandles(
        comparisons=_named(state.domain.computed_comparisons, referenced),
        expressions=_named(state.domain.written_expressions, referenced),
    )


__all__ = ["HeldHandles", "held_by_handle"]
