from __future__ import annotations

from dataclasses import dataclass, field
from uuid import UUID

from assistant_core.capabilities.repetition_guard import ToolRepetitionGuard
from assistant_core.graph.turn_state import DurableDeferral
from assistant_core.memory.schemas import MemoryValue
from pydantic_ai import UploadedFile
from veupathdb_mcp.records import LinkReading

from strategist.ai.agents.shown_experiment import ShownExperiment
from strategist.ai.agents.state import CreatedGeneSet
from strategist.ai.agents.tool_vocabulary import build_tool_repetition_guard
from strategist.ai.graph.runtime import Context
from strategist.ai.graph.state import PipelineState
from strategist.ai.graph.turn_records import TurnMarkers
from strategist.domain.follow_ups import FollowUpRow
from strategist.domain.strategy.draft import DraftWorkspace
from strategist.domain.strategy.expression_handles import StatedContext
from strategist.domain.strategy.session import StrategySession
from strategist.platform.refusals import RefusalBook
from strategist.services.strategies.context import StrategyMutationContext


@dataclass
class LeadDeps:
    state: PipelineState
    runtime: Context
    retrieved_memories: list[MemoryValue]
    tool_repetition_guard: ToolRepetitionGuard = field(
        default_factory=build_tool_repetition_guard,
    )
    durable_deferrals: dict[str, DurableDeferral] = field(default_factory=dict)
    created_gene_sets: list[CreatedGeneSet] = field(default_factory=list)
    refused_tally_columns: dict[int, set[str]] = field(default_factory=dict)
    linked_pages: list[LinkReading] = field(default_factory=list)
    shown_experiments: dict[str, ShownExperiment] = field(default_factory=dict)
    drafts: DraftWorkspace = field(default_factory=DraftWorkspace)
    sandbox_files: list[UploadedFile] = field(default_factory=list)
    sandbox_initial_file_ids: set[str] = field(default_factory=set)
    sandbox_model_id: str = ""
    sandbox_bytes_staged: int = 0
    sandbox_files_staged: int = 0
    sandbox_staged_cache: dict[str, str] = field(default_factory=dict)
    rows_at_start: tuple[FollowUpRow, ...] = field(init=False)

    def __post_init__(self) -> None:
        self.rows_at_start = self.state.domain.follow_ups.rows

    @property
    def conversation_id(self) -> UUID | None:
        return self.state.conversation_id

    @property
    def user_id(self) -> UUID | None:
        return self.runtime.user_id

    @property
    def site_id(self) -> str:
        return self.runtime.site_id

    def resolving(self) -> StatedContext:
        return StatedContext.of(
            self.site_id,
            "\n".join(self.state.researcher_messages()),
            written=self.state.domain.written_expressions,
            graph=self.runtime.strategy_session.get_graph(None),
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

    def to_strategy_context(self) -> StrategyMutationContext:
        return StrategyMutationContext(
            site_id=self.site_id,
            strategy_session=self.strategy_session,
            conversation_id=self.conversation_id,
            db_session_factory=self.runtime.db_session_factory,
            user_prompt=self.state.request_the_thread_answers,
        )
