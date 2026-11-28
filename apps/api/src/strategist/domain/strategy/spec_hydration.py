"""Reconstruct an OperationalSpec from a strategy that already exists.

The graph editor, a saved-strategy import and every thread whose checkpoint was
flushed own a strategy no spec describes. The persisted AST holds the searches
and the bound parameter values, so the spec is derived rather than re-asked.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from typing import NamedTuple

from veupathdb.domain.strategy import CombineOp, StrategyAst, StrategyStepNode
from veupathdb_mcp.catalog import ParameterInfo

from strategist.domain.strategy.analysis_binding import AnalysisBinding
from strategist.domain.strategy.ast_diff import nodes_of
from strategist.domain.strategy.operational_spec import (
    Criterion,
    CriterionRole,
    OperationalSpec,
    SpecStructure,
    StructureNode,
    structure_criteria,
)
from strategist.domain.strategy.spec_reconciliation import spec_without_steps
from strategist.domain.strategy.step_words import StepWords
from strategist.domain.strategy.value_binding import bind_values, read_again

__all__ = [
    "Listed",
    "Sheets",
    "StepRead",
    "StepReading",
    "StepSheets",
    "analysis_criteria_stated",
    "criteria_listed_under",
    "criterion_analysing",
    "read_under_their_parents",
    "sheet_bound",
    "sheet_marked",
    "site_set_params_dropped",
    "spec_from_ast",
    "spec_stating_the_live_tree",
    "steps_stated_by",
]

Analyses = Mapping[str, AnalysisBinding]
Listed = Mapping[str, str]
# The parameters each search's sheet shows, by search name.
Sheets = Mapping[str, Sequence[ParameterInfo]]
# A sheet whose dependent vocabularies the step's own parents answer, by step id.
StepSheets = Mapping[str, Sequence[ParameterInfo]]
_NO_ANALYSES: Analyses = {}


class StepReading(NamedTuple):
    sheet_params: Sheets
    listed: Listed
    analyses: Analyses = _NO_ANALYSES


class StepRead(NamedTuple):
    """A live step, and the names of the values a hydration or a replay binds
    afresh on its sheet."""

    node: StrategyStepNode
    names: frozenset[str]


def steps_stated_by(spec: OperationalSpec, ast: StrategyAst) -> list[StepRead]:
    """Each live step a criterion of the spec states, with the values it binds."""
    nodes = nodes_of(ast)
    return [
        StepRead(nodes[c.id], frozenset(c.resolved_params))
        for c in spec.criteria
        if c.id in nodes
    ]


def criteria_listed_under(spec: OperationalSpec, listed: Listed) -> OperationalSpec:
    return spec.model_copy(
        update={
            "criteria": [
                c.model_copy(update={"record_class": listed[c.search_name]})
                if c.record_class is None and c.search_name in listed
                else c
                for c in spec.criteria
            ]
        }
    )


def spec_from_ast(
    ast: StrategyAst,
    *,
    goal: str,
    listed: Listed,
    analyses: Analyses = _NO_ANALYSES,
) -> OperationalSpec:
    """Reconstruct the spec a strategy would have had.

    One criterion per non-combine node, keyed on the node's step id, holding
    the parameters the node carries. A step ``analyses`` reads as an exported
    analysis is stated by that binding instead. The structure mirrors the
    tree. The criterion text is the researcher's words the strategy stored for
    the step, else its label, so no code may derive a value from it.
    """
    seed_id = _deepest_primary_leaf(ast.root).id
    criteria: list[Criterion] = []
    words = StepWords.of(ast)
    structure = _structure_of(ast.root, _Reading(seed_id, criteria, words, analyses))
    stated = OperationalSpec(
        goal=goal,
        title=ast.name or "",
        criteria=criteria,
        structure=SpecStructure(root=structure),
    )
    return criteria_listed_under(stated, listed)


def spec_stating_the_live_tree(
    spec: OperationalSpec,
    ast: StrategyAst,
    reading: StepReading,
    *,
    shape_moved: bool = False,
    may_leave_out: Collection[str] = (),
) -> OperationalSpec:
    """The spec restated over the strategy the graph holds now.

    Every live step is a criterion, because an edit is planned against the
    structure and a step it leaves out is one the next edit removes without
    being asked to. ``may_leave_out`` names the steps this spec is entitled to
    leave out, which is how a plan carries a drop it has not pushed. The built
    part of the structure is the strategy's own whenever the spec leaves a step
    out or the tree's shape moved. A criterion the plan states and no step
    answers is re-joined at the plan's root combine when that is where the plan
    put it; any other plan is left alone.
    """
    derived = spec_from_ast(
        ast, goal=spec.goal, listed=reading.listed, analyses=reading.analyses
    )
    if derived.structure is None:
        return spec
    nodes = nodes_of(ast)
    stated = {criterion.id for criterion in spec.criteria}
    if any(
        node.infer_kind() == "combine" for cid in stated if (node := nodes.get(cid))
    ):
        # One criterion stands for the whole subtree under a combine, which is
        # how an expanded saved strategy answers for the criterion that names
        # it, so the tree does not say how many criteria the spec has.
        return spec
    left_out = {c.id for c in derived.criteria if c.id in may_leave_out} - stated
    missing = [c for c in derived.criteria if c.id not in stated | left_out]
    if not missing and not shape_moved:
        return spec
    pending = structure_criteria(spec.structure) - set(nodes)
    root = derived.structure.root
    if pending:
        joined = _pending_joined_at_the_root(spec.structure, pending, root)
        if joined is None:
            return spec
        root = joined
    restated = spec.model_copy(deep=True)
    restated.criteria = [
        *restated.criteria,
        *(_sheet_stated(criterion, reading.sheet_params) for criterion in missing),
    ]
    restated.structure = SpecStructure(root=root)
    return spec_without_steps(restated, left_out)


def _pending_joined_at_the_root(
    structure: SpecStructure | None,
    pending: frozenset[str],
    built_root: StructureNode,
) -> StructureNode | None:
    """The live tree joined to the criteria the plan hangs off its root combine.

    Nothing when the plan puts one of them anywhere else, which is a plan the
    strategy has not reached and the edit refuses with a way forward.
    """
    hanging = _hanging_at_the_root(structure, pending)
    if structure is None or hanging is None:
        return None
    return StructureNode(
        kind="combine",
        operator=structure.root.combine_operator,
        colocation_params=structure.root.colocation_params,
        inputs=[built_root, *hanging],
    )


def _hanging_at_the_root(
    structure: SpecStructure | None, pending: Collection[str]
) -> list[StructureNode] | None:
    """The leaves of these criteria when each is an input of the root combine."""
    if structure is None or structure.root.kind != "combine":
        return None
    hanging = [
        node
        for node in structure.root.inputs
        if node.kind == "leaf" and node.criterion_id in pending
    ]
    if {node.criterion_id for node in hanging} != set(pending):
        return None
    return hanging


def _deepest_primary_leaf(node: StrategyStepNode) -> StrategyStepNode:
    """The step at the bottom of the primary-input chain."""
    while node.primary_input is not None:
        node = node.primary_input
    return node


class _Reading(NamedTuple):
    """What a hydration reads each node against, and the criteria it states."""

    seed_id: str
    criteria: list[Criterion]
    words: StepWords
    analyses: Analyses


def _structure_of(node: StrategyStepNode, reading: _Reading) -> StructureNode:
    kind = node.infer_kind()
    inputs = [_structure_of(child, reading) for child in node.inputs()]
    if kind == "combine":
        return StructureNode(
            kind="combine",
            operator=node.operator,
            colocation_params=node.colocation_params,
            inputs=inputs,
        )
    stated = Criterion(
        id=node.id,
        text=(
            reading.words.criterion_texts.get(node.id)
            or node.display_name
            or f"{node.search_name} step"
        ),
        answers=reading.words.answers.get(node.id, []),
        search_name=node.search_name,
        role=_role_of(node.id, kind, reading.seed_id),
        resolved_params=bind_values(node.parameters, "held", ()),
        rationale=reading.words.rationale_of(node.id, node.search_name),
        weight=node.wdk_weight,
    )
    binding = reading.analyses.get(node.id)
    if binding is not None:
        stated = criterion_analysing(stated, node.search_name, binding).model_copy(
            update={"text": binding.words}
        )
    reading.criteria.append(stated)
    if kind == "transform":
        return StructureNode(kind="transform", criterion_id=node.id, inputs=inputs)
    return StructureNode(kind="leaf", criterion_id=node.id)


def _role_of(node_id: str, kind: str, seed_id: str) -> CriterionRole:
    if kind == "transform":
        return "transform"
    if node_id == seed_id:
        return "seed"
    return "filter"


def site_set_params_dropped(
    spec: OperationalSpec, *, sheet_params: Sheets
) -> OperationalSpec:
    """A copy of the spec where each criterion states only the parameters its
    bindable sheet names.

    A hidden or read-only parameter is set by the site, and a criterion that
    states one offers the model a value it may not bind. A criterion whose
    search the mapping does not name is refused.
    """
    unread = sorted(
        {
            c.search_name or c.id
            for c in spec.criteria
            if c.search_name not in sheet_params
        }
    )
    if unread:
        msg = f"no sheet was read for {', '.join(unread)}"
        raise ValueError(msg)
    criteria = [_sheet_stated(criterion, sheet_params) for criterion in spec.criteria]
    return spec.model_copy(update={"criteria": criteria})


def read_under_their_parents(
    spec: OperationalSpec, under_parents: StepSheets
) -> OperationalSpec:
    """The spec with each criterion in ``under_parents`` read again on the sheet
    its step's own parents answer, so a pick only that vocabulary lists gets
    its label."""
    criteria = [
        sheet_marked(c, under_parents[c.id]) if c.id in under_parents else c
        for c in spec.criteria
    ]
    return spec.model_copy(update={"criteria": criteria})


def _sheet_stated(criterion: Criterion, sheet_params: Sheets) -> Criterion:
    """The criterion stating only the parameters its search's sheet shows."""
    sheet = sheet_params.get(criterion.search_name)
    if sheet is None:
        return criterion
    stated = criterion.model_copy(
        update={"resolved_params": sheet_bound(criterion.resolved_params, sheet)}
    )
    return sheet_marked(stated, sheet)


def sheet_marked(criterion: Criterion, sheet: Sequence[ParameterInfo]) -> Criterion:
    """The criterion with each value its sheet shows read on it, and each such
    parameter known by the sheet's display name."""
    by_name = {info.name: info for info in sheet}
    held = [name for name in criterion.resolved_params if name in by_name]
    shown = {name: criterion.resolved_params[name] for name in held}
    return criterion.model_copy(
        update={
            "resolved_params": {
                **criterion.resolved_params,
                **read_again(shown, sheet),
            },
            "param_display_names": {
                **criterion.param_display_names,
                **{name: by_name[name].display_name for name in held},
            },
        }
    )


def sheet_bound[V](
    params: Mapping[str, V], sheet: Sequence[ParameterInfo] | None
) -> dict[str, V]:
    """The values a search's sheet shows. An unread sheet keeps them all."""
    if sheet is None:
        return dict(params)
    shown = {info.name for info in sheet}
    return {name: value for name, value in params.items() if name in shown}


def criterion_analysing(
    criterion: Criterion, search_name: str, binding: AnalysisBinding
) -> Criterion:
    """The criterion stated by the analysis its step exports, and nothing else.

    The document lives on the binding, so no value of it is a parameter the
    criterion states, defaults, asks for or explains.
    """
    return criterion.model_copy(
        update={
            "search_name": search_name,
            "record_class": (
                criterion.record_class if search_name == criterion.search_name else None
            ),
            "saved_strategy_ref": None,
            "analysis": binding,
            "needs_analysis_on": None,
            "resolved_params": {},
            "measurements": [],
            "open_params": [],
            "alternatives": [],
            "result_count": None,
            "rationale": None,
        }
    )


def analysis_criteria_stated(
    spec: OperationalSpec, analyses: Analyses
) -> OperationalSpec:
    """The spec with every exported analysis stated by its binding.

    A criterion whose step reads as an export and states no binding gains the
    one its step reads as. A drop recorded on an analysis dataset leaves when
    an export on that dataset answered it, and otherwise becomes a criterion
    waiting for that analysis, joined at the root under INTERSECT, the join
    such a drop was built at. One criterion waits per dataset, so a second
    drop on it folds into the first. A spec with neither is returned as is.
    """
    unbound = {c.id for c in spec.criteria if c.analysis is None and c.id in analyses}
    answered = {binding.dataset_id for binding in analyses.values()}
    carried = [drop for drop in spec.dropped if drop.eda_dataset_id is not None]
    waiting = [drop for drop in carried if drop.eda_dataset_id not in answered]
    if not unbound and not carried:
        return spec
    stated = spec.model_copy(deep=True)
    stated.criteria = [
        criterion_analysing(c, c.search_name, analyses[c.id]) if c.id in unbound else c
        for c in stated.criteria
    ]
    for drop in waiting:
        criterion = Criterion(
            id=f"c_{drop.eda_dataset_id}",
            text=drop.text,
            needs_analysis_on=drop.eda_dataset_id,
        )
        if any(c.id == criterion.id for c in stated.criteria):
            continue
        stated.criteria.append(criterion)
        stated.structure = _joined_at_the_root(stated.structure, criterion.id)
    stated.dropped = [drop for drop in stated.dropped if drop.eda_dataset_id is None]
    return stated


def _joined_at_the_root(
    structure: SpecStructure | None, criterion_id: str
) -> SpecStructure:
    leaf = StructureNode(kind="leaf", criterion_id=criterion_id)
    if structure is None:
        return SpecStructure(root=leaf)
    root = structure.root
    if root.kind == "combine" and root.operator is CombineOp.INTERSECT:
        return SpecStructure(
            root=root.model_copy(update={"inputs": [*root.inputs, leaf]})
        )
    return SpecStructure(
        root=StructureNode(
            kind="combine", operator=CombineOp.INTERSECT, inputs=[root, leaf]
        )
    )
