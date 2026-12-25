"""Apply one operation to the working graph.

Steps are keyed by id and refer to each other by id, so one operation changes
one step.
"""

from typing import assert_never

from veupathdb.domain.strategy import (
    CombineOp,
    DuplicateStepIdError,
    StepKind,
    StrategyStep,
    flatten_tree,
    generate_step_id,
    subtree_ids,
)

from strategist.domain.refusal import Problems
from strategist.domain.strategy.combine_naming import combine_name, copy_name
from strategist.domain.strategy.operations._delete import _apply_delete_step
from strategist.domain.strategy.operations._graph_edit import (
    ApplyError,
    ApplyResult,
    _drop,
    _refuse_a_second_consumer,
    _reject_existing,
    _require,
    _set_input_slot,
    _settle,
    _step_from_node,
)
from strategist.domain.strategy.operations.types import (
    AddCombineOp,
    AddLeafOp,
    AddTransformOp,
    AttachIntoSlot,
    DeleteStepOp,
    DuplicateStepOp,
    GraphOperation,
    ReplaceStrategyOp,
    ReplaceSubtreeOp,
    SetStepFilterOp,
    UpdateCombineOperatorOp,
    UpdateStepMetaOp,
    UpdateStepParamsOp,
    UpdateStrategyMetaOp,
    WireInputOp,
)
from strategist.domain.strategy.session import StrategyGraph
from strategist.domain.strategy.step_words import StepWords

type _AddOp = AddLeafOp | AddCombineOp | AddTransformOp | DuplicateStepOp
type _StructuralOp = _AddOp | DeleteStepOp | ReplaceSubtreeOp | ReplaceStrategyOp
type _FieldOp = (
    UpdateStepParamsOp
    | UpdateCombineOperatorOp
    | UpdateStepMetaOp
    | SetStepFilterOp
    | UpdateStrategyMetaOp
    | WireInputOp
)


def apply_operation(graph: StrategyGraph, op: GraphOperation) -> ApplyResult:
    match op:
        case (
            AddLeafOp()
            | AddCombineOp()
            | AddTransformOp()
            | DuplicateStepOp()
            | DeleteStepOp()
            | ReplaceSubtreeOp()
            | ReplaceStrategyOp()
        ):
            return _apply_structural(graph, op)
        case (
            UpdateStepParamsOp()
            | UpdateCombineOperatorOp()
            | UpdateStepMetaOp()
            | SetStepFilterOp()
            | UpdateStrategyMetaOp()
            | WireInputOp()
        ):
            return _apply_field_update(graph, op)
        case _:
            assert_never(op)


def _apply_structural(graph: StrategyGraph, op: _StructuralOp) -> ApplyResult:
    match op:
        case AddLeafOp() | AddCombineOp() | AddTransformOp() | DuplicateStepOp():
            return _apply_add_op(graph, op)
        case DeleteStepOp():
            return _apply_delete_step(graph, op)
        case ReplaceSubtreeOp():
            return _apply_replace_subtree(graph, op)
        case ReplaceStrategyOp():
            return _apply_replace_strategy(graph, op)
        case _:
            assert_never(op)


def _apply_add_op(graph: StrategyGraph, op: _AddOp) -> ApplyResult:
    match op:
        case AddLeafOp():
            return _apply_add_leaf(graph, op)
        case AddCombineOp():
            return _apply_add_combine(graph, op)
        case AddTransformOp():
            return _apply_add_transform(graph, op)
        case DuplicateStepOp():
            return _apply_duplicate_step(graph, op)
        case _:
            assert_never(op)


def _apply_field_update(graph: StrategyGraph, op: _FieldOp) -> ApplyResult:
    match op:
        case UpdateStepParamsOp():
            return _apply_update_params(graph, op)
        case UpdateCombineOperatorOp():
            return _apply_update_combine_operator(graph, op)
        case UpdateStepMetaOp():
            return _apply_update_step_meta(graph, op)
        case SetStepFilterOp():
            return _apply_set_step_filter(graph, op)
        case UpdateStrategyMetaOp():
            return _apply_update_strategy_meta(graph, op)
        case WireInputOp():
            return _apply_wire_input(graph, op)
        case _:
            assert_never(op)


def _apply_add_leaf(graph: StrategyGraph, op: AddLeafOp) -> ApplyResult:
    step = _step_from_node(op.step, StepKind.SEARCH)
    _reject_existing(graph, step.id, "step id")
    graph.steps[step.id] = step
    if isinstance(op.attach, AttachIntoSlot):
        target = _require(graph, op.attach.target_step_id)
        _set_input_slot(target, op.attach.slot, step.id)
    _settle(graph, step.id)
    return ApplyResult(description=f"Added {step.display_name or step.id}")


def _apply_add_combine(graph: StrategyGraph, op: AddCombineOp) -> ApplyResult:
    if op.left_id == op.right_id:
        msg = "combine inputs must differ"
        raise ApplyError(msg)
    _require(graph, op.left_id)
    _require(graph, op.right_id)
    _reject_existing(graph, op.step.id, "step id")
    _refuse_a_second_consumer(graph, op.left_id)
    _refuse_a_second_consumer(graph, op.right_id)
    combine = StrategyStep(
        id=op.step.id,
        kind=StepKind.COMBINE,
        operator=op.step.operator,
        colocation_params=op.step.colocation_params,
        display_name=combine_name(op.step.display_name, None, op.step.operator),
        primary_input_id=op.left_id,
        secondary_input_id=op.right_id,
    )
    graph.steps[combine.id] = combine
    _settle(graph, combine.id)
    return ApplyResult(description=f"Combined {op.left_id} and {op.right_id}")


def _apply_add_transform(graph: StrategyGraph, op: AddTransformOp) -> ApplyResult:
    _require(graph, op.input_id)
    _reject_existing(graph, op.step.id, "step id")
    if op.mode == "new-root":
        _refuse_a_second_consumer(graph, op.input_id)
    transform = _step_from_node(op.step, StepKind.TRANSFORM)
    transform.primary_input_id = op.input_id
    consumer_info = (
        graph.parent_of(op.input_id) if op.mode == "before-consumer" else (None)
    )
    graph.steps[transform.id] = transform
    if consumer_info is not None:
        consumer, slot = consumer_info
        _set_input_slot(consumer, slot, transform.id)
    _settle(graph, transform.id)
    return ApplyResult(
        description=f"Inserted transform {transform.display_name or transform.id}"
    )


def _apply_replace_subtree(graph: StrategyGraph, op: ReplaceSubtreeOp) -> ApplyResult:
    _require(graph, op.step_id)
    old_ids = set(subtree_ids(op.step_id, graph.steps))
    parent_info = graph.parent_of(op.step_id)

    try:
        incoming = flatten_tree(op.subtree)
    except DuplicateStepIdError as exc:
        raise ApplyError(str(exc)) from exc
    _drop(graph, old_ids)
    graph.steps.update(incoming)

    if parent_info is not None:
        parent, slot = parent_info
        _set_input_slot(parent, slot, op.subtree.id)
    _settle(graph, op.subtree.id)
    return ApplyResult(
        description=f"Replaced subtree at {op.step_id}",
        dropped_step_ids=sorted(old_ids - set(incoming)),
    )


def _apply_replace_strategy(graph: StrategyGraph, op: ReplaceStrategyOp) -> ApplyResult:
    """Replace the whole graph with the given tree.

    The result is the tree exactly. A step that the tree does not name is
    gone.
    """
    try:
        rebuilt = flatten_tree(op.root)
    except DuplicateStepIdError as exc:
        raise ApplyError(str(exc)) from exc
    dropped = sorted(set(graph.steps) - set(rebuilt))
    graph.steps = rebuilt
    graph.roots = {op.root.id}
    graph.last_step_id = op.root.id
    if op.name is not None:
        graph.name = op.name
    if op.description is not None:
        graph.description = op.description
    return ApplyResult(description="Replaced strategy", dropped_step_ids=dropped)


def _apply_update_params(graph: StrategyGraph, op: UpdateStepParamsOp) -> ApplyResult:
    target = _require(graph, op.step_id)
    target.parameters = {**target.parameters, **op.parameters}
    held = graph.words.titles.get(op.step_id)
    if held is not None:
        graph.note_words(StepWords(titles={op.step_id: held}))
    return ApplyResult(description=f"Updated parameters of {op.step_id}")


def _apply_update_combine_operator(
    graph: StrategyGraph, op: UpdateCombineOperatorOp
) -> ApplyResult:
    target = _require(graph, op.step_id)
    target.operator = op.operator
    target.colocation_params = op.colocation_params
    target.display_name = combine_name(
        target.display_name, target.search_name, op.operator
    )
    return ApplyResult(
        description=f"Set operator of {op.step_id} to {op.operator.value}"
    )


def _apply_update_step_meta(graph: StrategyGraph, op: UpdateStepMetaOp) -> ApplyResult:
    target = _require(graph, op.step_id)
    target.display_name = op.display_name
    return ApplyResult(description=f"Renamed {op.step_id}")


def _apply_set_step_filter(graph: StrategyGraph, op: SetStepFilterOp) -> ApplyResult:
    target = _require(graph, op.step_id)
    kept = [f for f in target.filters if f.name != op.filter.name]
    target.filters = [*kept, op.filter]
    return ApplyResult(description=f"Set {op.filter.name} on {op.step_id}")


def _apply_update_strategy_meta(
    graph: StrategyGraph,
    op: UpdateStrategyMetaOp,
) -> ApplyResult:
    if op.name is not None:
        graph.name = op.name
    if op.description is not None:
        graph.description = op.description
    return ApplyResult(description="Updated strategy metadata")


def _copy_subtree(graph: StrategyGraph, source_id: str, copy_id: str) -> None:
    sources = subtree_ids(source_id, graph.steps)
    new_ids = {step_id: generate_step_id() for step_id in sources}
    new_ids[source_id] = copy_id
    for step_id in sources:
        source = graph.steps[step_id]
        primary, secondary = source.primary_input_id, source.secondary_input_id
        graph.steps[new_ids[step_id]] = source.model_copy(
            deep=True,
            update={
                "id": new_ids[step_id],
                "primary_input_id": None if primary is None else new_ids[primary],
                "secondary_input_id": None if secondary is None else new_ids[secondary],
                "display_name": copy_name(source),
            },
        )
    graph.note_analysis_kinds(
        {
            new_ids[step_id]: stamped
            for step_id, stamped in graph.words.analysis_kinds.items()
            if step_id in new_ids
        }
    )


def _apply_duplicate_step(
    graph: StrategyGraph,
    op: DuplicateStepOp,
) -> ApplyResult:
    source = _require(graph, op.source_step_id)
    _reject_existing(graph, op.duplicate_step_id, "duplicate id")
    _reject_existing(graph, op.combine_step_id, "combine id")

    parent_info = graph.parent_of(op.source_step_id)
    _copy_subtree(graph, source.id, op.duplicate_step_id)
    combine = StrategyStep(
        id=op.combine_step_id,
        kind=StepKind.COMBINE,
        primary_input_id=source.id,
        secondary_input_id=op.duplicate_step_id,
        operator=CombineOp.INTERSECT,
        display_name=combine_name(op.combine_display_name, None, CombineOp.INTERSECT),
    )
    graph.steps[combine.id] = combine
    if parent_info is not None:
        parent, slot = parent_info
        _set_input_slot(parent, slot, combine.id)
    _settle(graph, combine.id)
    return ApplyResult(description=f"Duplicated {op.source_step_id}")


def _refuse_a_wire_that_loops(graph: StrategyGraph, op: WireInputOp) -> None:
    """A step never reads its own output, directly or through a step it feeds.

    A loop leaves a tree no reader can walk, and the strategy cannot be read
    back at all once one is written.
    """
    if op.source_step_id == op.target_step_id:
        msg = f"{op.target_step_id} cannot take its own output as an input"
        raise ApplyError(msg)
    if op.target_step_id in subtree_ids(op.source_step_id, graph.steps):
        msg = (
            f"{op.source_step_id} already reads {op.target_step_id}, so wiring "
            f"it into {op.target_step_id} would make a loop"
        )
        raise ApplyError(msg)


def _apply_wire_input(graph: StrategyGraph, op: WireInputOp) -> ApplyResult:
    target = _require(graph, op.target_step_id)
    _require(graph, op.source_step_id)
    _refuse_a_wire_that_loops(graph, op)
    _refuse_a_second_consumer(graph, op.source_step_id, op.target_step_id)
    _set_input_slot(target, op.slot, op.source_step_id)
    if target.primary_input_id and target.secondary_input_id:
        target.kind = StepKind.COMBINE
    _settle(graph, target.id)
    return ApplyResult(
        description=f"Wired {op.source_step_id} to {op.target_step_id}",
    )


class PlanDeparturesError(ApplyError):
    def __init__(self, problems: Problems) -> None:
        super().__init__(problems.text())
        self.problems = problems


__all__ = ["ApplyError", "ApplyResult", "PlanDeparturesError", "apply_operation"]
