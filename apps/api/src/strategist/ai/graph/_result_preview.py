from __future__ import annotations

from typing import Any
from uuid import UUID

from assistant_core.graph.emit import emit_chunk
from pydantic_ai.ui.vercel_ai.response_types import DataChunk, FileChunk
from veupathdb.wdk import get_site

from strategist.ai.graph.turn_records import TurnMarkers
from strategist.domain.count_words import counted_records
from strategist.domain.result_line import RESULT_LINE_PART, ResultLine, files_beside
from strategist.domain.strategy.build_outcome import built_counts
from strategist.domain.strategy.session import StrategySession
from strategist.services.export.links import ResultAsk, result_link
from strategist.services.strategies.result_list import live_result_list_url


def result_line(session: StrategySession, conversation_id: UUID) -> ResultLine | None:
    graph = session.get_graph(None)
    sync = session.sync_state
    url = live_result_list_url(session.site_id, sync)
    root = None if sync is None else sync.wdk_root_step_id
    if graph is None or not graph.steps or url is None or root is None:
        return None
    count = built_counts(graph, sync).root_count
    return ResultLine(
        size=None if count is None else counted_records(count, graph.record_type),
        site_name=get_site(session.site_id).name,
        download_url=result_link(conversation_id, ResultAsk(step=root)),
        url=url,
    )


def show_a_changed_result(
    writer: Any, session: StrategySession, markers: TurnMarkers, conversation_id: UUID
) -> None:
    changed = markers.take_unpreviewed_change()
    line = result_line(session, conversation_id) if changed else None
    if line is not None:
        emit_chunk(
            writer,
            DataChunk(
                type=RESULT_LINE_PART,
                data=line.model_dump(by_alias=True, mode="json"),
            ),
        )
    for file in files_beside(line, markers.take_files()):
        emit_chunk(writer, FileChunk(url=file.url, media_type=file.media_type))


__all__ = ["result_line", "show_a_changed_result"]
