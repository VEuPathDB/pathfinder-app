"""How many records of each input a combine removed, as its facts row states."""

from __future__ import annotations

from dataclasses import dataclass

from assistant_core.platform.pydantic_base import CamelModel
from pydantic import ConfigDict
from veupathdb.domain.strategy import CombineOp

from strategist.domain.count_words import counted
from strategist.domain.strategy.combine_sides import Side, sides_holding_the_result


class RemovalFact(CamelModel):
    model_config = ConfigDict(frozen=True)

    input_name: str
    input_count: int
    removed: int

    def line(self, noun: str) -> str:
        return (
            f"Removed {self.removed:,} of the {counted(self.input_count, noun)} "
            f"in {self.input_name}"
        )


@dataclass(frozen=True)
class CountedInput:
    name: str
    count: int | None


def removals(
    operator: CombineOp | None,
    joined: int | None,
    inputs: dict[Side, CountedInput | None],
) -> list[RemovalFact]:
    if operator is None or joined is None:
        return []
    within = sides_holding_the_result(operator)
    return [
        RemovalFact(
            input_name=read.name, input_count=read.count, removed=read.count - joined
        )
        for side in (Side.LEFT, Side.RIGHT)
        if side in within
        and (read := inputs.get(side)) is not None
        and read.count is not None
    ]


__all__ = ["CountedInput", "RemovalFact", "removals"]
