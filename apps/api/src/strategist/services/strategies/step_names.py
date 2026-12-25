from __future__ import annotations

import asyncio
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


_TITLE_CONCURRENCY = 4


async def step_titles(
    site_id: str, steps: Mapping[str, StrategyStep]
) -> dict[str, StepTitle]:
    targets = [
        (step.id, step.search_name, step)
        for step in steps.values()
        if isinstance(step, StrategyStep)
        and isinstance(step.search_name, str)
        and _unnamed(step)
    ]
    if not targets:
        return {}
    sem = asyncio.Semaphore(_TITLE_CONCURRENCY)

    async def _one(
        step_id: str, search_name: str, step: StrategyStep
    ) -> tuple[str, StepTitle] | None:
        async with sem:
            title = await _title(site_id, search_name, step)
        if title is not None and title.name != search_name:
            return step_id, title
        return None

    results = await asyncio.gather(
        *(_one(step_id, search_name, step) for step_id, search_name, step in targets)
    )
    return {
        step_id: title
        for item in results
        if item is not None
        for step_id, title in (item,)
    }


def name_the_steps(graph: StrategyGraph, titles: Mapping[str, StepTitle]) -> None:
    name_the_combines(graph.steps)
    for step_id, title in titles.items():
        graph.steps[step_id].display_name = title.name
    graph.note_words(StepWords(titles=dict(titles)))
