"""The edit a refused INTERSECT of two organism scopes names, read from the tree."""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from typing import Literal

from pydantic import ConfigDict, Field
from veupathdb.domain.parameters import MultiPickValue, from_wire, species_of
from veupathdb.domain.strategy import CombineOp, StrategyStepNode, walk
from veupathdb.model import CamelModel
from veupathdb_mcp.catalog import ParameterInfo

from strategist.domain.strategy.constraints import Constraint
from strategist.domain.strategy.operational_spec import (
    Criterion,
    OperationalSpec,
    RequirementLink,
    SpecStructure,
    StructureNode,
    combine_nodes,
    criteria_under,
)
from strategist.domain.strategy.organism_scope import (
    SelectedOrganisms,
    SiteTaxa,
    dataset_organisms_of,
    organism_params_of,
    output_organisms,
)
from strategist.domain.strategy.orthology import projected_steps
from strategist.domain.strategy.spec_reconciliation import spec_without_steps
from strategist.domain.strategy.step_rationale import SearchRationale
from strategist.domain.strategy.value_binding import bind_values

ORTHOLOGY_TRANSFORM = "GenesByOrthologs"
_PAIR = 2


def scope_text(scope: set[str]) -> str:
    return ", ".join(sorted(scope))


def _path_to(node: StrategyStepNode, step_id: str) -> list[StrategyStepNode] | None:
    """The nodes from this one down to the step, the step last."""
    if node.id == step_id:
        return [node]
    for child in node.inputs():
        below = _path_to(child, step_id)
        if below is not None:
            return [node, *below]
    return None


def _transforms_above(
    root: StrategyStepNode,
    combine: StrategyStepNode,
    marked: Mapping[str, str],
    datasets: Mapping[str, frozenset[str]],
) -> list[tuple[str, set[str]]]:
    """The transforms the combine sits under that change the organism, nearest
    first. A transform beside the combine cannot hold the combine's criteria."""
    found: list[tuple[str, set[str]]] = []
    for node in reversed(_path_to(root, combine.id) or []):
        source = node.primary_input
        if node.infer_kind() != "transform" or source is None:
            continue
        output = output_organisms(node, marked, datasets)
        if output is not None and output != output_organisms(source, marked, datasets):
            found.append((node.search_name, output))
    return found


def experiment_searches(
    side: StrategyStepNode, datasets: Mapping[str, frozenset[str]]
) -> list[str]:
    if output_organisms(side, {}, datasets) is None:
        return []
    return sorted(
        {
            node.search_name
            for node in walk(side)
            if node.id in datasets
            and output_organisms(
                side, {}, {k: v for k, v in datasets.items() if k != node.id}
            )
            is None
        }
    )


def _dataset_remedy(
    combine: StrategyStepNode,
    scopes: tuple[set[str], set[str]],
    datasets: Mapping[str, frozenset[str]],
) -> str | None:
    """The transform that maps a side whose datasets fix its organism, or None
    when a parameter states some of the organism of each side."""
    sides = [experiment_searches(side, datasets) for side in combine.inputs()]
    if all(sides):
        return (
            "Each side runs on an experiment, and no parameter changes its "
            "organism. Map one side to the organism of the other with a "
            "GenesByOrthologs transform."
        )
    for searches, own, other in zip(sides, scopes, reversed(scopes), strict=True):
        if searches:
            runs = (
                "searches run on experiments"
                if len(searches) > 1
                else "search runs on an experiment"
            )
            return (
                f"The {', '.join(searches)} {runs} of {scope_text(own)}, and no "
                f"parameter changes that organism. Map that side to "
                f"{scope_text(other)} with a {ORTHOLOGY_TRANSFORM} transform."
            )
    return None


def remedy_for(
    root: StrategyStepNode,
    combine: StrategyStepNode,
    scopes: tuple[set[str], set[str]],
    marked: Mapping[str, str],
    datasets: Mapping[str, frozenset[str]],
) -> str:
    """The edit that makes the two scopes meet."""
    for search_name, output in _transforms_above(root, combine, marked, datasets):
        for side in scopes:
            if output == side:
                return (
                    f"Move the {scope_text(side)} criteria above the "
                    f"{search_name} transform."
                )
    by_dataset = _dataset_remedy(combine, scopes, datasets)
    if by_dataset is not None:
        return by_dataset
    return (
        f"Scope every seed to one organism: {scope_text(scopes[0])} or "
        f"{scope_text(scopes[1])}."
    )


class OrthologyReach(CamelModel):
    model_config = ConfigDict(frozen=True)

    taxa: SiteTaxa = Field(default_factory=SiteTaxa)
    sheet: list[ParameterInfo] = Field(default_factory=list)

    @property
    def serves_the_transform(self) -> bool:
        return any(info.organism_param for info in self.sheet)


class OrthologyMapping(CamelModel):
    model_config = ConfigDict(frozen=True)

    mapped: list[str]
    searches: list[str] = Field(default_factory=list)
    source: list[str]
    target: list[str]

    @property
    def same_species(self) -> bool:
        return len({species_of(o) for o in [*self.source, *self.target]}) == 1

    @property
    def transform_id(self) -> str:
        return f"{'_'.join(self.mapped)}_orthologs"

    def wraps(self, node: StructureNode) -> bool:
        return node.kind != "copy" and criteria_under(node) == frozenset(self.mapped)

    def reaches(self, spec: OperationalSpec) -> bool:
        held = {c.id for c in spec.criteria}
        return (
            spec.structure is not None
            and set(self.mapped) <= held
            and any(self.wraps(node) for node in _structure_nodes(spec.structure.root))
        )

    def reason(self) -> str:
        source, target = scope_text(set(self.source)), scope_text(set(self.target))
        if not self.searches:
            return f"The genes of {source} reach {target} through their orthologs."
        return (
            f"The {', '.join(self.searches)} search runs on an experiment of "
            f"{source}, and no parameter changes that organism, so its genes reach "
            f"{target} through their orthologs."
        )


def _structure_nodes(node: StructureNode) -> Iterator[StructureNode]:
    yield node
    for child in node.inputs:
        yield from _structure_nodes(child)


def _meets(source: set[str], target: set[str], taxa: SiteTaxa) -> bool:
    held = SelectedOrganisms(entries=frozenset(source), taxa=taxa)
    aimed = SelectedOrganisms(entries=frozenset(target), taxa=taxa)
    return bool(held.unplaced or aimed.unplaced) or held.meets(aimed)


def _offer(
    combine: StructureNode,
    by_id: Mapping[str, Criterion],
    marked: Mapping[str, str],
    datasets: Mapping[str, frozenset[str]],
    taxa: SiteTaxa,
) -> list[OrthologyMapping]:
    sides = [projected_steps(child, by_id) for child in combine.inputs]
    scopes = [output_organisms(side, marked, datasets) for side in sides]
    known = [scope for scope in scopes if scope is not None]
    if len(known) != len(scopes):
        return []
    runs = [experiment_searches(side, datasets) for side in sides]
    on_experiments = [index for index, searches in enumerate(runs) if searches]
    if len(on_experiments) == 1:
        [index] = on_experiments
        movable = [index]
    elif len(sides) == _PAIR:
        movable = [0, 1]
    else:
        return []
    found: list[OrthologyMapping] = []
    for index in movable:
        target = set[str]().union(*(s for at, s in enumerate(known) if at != index))
        if _meets(known[index], target, taxa):
            return []
        found.append(
            OrthologyMapping(
                mapped=sorted(criteria_under(combine.inputs[index])),
                searches=runs[index],
                source=sorted(known[index]),
                target=sorted(target),
            )
        )
    return found


def offers_by_combine(
    spec: OperationalSpec, taxa: SiteTaxa
) -> dict[frozenset[str], list[OrthologyMapping]]:
    if spec.structure is None:
        return {}
    by_id = {c.id: c for c in spec.criteria}
    marked = organism_params_of(spec.criteria)
    datasets = dataset_organisms_of(spec.criteria)
    return {
        criteria_under(combine): _offer(combine, by_id, marked, datasets, taxa)
        for combine in combine_nodes(spec.structure.root)
        if combine.operator is CombineOp.INTERSECT
    }


def orthology_offers(
    spec: OperationalSpec, taxa: SiteTaxa
) -> list[list[OrthologyMapping]]:
    return [offer for offer in offers_by_combine(spec, taxa).values() if offer]


def orthology_transform(
    mapping: OrthologyMapping,
    sheet: Sequence[ParameterInfo],
    *,
    record_class: str | None,
    requirements: Sequence[Constraint],
    chosen_by: Literal["chosen", "card"],
    basis: str,
) -> Criterion:
    organism = next(info.name for info in sheet if info.organism_param)
    defaults = {
        info.name: from_wire(info.param_kind, info.default_value)
        for info in sheet
        if info.bindable and info.name != organism and info.default_value
    }
    reason = mapping.reason()
    return Criterion(
        id=mapping.transform_id,
        text=(
            f"{scope_text(set(mapping.target))} orthologs of the genes of "
            f"{', '.join(mapping.searches) or scope_text(set(mapping.source))}"
        ),
        answers=[
            RequirementLink(requirement=c.id, param=organism)
            for c in requirements
            if c.organism in mapping.target
        ],
        search_name=ORTHOLOGY_TRANSFORM,
        record_class=record_class,
        role="transform",
        organism_param=organism,
        resolved_params={
            **bind_values(defaults, "default", sheet),
            **bind_values(
                {organism: MultiPickValue(values=mapping.target)},
                chosen_by,
                sheet,
                basis,
            ),
        },
        rationale=SearchRationale(
            search_name=ORTHOLOGY_TRANSFORM,
            basis="organism",
            term=scope_text(set(mapping.target)),
            reason=reason,
            tool_call_id="",
        ),
        carried=chosen_by == "chosen",
    )


def _wrapped(
    node: StructureNode, mapping: OrthologyMapping, transform_id: str
) -> StructureNode:
    if mapping.wraps(node):
        return StructureNode(kind="transform", criterion_id=transform_id, inputs=[node])
    return node.model_copy(
        update={"inputs": [_wrapped(c, mapping, transform_id) for c in node.inputs]}
    )


def mapped_by_orthology(
    spec: OperationalSpec, mapping: OrthologyMapping, transform: Criterion
) -> OperationalSpec:
    if spec.structure is None or not mapping.reaches(spec):
        return spec
    root = _wrapped(spec.structure.root, mapping, transform.id)
    return spec.model_copy(
        update={
            "criteria": [
                *(c for c in spec.criteria if c.id != transform.id),
                transform,
            ],
            "structure": SpecStructure(root=root),
        }
    )


def without_carried(spec: OperationalSpec) -> OperationalSpec:
    return spec_without_steps(spec, [c.id for c in spec.criteria if c.carried])


def carried_by_orthology(
    spec: OperationalSpec, reach: OrthologyReach, requirements: Sequence[Constraint]
) -> OperationalSpec:
    if not reach.serves_the_transform:
        return spec
    carried = without_carried(spec)
    for _ in range(len(carried.criteria)):
        same = next(
            (
                offer[0]
                for offer in orthology_offers(carried, reach.taxa)
                if len(offer) == 1 and offer[0].same_species
            ),
            None,
        )
        if same is None:
            break
        by_id = {c.id: c for c in carried.criteria}
        transform = orthology_transform(
            same,
            reach.sheet,
            record_class=by_id[same.mapped[0]].record_class,
            requirements=requirements,
            chosen_by="chosen",
            basis=same.reason(),
        )
        carried = mapped_by_orthology(carried, same, transform)
    return carried
