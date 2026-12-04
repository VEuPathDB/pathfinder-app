"""What a finished, checked Strategist turn is worth remembering.

Turns the strategy the site holds and the turn's gene sets into memory
candidates with deterministic keys, so a later turn updates a memory rather
than duplicating it.
"""

from __future__ import annotations

from datetime import UTC, datetime

from assistant_core.memory.autowrite import MemoryCandidate
from assistant_core.memory.schemas import MemoryValue

from strategist.ai.agents.state import CreatedGeneSet
from strategist.ai.graph.state import PipelineState
from strategist.ai.lead.case_memory import collect_case_candidates, structure_words
from strategist.domain.strategy.build_outcome import BuiltCounts
from strategist.domain.strategy.session import StrategyGraph

__all__ = ["collect_memory_candidates"]

_SUMMARY_LIMIT = 120


def collect_memory_candidates(
    state: PipelineState, *, graph: StrategyGraph | None, counts: BuiltCounts
) -> list[MemoryCandidate]:
    candidates: list[MemoryCandidate] = [
        (_gene_set_value(state, created), f"gene_set_note:{created.id}")
        for created in state.domain.created_gene_sets
    ]
    if not state.turn_markers.strategy_checked:
        return candidates
    root_id = counts.root_id
    if graph is not None and root_id is not None and root_id in graph.steps:
        candidates.append(
            (
                _strategy_value(state, graph, root_id, counts),
                f"strategy:{state.conversation_id.hex}",
            )
        )
    candidates.extend(collect_case_candidates(state, graph=graph, counts=counts))
    return candidates


def _strategy_value(
    state: PipelineState, graph: StrategyGraph, root_id: str, counts: BuiltCounts
) -> MemoryValue:
    request = state.request_the_thread_answers
    return MemoryValue(
        kind="strategy",
        name=f"chat-{state.conversation_id.hex[:8]}",
        summary=request[:_SUMMARY_LIMIT],
        tags=[state.site_id] if state.site_id else [],
        site_id=state.site_id,
        content={
            "structure": structure_words(graph, root_id),
            "root_count": counts.root_count,
            "user_prompt": request,
        },
        source_conversation_id=state.conversation_id,
        created_at=datetime.now(UTC),
    )


def _gene_set_value(state: PipelineState, created: CreatedGeneSet) -> MemoryValue:
    """One note about a saved set, named the way the researcher named it.

    The store embeds the name and the summary, so a note keyed by the id alone
    matches nothing the researcher would ask for.
    """
    return MemoryValue(
        kind="gene_set_note",
        name=created.name,
        summary=(f"{created.name}: a workbench gene set of {created.gene_count} genes"),
        tags=[state.site_id] if state.site_id else [],
        site_id=state.site_id,
        content={
            "gene_set_id": created.id,
            "name": created.name,
            "gene_count": created.gene_count,
        },
        source_conversation_id=state.conversation_id,
        created_at=datetime.now(UTC),
    )
