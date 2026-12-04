from __future__ import annotations

from collections.abc import Mapping

from veupathdb.domain.strategy import StepKind, StrategyStep

from strategist.domain.strategy.combine_naming import name_the_combines
from strategist.domain.strategy.session import StrategyGraph
from strategist.domain.strategy.step_naming import StepTitle
from strategist.domain.strategy.step_words import StepWords
from strategist.domain.strategy.value_binding import bind_values
from strategist.domain.unread import Unread
from strategist.platform.errors import SiteUnavailableError
from strategist.services.strategies.sheet_params import SearchSheet, search_sheet


def _unnamed(step: StrategyStep) -> bool:
    return step.kind is not StepKind.COMBINE and step.display_name in (
        None,
        "",
        step.search_name,
    )


async def _title(
    site_id: str, search_name: str, step: StrategyStep
) -> StepTitle | None:
    sheet = await search_sheet(site_id, search_name, step.parameters, step.record_class)
    match sheet:
        case SearchSheet():
            held = bind_values(step.parameters, "held", sheet.parameters)
            return sheet.step_title(held)
        case Unread(reason=reason):
            raise SiteUnavailableError(site_id, reason)
        case None:
            return None


async def step_titles(
    site_id: str, steps: Mapping[str, StrategyStep]
) -> dict[str, StepTitle]:
    titles: dict[str, StepTitle] = {}
    for step in steps.values():
        match step:
            case StrategyStep(search_name=str(search_name)) if _unnamed(step):
                title = await _title(site_id, search_name, step)
                if title is not None and title.name != search_name:
                    titles[step.id] = title
            case _:
                pass
    return titles


def name_the_steps(graph: StrategyGraph, titles: Mapping[str, StepTitle]) -> None:
    name_the_combines(graph.steps)
    for step_id, title in titles.items():
        graph.steps[step_id].display_name = title.name
    graph.note_words(StepWords(titles=dict(titles)))
