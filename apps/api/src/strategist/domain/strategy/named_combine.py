"""A combine the researcher names by its place in the tree, and the checks that
an edit moves only the combines the message states."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Literal

from pydantic import ConfigDict
from veupathdb.domain.strategy import CombineOp
from veupathdb.model import CamelModel

from strategist.domain.strategy.operational_spec import (
    StructureNode,
)

CombinePosition = Literal["root", "deepest"]


class NamedCombine(CamelModel):
    """The combine a message names by its place, and the operator it states."""

    model_config = ConfigDict(frozen=True)

    position: CombinePosition
    operator: CombineOp


def _combines(
    node: StructureNode, depth: int = 0
) -> Iterator[tuple[int, StructureNode]]:
    if node.kind == "combine":
        yield depth, node
    for child in node.inputs:
        yield from _combines(child, depth + 1)
