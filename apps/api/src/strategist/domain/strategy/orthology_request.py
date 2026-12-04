"""The orthology shape the requirements ask for, and the check that a tree
states that shape."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Literal

from pydantic import ConfigDict
from veupathdb.domain.strategy import (
    StrategyStepNode,
    extract_output_organisms,
)
from veupathdb.model import CamelModel

from strategist.domain.strategy.constraints import (
    Constraint,
    OrthologResult,
    OrthologValue,
)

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


def _named(node: StrategyStepNode, marked: Mapping[str, str]) -> str:
    return ", ".join(sorted(extract_output_organisms(node, marked) or ()))
