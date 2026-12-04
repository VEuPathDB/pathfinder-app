from __future__ import annotations

from assistant_core.graph.turn_state import PendingApproval, UserQuestionAnswer
from pydantic_ai import RunContext
from veupathdb.domain.parameters import StringValue

from strategist.ai.lead.deps import LeadDeps
from strategist.ai.single.agent import pinned_picked_reading
from strategist.domain.modes import READINGS_PHASE
from strategist.domain.strategy.operational_spec import (
    BoundValue,
    Criterion,
    OperationalSpec,
    SpecStructure,
    StructureNode,
)
from strategist.domain.strategy.reading_plan import OfferedReading
from strategist.tests._support.run_context import lead_run_context

_LABEL = "Transmembrane Domain Count: 7, 7"
_PLAN = OperationalSpec(
    goal=_LABEL,
    criteria=[
        Criterion(
            id="tm",
            text="tm",
            search_name="GenesByTransmembraneDomains",
            search_display_name="Transmembrane Domain Count",
            resolved_params={
                "min_tm": BoundValue(value=StringValue(value="7"), source="card"),
                "max_tm": BoundValue(value=StringValue(value="7"), source="card"),
            },
        )
    ],
    structure=SpecStructure(root=StructureNode(kind="leaf", criterion_id="tm")),
)
_PLAN_TEXT = (
    "The researcher picked this plan, which Explore proposed. Build it as stated, "
    "and change it only where the site disagrees:\n"
    "- tm: GenesByTransmembraneDomains (Transmembrane Domain Count), min_tm=7, max_tm=7\n"
    "- structure: tm"
)


def _offered(prompt: str) -> RunContext[LeadDeps]:
    ctx = lead_run_context(user_prompt=prompt)
    ctx.deps.state.domain.offer_reading(
        OfferedReading(label=_LABEL, plan=_LABEL, gene_count=219, spec=_PLAN)
    )
    return ctx


def test_the_build_message_of_an_offered_plan_pins_that_plan() -> None:
    assert (
        pinned_picked_reading(_offered(f'Build "{_LABEL}".')),
        pinned_picked_reading(_offered("Build something else.")),
    ) == (_PLAN_TEXT, None)


def test_a_reading_picked_on_the_card_pins_that_plan() -> None:
    ctx = _offered("")
    state = ctx.deps.state
    state.pending_approval = PendingApproval(
        phase=READINGS_PHASE, tool_call_id="call_readings", tool_name="consult_user"
    )
    state.user_question_answers = {
        "call_readings": [
            UserQuestionAnswer(
                question_id="q1", prompt="Which reading?", chosen_labels=[_LABEL]
            )
        ]
    }

    assert pinned_picked_reading(ctx) == _PLAN_TEXT
