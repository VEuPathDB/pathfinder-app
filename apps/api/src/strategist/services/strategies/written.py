from __future__ import annotations

from dataclasses import dataclass

from veupathdb.domain.strategy import StepKind

from strategist.domain.strategy.revision import strategy_revision
from strategist.domain.strategy.session import StrategySession
from strategist.domain.strategy.step_words import AddedSearch
from strategist.services.strategies.schemas import step_rationale_of
from strategist.services.strategies.sync_state import ensure_sync_state


@dataclass(frozen=True)
class WrittenStrategy:
    revision: str
    wdk_step_ids: tuple[tuple[str, int], ...]
    step_ids: frozenset[str]


def written_strategy(session: StrategySession) -> WrittenStrategy:
    graph = session.get_graph(None)
    return WrittenStrategy(
        revision="" if graph is None else strategy_revision(graph.to_strategy_ast()),
        wdk_step_ids=tuple(sorted(ensure_sync_state(session).wdk_step_ids.items())),
        step_ids=frozenset() if graph is None else frozenset(graph.steps),
    )


def searches_added_since(
    session: StrategySession, before: WrittenStrategy
) -> list[AddedSearch]:
    graph = session.get_graph(None)
    if graph is None:
        return []
    return [
        AddedSearch(
            step_id=step.id,
            search_display_name=step.display_label,
            criterion_text=graph.words.criterion_texts.get(step.id),
            rationale=step_rationale_of(graph.words, step),
        )
        for step in graph.steps.values()
        if step.id not in before.step_ids and step.kind is not StepKind.COMBINE
    ]
