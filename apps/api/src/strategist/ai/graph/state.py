from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Annotated, Final
from uuid import UUID

from assistant_core.graph.turn_state import (
    ParkedCall,
    PendingApproval,
    PendingDurableCall,
    TurnState,
    UserQuestionAnswer,
)
from assistant_core.memory.store import StoredMemory
from assistant_core.platform.pydantic_base import CamelModel
from assistant_core.platform.types import ModelProvider
from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    TypeAdapter,
    WrapValidator,
)

from strategist.ai.agents.state import CreatedGeneSet, SearchOverview
from strategist.ai.graph.saved_domain import read_by_this_build
from strategist.ai.graph.turn_records import TurnMarkers, ZeroResultStep
from strategist.domain.eda_parts import OpenEdaSheet
from strategist.domain.eda_thread import EdaAnalysisFacts
from strategist.domain.evidence import NamedControlSet
from strategist.domain.exchanges import Exchange, kept_exchanges
from strategist.domain.execution_plan import ExecutionPlan
from strategist.domain.follow_ups import ClickedRow, FocusedStep, FollowUpRows
from strategist.domain.memory import MemoryKind
from strategist.domain.modes import PARKED_PHASES, ThreadMode
from strategist.domain.record_facts import SourceFact
from strategist.domain.separation import SeparationOffer
from strategist.domain.statistic_facts import StatisticFact
from strategist.domain.strategy.build_outcome import BuiltCounts
from strategist.domain.strategy.computed_groups import HeldComparison
from strategist.domain.strategy.draft_checkpoint import SerializedDraftWorkspace
from strategist.domain.strategy.question_options import PickTail, TailRule
from strategist.domain.strategy.questions import OpenQuestion
from strategist.domain.strategy.session import StrategyGraph

_MAX_STAGED_TABLE_SPECS = 4


class StagedTableSpec(CamelModel):
    """Cross-turn metadata for a table staged into an ephemeral sandbox container."""

    model_config = ConfigDict(frozen=True)

    filename: str
    source: str
    site_id: str
    columns: list[str] = Field(default_factory=list)
    row_count: int
    byte_size: int
    truncated: bool = False
    rehydrate_hint: str


class StrategyDomainState(BaseModel):
    """What the thread knows: the searches it saw, the analyses it holds and
    the markers of the message it answers."""

    model_config = ConfigDict(
        arbitrary_types_allowed=True, extra="ignore", revalidate_instances="always"
    )

    turn_markers: TurnMarkers = Field(default_factory=TurnMarkers)
    open_questions: list[OpenQuestion] = Field(default_factory=list)
    tail_picks: dict[str, PickTail] = Field(default_factory=dict)
    discovered_searches: dict[str, SearchOverview] = Field(default_factory=dict)
    created_gene_sets: list[CreatedGeneSet] = Field(default_factory=list)
    computed_comparisons: dict[str, HeldComparison] = Field(default_factory=dict)
    written_expressions: dict[str, str] = Field(default_factory=dict)
    # The EDA filter sheet the thread holds open, and the study it describes.
    open_eda_sheet: OpenEdaSheet | None = None
    # The analysis-state card the thread last showed. A tool emits the card
    # again only when the state differs from this.
    eda_analysis: EdaAnalysisFacts | None = None
    # The statistics the EDA service computed on this thread, the latest read of
    # each id. A later turn's facts hold them.
    statistics: list[StatisticFact] = Field(default_factory=list)
    # The records the latest facts part that showed records showed, each with
    # its page. A later turn cites them and reads them as the genes shown.
    shown_records: list[SourceFact] = Field(default_factory=list)
    # Every message the researcher wrote for the request the thread answers,
    # oldest first.
    request_messages: list[str] = Field(default_factory=list)
    # The last exchanges of the conversation as the researcher read them.
    exchanges: list[Exchange] = Field(default_factory=list)
    # How many memories of each kind the agent can recall, read when a turn opens.
    memory_index: dict[MemoryKind, int] = Field(default_factory=dict)
    # The memories a card of this conversation has shown, each as kind:key.
    shown_memories: list[str] = Field(default_factory=list)
    # Every search that emptied a step on some build of this thread. A later
    # build that fills one of them is the recovery a case records.
    zero_result_history: list[ZeroResultStep] = Field(default_factory=list)
    # Every strategy a separation run offered for this request, by task id, so
    # a card answered a turn later reads its offer from the checkpoint.
    separation_offers: dict[str, SeparationOffer] = Field(default_factory=dict)
    # The saved control sets attached to this conversation. A control test,
    # a sweep or a scored comparison runs on no other set.
    control_sets: list[NamedControlSet] = Field(default_factory=list)
    follow_ups: FollowUpRows = Field(default_factory=FollowUpRows)
    replacements_asked: dict[str, str] = Field(default_factory=dict)
    # In-progress draft workspace kept only while the turn is parked on a card or task.
    parked_drafts: SerializedDraftWorkspace | None = None
    # Active checklist for opt-in plan-execute turns.
    active_plan: ExecutionPlan | None = None
    # Recent sandbox-staged table specs so later turns can re-stage after containers reset.
    staged_tables: list[StagedTableSpec] = Field(default_factory=list)

    def for_another_account(self) -> StrategyDomainState:
        return self.model_copy(
            update={
                "created_gene_sets": [],
                "separation_offers": {},
                "control_sets": [],
                "memory_index": {},
                "shown_memories": [],
                "follow_ups": self.follow_ups.replaced_by(()),
                "replacements_asked": {},
                "parked_drafts": None,
                "active_plan": None,
                "staged_tables": [],
            }
        )

    def record_staged_table(self, spec: StagedTableSpec) -> None:
        """Keep the newest staged table specs, deduplicated by filename."""
        kept = [item for item in self.staged_tables if item.filename != spec.filename]
        kept.append(spec)
        self.staged_tables = kept[-_MAX_STAGED_TABLE_SPECS:]

    def attach_control_set(self, attached: NamedControlSet) -> None:
        """Attach a saved control set; a set attached before is held once."""
        if all(held.id != attached.id for held in self.control_sets):
            self.control_sets.append(attached)

    def set_the_cleared_strategy_aside(self) -> None:
        self.request_messages = []
        self.open_questions = []
        self.tail_picks = {}
        self.separation_offers = {}
        self.control_sets = []
        self.parked_drafts = None
        self.active_plan = None

    def record_zero_results(self, graph: StrategyGraph, counts: BuiltCounts) -> None:
        known = {entry.search_name for entry in self.zero_result_history}
        for step_id in counts.zero_step_ids:
            step = graph.steps.get(step_id)
            if step is None or step.search_name is None or step.operator is not None:
                continue
            if step.search_name in known:
                continue
            known.add(step.search_name)
            self.zero_result_history.append(
                ZeroResultStep(
                    search_name=step.search_name,
                    criterion_text=step.display_name or step.display_label,
                )
            )

    def record_questions(self, questions: Iterable[OpenQuestion]) -> None:
        for question in questions:
            held = [q.question for q in self.open_questions]
            if question.question in held:
                self.open_questions[held.index(question.question)] = question
            else:
                self.open_questions.append(question)

    def answer_the_recorded(self, answers: Sequence[UserQuestionAnswer]) -> None:
        answered = {a.prompt: a for a in answers}
        for question in self.open_questions:
            answer = answered.get(question.question)
            if answer is None:
                continue
            for option in question.options:
                match option.binding:
                    case PickTail() as pick if option.label in answer.chosen_labels:
                        self.tail_picks[option.label] = pick
                    case _:
                        pass
        self.open_questions = [
            q for q in self.open_questions if q.question not in answered
        ]

    def tail_rules_on(self, variable_name: str) -> dict[str, TailRule]:
        return {
            label: pick.rule
            for label, pick in self.tail_picks.items()
            if pick.variable_name == variable_name
        }

    def record_request_text(self, text: str) -> None:
        if text and text not in self.request_messages:
            self.request_messages.append(text)

    def markers_for(self, message_id: UUID | None) -> TurnMarkers:
        """This turn's markers. The record rotates on a new user message."""
        if self.turn_markers.message_id != message_id:
            self.turn_markers = TurnMarkers(message_id=message_id)
        return self.turn_markers

    def record_shown(self, records: Sequence[SourceFact]) -> None:
        """Keep the records a facts part showed. A part that shows none keeps
        the records an earlier part showed."""
        if records:
            self.shown_records = list(records)

    def memories_to_show(self, recalled: Sequence[StoredMemory]) -> list[StoredMemory]:
        """The recalled memories no card of this conversation has shown, which
        count as shown from now on."""
        fresh = [
            m for m in recalled if f"{m.value.kind}:{m.key}" not in self.shown_memories
        ]
        self.shown_memories += [f"{m.value.kind}:{m.key}" for m in fresh]
        return fresh

    def record_exchange(self, exchange: Exchange) -> None:
        """Keep the exchange as the newest of the conversation's last exchanges."""
        self.exchanges = kept_exchanges(self.exchanges, exchange)

    def record_statistics(self, statistics: Iterable[StatisticFact]) -> None:
        """Keep each statistic, a later read of one id in place of the earlier."""
        held = {statistic.id: statistic for statistic in self.statistics}
        held.update({statistic.id: statistic for statistic in statistics})
        self.statistics = list(held.values())

    def pin_eda_sheet(self, sheet: OpenEdaSheet) -> None:
        """Open the filter sheet for a study, replacing anything it holds."""
        self.open_eda_sheet = sheet

    def close_eda_sheet(self) -> None:
        """Drop the sheet whose subset is now applied."""
        self.open_eda_sheet = None

    def close_eda_sheet_of_another_study(self, dataset_id: str) -> None:
        """Drop the sheet when the conversation opens a different study.

        A study the conversation no longer has open cannot be filtered, so its
        sheet describes nothing the model can act on.
        """
        sheet = self.open_eda_sheet
        if sheet is not None and sheet.dataset_id != dataset_id:
            self.open_eda_sheet = None


_THREAD_MODE: Final = TypeAdapter[ThreadMode](ThreadMode)


def _a_thread_mode(mode: str) -> str:
    return _THREAD_MODE.validate_python(mode)


def _parked_here[C: ParkedCall](call: C | None) -> C | None:
    if call is not None and call.phase not in PARKED_PHASES:
        msg = f"no agent of this build parks a call in phase {call.phase!r}"
        raise ValueError(msg)
    return call


class PipelineState(TurnState):
    model_config = ConfigDict(arbitrary_types_allowed=True, extra="ignore")

    mode: Annotated[
        str, AfterValidator(_a_thread_mode), WrapValidator(read_by_this_build)
    ]
    pending_approval: Annotated[
        PendingApproval | None,
        AfterValidator(_parked_here),
        WrapValidator(read_by_this_build),
    ] = None
    pending_durable_call: Annotated[
        PendingDurableCall | None,
        AfterValidator(_parked_here),
        WrapValidator(read_by_this_build),
    ] = None

    domain: Annotated[StrategyDomainState, WrapValidator(read_by_this_build)] = Field(
        default_factory=StrategyDomainState
    )
    clicked_row: ClickedRow | None = None
    focused_step: FocusedStep | None = None
    code_execution_enabled: bool = True
    plan_execute: bool = False
    plan_execute_provider: ModelProvider | None = None

    @property
    def clicked_row_id(self) -> str | None:
        clicked = self.clicked_row
        if clicked is None or clicked.message_id != self.user_message_id:
            return None
        return clicked.row_id

    @property
    def focused_step_ids(self) -> tuple[str, ...]:
        focused = self.focused_step
        if focused is None or focused.message_id != self.user_message_id:
            return ()
        return focused.all_step_ids

    @property
    def focused_step_id(self) -> str | None:
        ids = self.focused_step_ids
        return ids[0] if ids else None

    @property
    def turn_markers(self) -> TurnMarkers:
        """What the Lead already did for the message this turn answers."""
        return self.domain.markers_for(self.user_message_id)

    @property
    def request_the_thread_answers(self) -> str:
        """The request the thread answers, or this message when none is recorded."""
        held = self.domain.request_messages
        return held[0] if held else self.user_prompt

    def researcher_messages(self) -> list[str]:
        """Every message the researcher wrote for the request, oldest first, once each."""
        domain = self.domain
        found = [*domain.request_messages, self.user_prompt]
        return list(dict.fromkeys(text for text in found if text))

    def said_messages(self) -> list[str]:
        said = [exchange.said for exchange in self.domain.exchanges]
        return list(dict.fromkeys(text for text in [*said, self.user_prompt] if text))
