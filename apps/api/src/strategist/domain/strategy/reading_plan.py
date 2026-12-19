from __future__ import annotations

import operator
from collections.abc import Callable, Iterator, Mapping, Sequence
from functools import reduce
from typing import Any, Final

from pydantic import ConfigDict, Field
from veupathdb.domain.strategy import CombineOp
from veupathdb.model import CamelModel

from strategist.domain.root_genes import STEP_IDS_CAP, RootGenes
from strategist.domain.strategy.operational_spec import (
    AnalysisCut,
    Criterion,
    CriterionRole,
    OperationalSpec,
    StructureNode,
)
from strategist.domain.strategy.step_naming import cut_on_a_word
from strategist.domain.strategy.step_settings_text import criterion_settings
from strategist.domain.unread import Unread

_STRATEGY_NAMED: Final = "The current strategy"
_STRATEGY_IN_LINES: Final = "the current strategy"


class OntoStrategy(CamelModel):
    model_config = ConfigDict(frozen=True)

    operator: CombineOp
    root_step_id: str
    root_revision: str


class OfferedReading(CamelModel):
    label: str
    plan: str
    gene_count: int | None
    spec: OperationalSpec
    not_counted: str = ""
    also: str = Field(default="")
    scores: dict[int, int] = Field(default_factory=dict)
    onto: OntoStrategy | None = None

    @property
    def analysis_cut(self) -> AnalysisCut | None:
        return next(
            (c.analysis_cut for c in self.spec.criteria if c.analysis_cut is not None),
            None,
        )

    @property
    def cut_alone(self) -> bool:
        structure = self.spec.structure
        return (
            self.analysis_cut is not None
            and structure is not None
            and structure.root.kind == "leaf"
        )

    def changed_cut(self, now: AnalysisCut) -> bool:
        return self.analysis_cut != now


def _picked_opening(
    onto: CombineOp | None, root_step_id: str | None, *, cut_alone: bool
) -> str:
    if onto is None:
        return (
            "The researcher picked this plan, which Explore proposed. Build it as "
            "stated, and change it only where the site disagrees:"
        )
    if cut_alone:
        return (
            "The researcher picked this plan, which Explore proposed. Build it onto "
            "the strategy the thread holds and keep every step it has: its one "
            "search is the open study analysis, and the export_study_subset or export_de_genes call below "
            f"joins it to the root step {root_step_id} by {onto.value}, the root as "
            "the primary input. Make no other combine. Change it only where the "
            "site disagrees:"
        )
    return (
        "The researcher picked this plan, which Explore proposed. Build it onto "
        "the strategy the thread holds and keep every step it has: build the "
        "plan's searches, then combine them with the root step "
        f"{root_step_id} by {onto.value}, the root as the primary input. Change "
        "it only where the site disagrees:"
    )


def picked_plan_text(offered: OfferedReading, root_step_id: str | None) -> str:
    onto = None if offered.onto is None else offered.onto.operator
    if onto is not None and root_step_id is None:
        return (
            "The researcher picked a plan that builds onto the thread's strategy, "
            "and the thread holds no strategy now. Say so, and build nothing."
        )
    lines = [
        _picked_opening(onto, root_step_id, cut_alone=offered.cut_alone),
        *plan_lines(offered.spec, onto),
    ]
    if offered.also:
        lines.append(f"Explore also suggested: {offered.also}")
    return "\n".join(lines)


_COUNTED: Final[
    dict[CombineOp, Callable[[frozenset[Any], frozenset[Any]], frozenset[Any]]]
] = {
    CombineOp.INTERSECT: operator.and_,
    CombineOp.UNION: operator.or_,
    CombineOp.MINUS: operator.sub,
}
_RIGHT_ROLES: Final[dict[CombineOp, CriterionRole]] = {
    CombineOp.INTERSECT: "filter",
    CombineOp.MINUS: "exclude",
}


def _leaves(node: StructureNode) -> Iterator[str]:
    if node.kind == "leaf":
        yield node.named_criterion
    for child in node.inputs:
        yield from _leaves(child)


def _nodes(node: StructureNode) -> Iterator[StructureNode]:
    yield node
    for child in node.inputs:
        yield from _nodes(child)


def _cut_placed(root: StructureNode, cut: str, onto: CombineOp | None) -> bool:
    if root.kind == "leaf":
        return True
    *left, right = root.inputs
    others = [name for node in left for name in _leaves(node)]
    return (
        onto is None
        and right.kind == "leaf"
        and right.named_criterion == cut
        and cut not in others
    )


def _cut_refusal(cut: str) -> str:
    return (
        f"The analysis cut {cut} is the plan's only search, or the right input of "
        "the plan's top combine in a plan without onto_strategy: its step joins the "
        f"result of the other searches. Plans that work: {cut} alone, joined to "
        "the thread's strategy with onto_strategy when the thread holds one; the "
        f"other searches combined at the top with {cut} on the right by "
        "INTERSECT, UNION or MINUS, without onto_strategy."
    )


def reading_shape_refusal(
    root: StructureNode,
    names: Sequence[str],
    *,
    onto: CombineOp | None,
    cut: str | None = None,
) -> str | None:
    if onto is not None and onto not in _COUNTED:
        return (
            "onto_strategy joins the plan to the strategy by INTERSECT, UNION or "
            f"MINUS, not {onto.value}."
        )
    for node in _nodes(root):
        if node.kind == "combine" and node.combine_operator not in _COUNTED:
            return (
                "A reading combines searches with INTERSECT, UNION or MINUS, "
                f"not {node.combine_operator.value}."
            )
    stated = list(_leaves(root))
    unknown = [name for name in stated if name not in names]
    if unknown:
        return (
            f"The structure names {', '.join(unknown)}, which is no search of this "
            f"reading. Its searches are: {', '.join(names)}."
        )
    missing = [name for name in names if name not in stated]
    if missing:
        return (
            f"The structure leaves out {', '.join(missing)}. Every search of a "
            "reading is in its structure."
        )
    if cut is not None and not _cut_placed(root, cut, onto):
        return _cut_refusal(cut)
    return None


def combined_ids[K](
    node: StructureNode, ids: Mapping[str, frozenset[K]]
) -> frozenset[K]:
    if node.kind == "leaf":
        return ids[node.named_criterion]
    held = [combined_ids(child, ids) for child in node.inputs]
    return reduce(_COUNTED[node.combine_operator], held)


def joined_to_the_strategy(
    onto: CombineOp, strategy: frozenset[str], plan: frozenset[str]
) -> frozenset[str]:
    return _COUNTED[onto](strategy, plan)


def strategy_ids(genes: RootGenes | Unread) -> frozenset[str] | Unread:
    match genes:
        case RootGenes(ids=tuple() as ids):
            return frozenset(ids)
        case RootGenes(total=total):
            return Unread(
                reason=(
                    f"The current strategy holds {total:,} genes, more than a "
                    f"reading's count reads in one read of {STEP_IDS_CAP:,} records."
                )
            )
        case Unread(reason=reason):
            return Unread(
                reason=f"The current strategy's genes were not read: {reason}."
            )


def reading_roles(
    node: StructureNode, role: CriterionRole = "seed"
) -> dict[str, CriterionRole]:
    if node.kind == "leaf":
        return {node.named_criterion: role}
    first, *rest = node.inputs
    rest_role = _RIGHT_ROLES.get(node.combine_operator, role)
    roles = reading_roles(first, role)
    for child in rest:
        roles |= reading_roles(child, rest_role)
    return roles


def _named(criterion: Criterion) -> str:
    if criterion.analysis_cut is not None:
        return criterion.text
    head = criterion.search_display_name or criterion.search_name
    shown = ", ".join(
        bound.label or bound.value.to_wire()
        for name, bound in criterion.resolved_params.items()
        if bound.visible and name != criterion.organism_param
    )
    title = f"{head}: {cut_on_a_word(shown)}" if shown else head
    organism = (
        criterion.resolved_params.get(criterion.organism_param)
        if criterion.organism_param is not None
        else None
    )
    if organism is None or not organism.label:
        return title
    return f"{title} ({organism.label})"


def _worded(node: StructureNode, names: Mapping[str, str], *, top: bool) -> str:
    if node.kind == "leaf":
        return names[node.named_criterion]
    joined = f" {node.combine_operator.value} ".join(
        _worded(child, names, top=False) for child in node.inputs
    )
    return joined if top else f"({joined})"


def _ids(node: StructureNode) -> dict[str, str]:
    return {name: name for name in _leaves(node)}


def _onto_words(
    node: StructureNode,
    names: Mapping[str, str],
    onto: CombineOp | None,
    strategy: str,
) -> str:
    if onto is None:
        return _worded(node, names, top=True)
    return f"{strategy} {onto.value} {_worded(node, names, top=False)}"


def _cut_words(cut: AnalysisCut) -> str:
    volcano = cut.volcano
    if volcano is None:
        return "no volcano, the subset's genes"
    return (
        f"volcano effect_size_threshold={volcano.effect_size_threshold}, "
        f"significance_threshold={volcano.significance_threshold}, "
        f"effect_direction={volcano.effect_direction or 'upAndDown'}"
    )


def _cut_call(root: StructureNode, onto: CombineOp | None, *, volcano: bool) -> str:
    tool = "export_de_genes" if volcano else "export_study_subset"
    if root.kind == "combine":
        return (
            f"Once the plan's other searches are built, place it with {tool}, "
            f"placement beside_root with operator {root.combine_operator.value}"
        )
    if onto is None:
        return f"Place it with {tool}, no placement"
    return f"Place it with {tool}, placement beside_root with operator {onto.value}"


def _search_line(c: Criterion, root: StructureNode, onto: CombineOp | None) -> str:
    if c.analysis_cut is not None:
        call = _cut_call(root, onto, volcano=c.analysis_cut.volcano is not None)
        return (
            f"- {c.id}: {c.text}, the open study analysis. {call}, "
            f"and {_cut_words(c.analysis_cut)}."
        )
    return f"- {c.id}: {c.search_name} ({c.search_display_name}), " + ", ".join(
        [
            *(
                f"{name}={bound.value.to_wire()}"
                for name, bound in c.resolved_params.items()
            ),
            *([settings] if (settings := criterion_settings(c)) else []),
        ]
    )


def plan_lines(spec: OperationalSpec, onto: CombineOp | None) -> list[str]:
    if spec.structure is None:
        msg = "A reading's spec states its structure."
        raise ValueError(msg)
    root = spec.structure.root
    searches = [_search_line(c, root, onto) for c in spec.criteria]
    return [
        *searches,
        f"- structure: {_onto_words(root, _ids(root), onto, _STRATEGY_IN_LINES)}",
    ]


def reading_label(spec: OperationalSpec, onto: CombineOp | None) -> str:
    names = {criterion.id: _named(criterion) for criterion in spec.criteria}
    if spec.structure is None:
        msg = "A reading's spec states its structure."
        raise ValueError(msg)
    return _onto_words(spec.structure.root, names, onto, _STRATEGY_NAMED)


__all__ = [
    "OfferedReading",
    "OntoStrategy",
    "combined_ids",
    "joined_to_the_strategy",
    "picked_plan_text",
    "plan_lines",
    "reading_label",
    "reading_roles",
    "reading_shape_refusal",
    "strategy_ids",
]
