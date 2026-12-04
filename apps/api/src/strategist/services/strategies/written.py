from __future__ import annotations

from dataclasses import dataclass

from strategist.domain.strategy.revision import strategy_revision
from strategist.domain.strategy.session import StrategySession
from strategist.services.strategies.sync_state import ensure_sync_state


@dataclass(frozen=True)
class WrittenStrategy:
    revision: str
    wdk_step_ids: tuple[tuple[str, int], ...]


def written_strategy(session: StrategySession) -> WrittenStrategy:
    graph = session.get_graph(None)
    return WrittenStrategy(
        revision="" if graph is None else strategy_revision(graph.to_strategy_ast()),
        wdk_step_ids=tuple(sorted(ensure_sync_state(session).wdk_step_ids.items())),
    )
