"""The orthology shape the requirements ask for, and the check that a tree
states that shape."""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from typing import Literal

from pydantic import ConfigDict
from veupathdb.domain.strategy import (
    StrategyStepNode,
    extract_output_organisms,
    walk,
)
from veupathdb.model import CamelModel

from strategist.domain.strategy.constraints import (
    Constraint,
    OrthologResult,
    OrthologValue,
)
from strategist.domain.strategy.operational_spec import OperationalSpec
from strategist.domain.strategy.organism_scope import organism_params_of
from strategist.domain.strategy.orthology import round_trip_wiring, stated_steps

OrthologyShape = Literal["transform", "round_trip"]

_TRANSFORM_NODE = (
    '{"kind": "transform", "criterionId": "<the transform>", "inputs": '
    "[<the source subtree>]}"
)
_SHAPE_OF: dict[OrthologResult, OrthologyShape] = {
    "orthologs": "transform",
    "source_genes": "round_trip",
}


class OrthologyRequest(CamelModel):
    model_config = ConfigDict(frozen=True)

    shape: OrthologyShape
    target: str = ""

    @classmethod
    def of(cls, requirements: Sequence[Constraint]) -> OrthologyRequest | None:
        found = [r for c in requirements if (r := cls._stated(c)) is not None]
        if not found or any(r != found[0] for r in found):
            return None
        return found[0]

    @classmethod
    def _stated(cls, requirement: Constraint) -> OrthologyRequest | None:
        match requirement.value:
            case OrthologValue(organisms=organisms, result=result) if result:
                target = organisms[0] if len(organisms) == 1 else ""
                return cls(shape=_SHAPE_OF[result], target=target)
            case _:
                return None


def _round_trips(
    tree: StrategyStepNode, marked: Mapping[str, str]
) -> Iterator[tuple[StrategyStepNode, StrategyStepNode]]:
    """Each transform that maps another transform's genes back to the organism
    of that transform's input, with that transform."""
    for back in walk(tree):
        there = back.primary_input
        if there is None or back.secondary_input is not None:
            continue
        source = there.primary_input
        if source is None or there.secondary_input is not None:
            continue
        organisms = extract_output_organisms(source, marked)
        mapped = extract_output_organisms(there, marked)
        if (
            organisms
            and mapped
            and mapped != organisms
            and extract_output_organisms(back, marked) == organisms
        ):
            yield back, there


def _one_way(
    tree: StrategyStepNode, marked: Mapping[str, str]
) -> Iterator[StrategyStepNode]:
    """Each transform to another organism that no transform maps back."""
    legs = {step.id for trip in _round_trips(tree, marked) for step in trip}
    for step in walk(tree):
        into = step.primary_input
        if into is None or step.secondary_input is not None or step.id in legs:
            continue
        mapped = extract_output_organisms(step, marked)
        organisms = extract_output_organisms(into, marked)
        if mapped and organisms and mapped != organisms:
            yield step


def _named(node: StrategyStepNode, marked: Mapping[str, str]) -> str:
    return ", ".join(sorted(extract_output_organisms(node, marked) or ()))


def orthology_shape_refusal(
    request: OrthologyRequest, spec: OperationalSpec, *, held: frozenset[str]
) -> str | None:
    """Why the spec's tree answers another orthology shape than the message
    asks for, or None.

    A transform the strategy ``held`` before the message is not read, so the
    message decides only the transforms it adds.
    """
    tree = stated_steps(spec)
    if tree is None:
        return None
    marked = organism_params_of(spec.criteria)
    if request.shape == "transform":
        trips = [b for b, t in _round_trips(tree, marked) if not {b.id, t.id} & held]
        if not trips:
            return None
        target = request.target or "another organism"
        genes = request.target or "that organism"
        return (
            f"The message carries the genes to {target}, which asks for one "
            f"transform whose result is the genes of {genes}. {trips[0].id} maps "
            f"them back to {_named(trips[0], marked)}, a round trip that keeps "
            f"the source genes. State {_TRANSFORM_NODE} with the organism the "
            f"message names, and no transform back."
        )
    added = [step for step in _one_way(tree, marked) if step.id not in held]
    if not added:
        return None
    step = added[0]
    source, mapped = _named(step.inputs()[0], marked), _named(step, marked)
    return (
        f"The message keeps the genes that have an ortholog in "
        f"{request.target or mapped}, which asks for the round trip that keeps "
        f"the source genes. {step.id} returns the genes of {mapped} where the "
        f"source holds genes of {source}. State {round_trip_wiring(source, mapped)}"
    )
