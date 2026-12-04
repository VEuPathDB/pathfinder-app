from __future__ import annotations

from dataclasses import dataclass, field
from uuid import UUID

from assistant_core.capabilities.repetition_guard import ToolRepetitionGuard
from assistant_core.graph.turn_state import DurableDeferral
from assistant_core.memory.schemas import MemoryValue
from veupathdb_mcp.catalog import ResolveContext
from veupathdb_mcp.records import LinkReading

from strategist.ai.agents.shown_experiment import ShownExperiment
from strategist.ai.agents.state import CreatedGeneSet
from strategist.ai.agents.tool_vocabulary import build_tool_repetition_guard
from strategist.ai.graph.runtime import Context
from strategist.ai.graph.state import PipelineState
from strategist.ai.graph.turn_records import TurnMarkers
from strategist.ai.lead.intent import UserIntent
from strategist.domain.strategy.session import StrategySession
from strategist.domain.strategy.strategy_check import LackingCriteria
from strategist.platform.refusals import RefusalBook
from strategist.services.strategies.measurements import TurnCounts


@dataclass
class LeadDeps:
    state: PipelineState
    intent: UserIntent | None
    runtime: Context
    retrieved_memories: list[MemoryValue]
    tool_repetition_guard: ToolRepetitionGuard = field(
        default_factory=build_tool_repetition_guard,
    )
    durable_deferrals: dict[str, DurableDeferral] = field(default_factory=dict)
    created_gene_sets: list[CreatedGeneSet] = field(default_factory=list)
    turn_counts: TurnCounts = field(default_factory=TurnCounts)
    refused_tally_columns: dict[int, set[str]] = field(default_factory=dict)
    linked_pages: list[LinkReading] = field(default_factory=list)
    shown_experiments: dict[str, ShownExperiment] = field(default_factory=dict)
    unavailable_criteria: LackingCriteria = field(default_factory=LackingCriteria)

    @property
    def conversation_id(self) -> UUID | None:
        return self.state.conversation_id

    @property
    def user_id(self) -> UUID | None:
        return self.runtime.user_id

    @property
    def site_id(self) -> str:
        return self.runtime.site_id

    def resolving(self) -> ResolveContext:
        return ResolveContext(
            site_id=self.site_id, message="\n".join(self.state.researcher_messages())
        )

    @property
    def refusal_book(self) -> RefusalBook:
        return self.state.turn_markers.refusal_book

    @property
    def turn_markers(self) -> TurnMarkers:
        return self.state.turn_markers

    @property
    def strategy_session(self) -> StrategySession:
        return self.runtime.strategy_session

    @property
    def step_count(self) -> int:
        return len(self.runtime.strategy_session.step_ids())
