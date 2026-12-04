from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from assistant_core.graph.emit import emit_chunk
from pydantic_ai.ui.vercel_ai.response_types import DataChunk

from strategist.ai.graph.state import PipelineState
from strategist.domain.gene_preview import GENE_PREVIEW_PART
from strategist.domain.strategy.revision import strategy_revision
from strategist.domain.strategy.session import StrategySession
from strategist.services.strategies.gene_preview import read_gene_preview


def _revision(session: StrategySession) -> str:
    graph = session.get_graph(None)
    return strategy_revision(None if graph is None else graph.to_strategy_ast())


@dataclass(frozen=True)
class ResultPreview:
    session: StrategySession
    found: str

    @classmethod
    def at_turn_start(cls, session: StrategySession) -> ResultPreview:
        return cls(session=session, found=_revision(session))

    def _changed(self, state: PipelineState, *, fresh: bool) -> bool:
        clicked = state.turn_markers.row_outcome
        applied = fresh and clicked is not None and clicked.applied
        return applied or _revision(self.session) != self.found

    async def show(self, writer: Any, state: PipelineState, *, fresh: bool) -> None:
        if not self._changed(state, fresh=fresh):
            return
        preview = await read_gene_preview(self.session)
        if preview is not None:
            emit_chunk(
                writer,
                DataChunk(
                    type=GENE_PREVIEW_PART,
                    data=preview.model_dump(by_alias=True, mode="json"),
                ),
            )


__all__ = ["ResultPreview"]
