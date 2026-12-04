"""The name every step of a graph shows: a combine its operator, a search its own."""

from __future__ import annotations

from veupathdb.domain.strategy import StepKind, StrategyStep

from strategist.domain.strategy.combine_naming import (
    given_by_a_researcher,
    name_the_combines,
)
from strategist.domain.strategy.session import StrategyGraph
from strategist.domain.strategy.value_binding import bind_values
from strategist.services.strategies.sheet_params import SearchSheet, search_sheet


def _unnamed(step: StrategyStep) -> bool:
    return step.kind is not StepKind.COMBINE and not given_by_a_researcher(
        step.display_name, step.search_name
    )


async def name_the_steps(site_id: str, graph: StrategyGraph) -> None:
    name_the_combines(graph.steps)
    for step in graph.steps.values():
        match step:
            case StrategyStep(search_name=str(search_name)) if _unnamed(step):
                sheet = await search_sheet(
                    site_id, search_name, step.parameters, step.record_class
                )
                match sheet:
                    case SearchSheet():
                        held = bind_values(step.parameters, "held", sheet.parameters)
                        step.display_name = sheet.step_name(held)
                    case _:
                        pass
            case _:
                pass
