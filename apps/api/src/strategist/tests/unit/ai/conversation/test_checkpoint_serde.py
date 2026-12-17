"""Checkpoint payloads must survive the serializer the checkpointer runs with.

That serializer decodes the types on the allowlist and nothing else, so a state
type nobody registered fails here rather than on a persisted conversation.
"""

from uuid import UUID

from assistant_core.conversation.serde import (
    CORE_CHECKPOINT_TYPES,
    build_checkpoint_serde,
    checkpoint_types,
)
from assistant_core.graph.turn_state import (
    DurableTaskResult,
    PendingApproval,
    PendingDurableCall,
    SubAgentApprovalCall,
    SubAgentApprovalPending,
    UserQuestionAnswer,
)
from assistant_core.memory.schemas import MemoryValue
from assistant_core.platform.telemetry import TurnTelemetry
from assistant_core.platform.types import PaidBy
from pydantic_ai.ui.vercel_ai.request_types import (
    FileUIPart,
    TextUIPart,
    ToolApprovalResponded,
)
from veupathdb.domain.strategy import CombineOp

from strategist.ai.agents.state import SearchOverview
from strategist.ai.graph.state import (
    PipelineState,
    StrategyDomainState,
)
from strategist.assistants.strategist_spec import STRATEGIST_CHECKPOINT_TYPES
from strategist.domain.execution_plan import ExecutionPlan, ExecutionPlanStep
from strategist.domain.follow_ups import ClickedRow
from strategist.domain.separation import SeparationOffer
from strategist.domain.strategy.operational_spec import OperationalSpec
from strategist.tests._support.checkpoint_state import (
    TABLE_PNG,
    clicked_state,
    domain_state,
    memory_value,
    operational_spec,
    populated_state,
    search_overview,
)
from strategist.tests._support.separation import recorded_offer
from strategist.tests.unit.ai.conversation._checkpoint_samples import (
    pending_approval,
    pending_durable_call,
)

SAMPLES: dict[type, object] = {
    TextUIPart: TextUIPart(text="hello"),
    FileUIPart: TABLE_PNG,
    ToolApprovalResponded: ToolApprovalResponded(id="call_1", approved=True),
    MemoryValue: memory_value(),
    PendingApproval: pending_approval(),
    PendingDurableCall: pending_durable_call(),
    DurableTaskResult: DurableTaskResult(
        task_id=UUID("0c6100d2-0000-4000-8000-000000000001"),
        status="success",
        result={"genesTested": 5511},
    ),
    SubAgentApprovalPending: pending_approval().sub_agent,
    SubAgentApprovalCall: SubAgentApprovalCall(
        tool_call_id="call_delete_step",
        tool_name="delete_step",
        args={"step_id": "s2"},
    ),
    UserQuestionAnswer: UserQuestionAnswer(
        question_id="q1",
        prompt="Fold-change threshold?",
        chosen_labels=["2-fold"],
    ),
    PaidBy: PaidBy.DEPLOYMENT,
    TurnTelemetry: TurnTelemetry(
        input_uncached_tokens=100,
        offered_tools_count=41,
        reasoning_effort="medium",
        paid_by=PaidBy.DEPLOYMENT,
    ),
    SearchOverview: search_overview("transcript"),
    CombineOp: CombineOp.INTERSECT,
    OperationalSpec: operational_spec(),
    StrategyDomainState: domain_state(),
    SeparationOffer: recorded_offer(),
    ClickedRow: ClickedRow(row_id="r2", message_id=UUID(int=3)),
    ExecutionPlanStep: ExecutionPlanStep(
        id="step-1",
        title="Find kinase searches",
        status="done",
    ),
    ExecutionPlan: ExecutionPlan(
        id="plan-1",
        goal="Find kinases",
        steps=(
            ExecutionPlanStep(
                id="step-1",
                title="Find kinase searches",
                status="done",
            ),
        ),
        planner_model="openai:gpt-5.4",
        executor_model="openai:gpt-5.4-mini",
    ),
}


ALLOWLIST = checkpoint_types(STRATEGIST_CHECKPOINT_TYPES)


def _strict_roundtrip(value: object) -> object:
    """Round trip through the serializer the checkpointer runs with."""
    serde = build_checkpoint_serde(STRATEGIST_CHECKPOINT_TYPES)
    return serde.loads_typed(serde.dumps_typed(value))


def test_the_core_allowlist_holds_no_strategy_type() -> None:
    """A second assistant inherits the core tuple, so science must not be in it."""
    assert set(CORE_CHECKPOINT_TYPES).isdisjoint(
        {
            SearchOverview,
            OperationalSpec,
            StrategyDomainState,
        },
    )


def test_the_strategist_spec_declares_its_state_types() -> None:
    """The assistant carries the allowlist entries its own state needs."""
    registered = set(ALLOWLIST) - set(CORE_CHECKPOINT_TYPES)
    assert registered == {
        SearchOverview,
        CombineOp,
        OperationalSpec,
        StrategyDomainState,
        SeparationOffer,
        ClickedRow,
        ExecutionPlan,
        ExecutionPlanStep,
    }


def test_every_allowlisted_type_has_a_sample() -> None:
    assert set(ALLOWLIST) == set(SAMPLES)


def test_every_allowlisted_type_survives_strict_roundtrip() -> None:
    for type_, sample in SAMPLES.items():
        assert _strict_roundtrip(sample) == sample, type_


def test_a_populated_state_survives_strict_roundtrip_channel_by_channel() -> None:
    """LangGraph gives every top-level field its own channel, so each field
    value is encoded on its own."""
    state = clicked_state()
    for name in PipelineState.model_fields:
        value = getattr(state, name)
        assert _strict_roundtrip(value) == value, name


def test_a_populated_state_rebuilds_from_its_round_tripped_channels() -> None:
    state = clicked_state()
    channels = {
        name: _strict_roundtrip(getattr(state, name))
        for name in PipelineState.model_fields
    }
    assert PipelineState.model_validate(channels) == state


def test_a_populated_state_keeps_its_nested_types() -> None:
    domain = populated_state().domain
    restored = _strict_roundtrip(domain)
    assert isinstance(restored, StrategyDomainState)
    assert isinstance(restored.discovered_searches["GenesByTaxon"], SearchOverview)
    assert restored == domain


def test_nested_state_container_survives_strict_roundtrip() -> None:
    # The realistic shape: mixed strategist types nested inside plain containers.
    value = {
        "overviews": [search_overview("gene")],
        "operators": [CombineOp.INTERSECT],
    }
    assert _strict_roundtrip(value) == value


def test_tuples_restore_as_lists() -> None:
    # msgpack has no tuple type. Pinned so state that round-trips through a
    # checkpoint is never compared against a tuple and silently mismatched.
    assert _strict_roundtrip((CombineOp.UNION,)) == [CombineOp.UNION]
