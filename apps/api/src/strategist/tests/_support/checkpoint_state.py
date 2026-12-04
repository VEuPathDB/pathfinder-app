from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

from assistant_core.graph.turn_state import UserQuestionAnswer
from assistant_core.memory.schemas import MemoryValue
from pydantic_ai.ui.vercel_ai.request_types import (
    FileUIPart,
    TextUIPart,
    ToolApprovalResponded,
)
from veupathdb.domain.parameters import StringValue
from veupathdb.domain.strategy import CombineOp

from strategist.ai.agents.state import CreatedGeneSet, SearchOverview
from strategist.ai.graph.state import PipelineState, StrategyDomainState
from strategist.domain.control_enrichment import ControlEnrichment
from strategist.domain.evidence import NamedControlSet
from strategist.domain.follow_ups import (
    FINISH_LABEL,
    ClickedRow,
    FollowUpRow,
    FollowUpRows,
)
from strategist.domain.separation import SeparationOffer
from strategist.domain.strategy.constraints import (
    Constraint,
    ConstraintKind,
    ConstraintSource,
)
from strategist.domain.strategy.operational_spec import (
    Criterion,
    DroppedCriterion,
    OpenSlot,
    OperationalSpec,
    SpecStructure,
    StructureNode,
)
from strategist.domain.strategy.questions import OpenQuestion
from strategist.domain.strategy.reading_plan import OfferedReading
from strategist.tests._support.bound_values import bound
from strategist.tests._support.separation import TASK_ID, recorded_offer
from strategist.tests.unit.ai.conversation._checkpoint_samples import pending_approval


def recorded_bytes_offer() -> SeparationOffer:
    offer = recorded_offer()
    return offer.model_copy(
        update={
            "enrichment": ControlEnrichment(
                population=120,
                positives=80,
                returned=50,
                positives_returned=50,
                p_value=float.fromhex("0x1.0ffcbf997df54p-41"),
            )
        }
    )


def search_overview(record_type: str) -> SearchOverview:
    return SearchOverview(
        search_name="GenesByTaxon",
        display_name="Genes by Taxon",
        record_type=record_type,
        description="Organism-scoped gene search",
        parameter_names=["organism"],
        required_params=["organism"],
    )


def memory_value() -> MemoryValue:
    return MemoryValue(
        kind="knowledge",
        name="obp-note",
        summary="OBPs are odorant binding proteins",
        content={"detail": "vectorbase"},
        created_at=datetime(2026, 8, 7, tzinfo=UTC),
    )


def operational_spec() -> OperationalSpec:
    return OperationalSpec(
        goal="find drug targets",
        interpreted_goal="protein kinases in P. falciparum",
        criteria=[
            Criterion(
                id="c1",
                text="kinases",
                search_name="GenesByGoTerm",
                resolved_params=bound({"go_term": StringValue(value="GO:0004672")}),
                open_params=[OpenSlot(criterion_id="c1", param_name="evidence_code")],
            ),
            Criterion(id="c2", text="P. falciparum", search_name="GenesByTaxon"),
        ],
        dropped=[DroppedCriterion(text="host response", reason="no gene search")],
        constraints=[
            Constraint(
                id="0000000000c1",
                kind=ConstraintKind.ORGANISM,
                requested_value="P. falciparum 3D7",
                label="organism",
                source=ConstraintSource.USER_EXPLICIT,
            ),
        ],
        structure=SpecStructure(
            root=StructureNode(
                kind="combine",
                operator=CombineOp.INTERSECT,
                inputs=[
                    StructureNode(kind="leaf", criterion_id="c1"),
                    StructureNode(kind="leaf", criterion_id="c2"),
                ],
            ),
        ),
    )


def domain_state() -> StrategyDomainState:
    return StrategyDomainState(
        discovered_searches={"GenesByTaxon": search_overview("transcript")},
        created_gene_sets=[CreatedGeneSet(id="gs-1", name="kinase hits", gene_count=2)],
        open_questions=[
            OpenQuestion(
                question="Which gametocyte RNA-seq study?",
                dimension=ConstraintKind.DATA_TYPE,
                recommended_value="P. falciparum 3D7 gametocyte RNA-seq",
            ),
        ],
        offered_readings={
            "kinases": OfferedReading(
                label="kinases",
                plan="kinases",
                gene_count=12,
                spec=operational_spec(),
            )
        },
        separation_offers={str(TASK_ID): recorded_bytes_offer()},
        control_sets=[NamedControlSet(id="cs-1", name="kinase controls")],
        request_messages=["find drug targets"],
    )


TABLE_PNG = FileUIPart(
    media_type="image/png",
    filename="table.png",
    url="data:image/png;base64,iVBORw0KGgo=",
)


def populated_state() -> PipelineState:
    return PipelineState(
        conversation_id=UUID(int=1),
        user_id=UUID(int=2),
        site_id="plasmodb",
        mode="strategy",
        user_message_id=UUID(int=3),
        user_prompt="find drug targets",
        user_parts=[TABLE_PNG, TextUIPart(text="find drug targets", state="done")],
        turn_trace_id=str(UUID(int=4)),
        turn_message_id=UUID(int=5),
        turn_created_at="2026-08-21T00:00:00+00:00",
        turn_start_event_id=7,
        turn_total_tokens=1234,
        turn_total_cost_usd=Decimal("0.0042"),
        pending_approval=pending_approval(),
        approval_responses={
            "call_verify_strategy": ToolApprovalResponded(
                id="call_verify_strategy",
                approved=True,
            ),
        },
        user_question_answers={
            "call_consult": [
                UserQuestionAnswer(
                    question_id="q1",
                    prompt="Fold-change threshold?",
                    chosen_labels=["2-fold"],
                ),
            ],
        },
        retrieved_memories=[memory_value()],
        domain=domain_state(),
    )


def clicked_state() -> PipelineState:
    state = populated_state()
    state.domain.follow_ups = FollowUpRows().replaced_by(
        [
            FollowUpRow(
                id="r1",
                label="Keep those expressed in blood stages",
                kind="add_step",
                search_name="GenesByRNASeqEvidence",
                parameters={"stage": ["blood"]},
                operator=CombineOp.INTERSECT,
                count=410,
            ),
            FollowUpRow(id="r2", label=FINISH_LABEL, kind="finish"),
        ]
    )
    state.clicked_row = ClickedRow(row_id="r2", message_id=UUID(int=3))
    return state
