from __future__ import annotations

from collections.abc import Iterable
from typing import Literal

from assistant_core.platform.pydantic_base import CamelModel
from pydantic import ConfigDict
from veupathdb.domain.strategy import CombineOp, StrategyStepNode

from strategist.domain.evidence import GeneFit
from strategist.domain.strategy.combine_sides import Side, one_side_holding_the_result

type Holding = Literal["in", "out", "unread"]

_SET_OPERATORS = frozenset(
    {
        CombineOp.INTERSECT,
        CombineOp.UNION,
        CombineOp.MINUS,
        CombineOp.LONLY,
        CombineOp.RMINUS,
        CombineOp.RONLY,
    }
)


class StepFact(CamelModel):
    model_config = ConfigDict(frozen=True)

    title: str
    holding: Holding
    subtracted: bool = False

    @property
    def fits(self) -> GeneFit:
        if self.holding == "unread":
            return "unclear"
        return "yes" if (self.holding == "in") != self.subtracted else "no"

    @property
    def sentence(self) -> str:
        if self.holding == "unread":
            return f"The site did not say whether the step '{self.title}' holds it"
        where = "In" if self.holding == "in" else "Not in"
        subtracted = ", which the strategy subtracts" if self.subtracted else ""
        return f"{where} the step '{self.title}'{subtracted}"


type Implied = Literal["in", "out"] | None

_IMPLIED_INPUTS: dict[tuple[CombineOp | None, Implied], tuple[Implied, Implied]] = {
    (CombineOp.INTERSECT, "in"): ("in", "in"),
    (CombineOp.UNION, "out"): ("out", "out"),
    (CombineOp.MINUS, "in"): ("in", "out"),
    (CombineOp.LONLY, "in"): ("in", "out"),
    (CombineOp.RMINUS, "in"): ("out", "in"),
    (CombineOp.RONLY, "in"): ("out", "in"),
}


def implied_holdings(
    node: StrategyStepNode, held: Implied = "in"
) -> dict[str, Implied]:
    primary, secondary = node.primary_input, node.secondary_input
    if primary is None or secondary is None:
        return {node.id: held}
    if node.operator not in _SET_OPERATORS:
        return {}
    left, right = _IMPLIED_INPUTS.get((node.operator, held), (None, None))
    return {**implied_holdings(primary, left), **implied_holdings(secondary, right)}


def _every_fit(fits: Iterable[GeneFit]) -> GeneFit:
    held = set(fits)
    if "no" in held:
        return "no"
    return "unclear" if "unclear" in held else "yes"


def _any_fit(fits: Iterable[GeneFit]) -> GeneFit:
    held = set(fits)
    if "yes" in held:
        return "yes"
    return "unclear" if "unclear" in held else "no"


def _facts(
    node: StrategyStepNode,
    linked: frozenset[str],
    facts: dict[str, StepFact],
    *,
    subtracted: bool,
) -> tuple[GeneFit, list[StepFact]] | None:
    primary, secondary = node.primary_input, node.secondary_input
    if primary is None or secondary is None:
        if node.id not in linked:
            return None
        fact = facts[node.id].model_copy(update={"subtracted": subtracted})
        return fact.fits, [fact]
    if node.operator is None or node.operator not in _SET_OPERATORS:
        return None
    kept = one_side_holding_the_result(node.operator)
    found = [
        part
        for part in (
            _facts(
                primary,
                linked,
                facts,
                subtracted=subtracted != (kept is Side.RIGHT),
            ),
            _facts(
                secondary,
                linked,
                facts,
                subtracted=subtracted != (kept is Side.LEFT),
            ),
        )
        if part is not None
    ]
    if not found:
        return None
    joined = (
        _any_fit if (node.operator is CombineOp.UNION) != subtracted else _every_fit
    )
    return joined(f for f, _ in found), [fact for _, held in found for fact in held]
