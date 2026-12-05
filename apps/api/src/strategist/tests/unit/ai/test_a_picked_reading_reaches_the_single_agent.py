from __future__ import annotations

from pydantic_ai import RunContext
from veupathdb.domain.parameters import StringValue

from strategist.ai.lead.deps import LeadDeps
from strategist.ai.single.agent import pinned_picked_reading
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


def _picked(label: str | None) -> RunContext[LeadDeps]:
    ctx = lead_run_context(user_prompt="Build a strategy from this")
    state = ctx.deps.state
    state.domain.offer_reading(
        OfferedReading(label=_LABEL, plan=_LABEL, gene_count=219, spec=_PLAN)
    )
    state.turn_markers.picked_reading = label
    return ctx


def test_the_reading_a_clicked_row_picked_pins_that_plan() -> None:
    assert (
        pinned_picked_reading(_picked(_LABEL)),
        pinned_picked_reading(_picked("Another plan")),
        pinned_picked_reading(_picked(None)),
    ) == (_PLAN_TEXT, None, None)
