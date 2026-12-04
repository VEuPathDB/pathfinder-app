from __future__ import annotations

from enum import StrEnum

from assistant_core.graph.emit import emit_chunk
from assistant_core.graph.tool_summary import count_noun, summary_chunks
from langgraph.config import get_stream_writer
from pydantic_ai import ApprovalRequired, RunContext

from strategist.ai.lead.sub_agent_tools import LeadDeps
from strategist.domain.strategy.build_outcome import built_counts
from strategist.domain.strategy.revision import strategy_revision
from strategist.domain.strategy.session import StrategyGraph
from strategist.domain.strategy.types import SyncStateProtocol


class WholeWrite(StrEnum):
    REPLACE = "replace"
    CLEAR = "clear"


def _replacement_question(
    write: WholeWrite, graph: StrategyGraph, sync_state: SyncStateProtocol | None
) -> str:
    root_count = built_counts(graph, sync_state).root_count
    held = count_noun(len(graph.steps), "step")
    counted = "" if root_count is None else f", {count_noun(root_count, 'gene')}"
    match write:
        case WholeWrite.REPLACE:
            return f"Replace the current strategy ({held}{counted}) with a new one?"
        case WholeWrite.CLEAR:
            return f"Clear the current strategy ({held}{counted})?"


def ask_before_replacing(
    ctx: RunContext[LeadDeps], write: WholeWrite = WholeWrite.REPLACE
) -> None:
    session = ctx.deps.runtime.strategy_session
    graph = session.get_graph(None)
    if graph is None or not graph.steps:
        return
    revision = strategy_revision(graph.to_strategy_ast())
    asked = ctx.deps.state.domain.replacements_asked
    call = ctx.tool_call_id or ""
    if ctx.tool_call_approved and asked.pop(call, None) == revision:
        return
    asked[call] = revision
    writer = get_stream_writer()
    question = _replacement_question(write, graph, session.sync_state)
    for chunk in summary_chunks(call, question):
        emit_chunk(writer, chunk)
    raise ApprovalRequired
