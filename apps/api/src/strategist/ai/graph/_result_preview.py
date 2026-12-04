from __future__ import annotations

from typing import Any

from assistant_core.graph.emit import emit_chunk
from pydantic_ai.ui.vercel_ai.response_types import DataChunk

from strategist.ai.graph.turn_records import TurnMarkers
from strategist.domain.gene_preview import GENE_PREVIEW_PART
from strategist.domain.strategy.session import StrategySession
from strategist.services.strategies.gene_preview import read_gene_preview


async def show_a_changed_result(
    writer: Any, session: StrategySession, markers: TurnMarkers
) -> None:
    if not markers.take_unpreviewed_change():
        return
    preview = await read_gene_preview(session)
    if preview is not None:
        emit_chunk(
            writer,
            DataChunk(
                type=GENE_PREVIEW_PART,
                data=preview.model_dump(by_alias=True, mode="json"),
            ),
        )


__all__ = ["show_a_changed_result"]
