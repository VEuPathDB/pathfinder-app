"""The mutable capture of one Lead run, the reply it writes, and the token and
cost accounting that charges it."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from assistant_core.capabilities.repetition_guard import BlockRule
from assistant_core.conversation.stream_parts.agent_topology import lead_usage_event
from assistant_core.graph.emit import emit_chunk, emit_turn_usage
from assistant_core.graph.turn_state import (
    ParkedCall,
    PendingApproval,
)
from assistant_core.platform.types import ReasoningEffort
from pydantic_ai.messages import (
    AgentStreamEvent,
    FunctionToolResultEvent,
    PartStartEvent,
)
from pydantic_ai.run import AgentRunResultEvent
from veupathdb.wdk import SiteInfo

from strategist.ai.capabilities.metering import (
    SpendMeter,
)
from strategist.ai.graph._facts_parts import FactsParts
from strategist.ai.graph.state import PipelineState
from strategist.ai.lead.run_stops import ToolRefusal, refusal_of
from strategist.ai.lead.turn_contract import LeadResponse
from strategist.domain.turn_facts import TurnFacts


@dataclass(frozen=True)
class GuardStop:
    """The call whose refusal ended the run, and the rule that refused it."""

    tool_name: str
    rule: BlockRule


@dataclass
class LeadRunCapture:
    """Terminal state captured from the Lead agent's streaming run."""

    # The text of the error chunk that ended the run, when one did.
    run_error: str | None = None
    provider_failed: bool = False
    unanswered_site: SiteInfo | None = None
    # Whether the model produced any part of an answer in this run.
    model_answered: bool = False
    response: LeadResponse | None = None
    refusals: dict[str, ToolRefusal] = field(default_factory=dict)
    lead_model: str = ""
    lead_reasoning_effort: ReasoningEffort | None = None
    pending_approval: PendingApproval | None = None
    # The parked call this run's answer resumed, when no new message came with it.
    answered_call: ParkedCall | None = None
    # The facts are settled once, when the run ends, and every reply written
    # after that is rendered from them; a reply streamed before is rendered
    # from the facts written beside it then.
    facts_shown: bool = False
    facts: TurnFacts = field(default_factory=TurnFacts)
    facts_parts: FactsParts = field(default_factory=FactsParts)

    def note_model_output(
        self,
        event: AgentStreamEvent | AgentRunResultEvent[Any],
    ) -> None:
        """Take a part the model started as proof that the model answered, and
        keep the last refusal of each tool."""
        match event:
            case PartStartEvent():
                self.model_answered = True
            case FunctionToolResultEvent():
                refusal = refusal_of(event)
                if refusal is not None:
                    self.refusals[refusal.tool_name] = refusal
            case _:
                return


def turn_with_spend(
    state: PipelineState, meter: SpendMeter, writer: Any
) -> PipelineState:
    """The turn with the runs beside the Lead added to its totals, reported."""
    if meter.tokens == 0 and meter.cost_usd == 0:
        return state
    tokens = state.turn_total_tokens + meter.tokens
    cost_usd = state.turn_total_cost_usd + meter.cost_usd
    emit_turn_usage(writer, tokens, str(cost_usd))
    return state.model_copy(
        update={"turn_total_tokens": tokens, "turn_total_cost_usd": cost_usd}
    )


def emit_lead_usage(
    writer: Any,
    capture: LeadRunCapture,
    tokens: int,
    cost_usd: str,
) -> None:
    """Report the spend under the model and the effort the Lead runs at."""
    emit_chunk(
        writer,
        lead_usage_event(
            model_id=capture.lead_model,
            tokens=tokens,
            cost_usd=cost_usd,
            reasoning_effort=capture.lead_reasoning_effort,
        ),
    )
