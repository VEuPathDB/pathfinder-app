"""Which deletes a step admits, and which deletes the graph cannot place."""

from strategist.domain.strategy.operations.types import (
    DeleteResolution,
    DeleteStepOp,
)
from strategist.domain.strategy.session import StrategyGraph, not_a_step


def why_the_graph_refuses_the_delete(
    graph: StrategyGraph, op: DeleteStepOp
) -> str | None:
    """The reason no re-wiring of the graph performs this delete, or None.

    Every delete surface reads this before it applies one, so a request the
    algebra cannot carry out is answered and not raised.
    """
    target = graph.steps.get(op.step_id)
    if target is None:
        return not_a_step(op.step_id, sorted(graph.steps))
    has_parent = graph.parent_of(op.step_id) is not None
    if op.resolution is DeleteResolution.ORPHAN_SIBLING and not has_parent:
        return f"{op.step_id} is a root, so no step above it keeps another branch"
    stands_in = _stands_the_input_in_its_place(op.resolution, has_parent=has_parent)
    if stands_in and target.primary_input_id is None:
        return f"{op.step_id} reads no step that can take its place"
    return None


def _stands_the_input_in_its_place(
    resolution: DeleteResolution, *, has_parent: bool
) -> bool:
    """The deletes that leave the step's own input where the step stood."""
    if resolution is DeleteResolution.PROMOTE_PRIMARY:
        return True
    return resolution is DeleteResolution.COLLAPSE_COMBINE and not has_parent
