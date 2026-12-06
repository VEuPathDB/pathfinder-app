from __future__ import annotations

from pydantic_ai import RunContext
from veupathdb.domain.parameters import StringValue
from veupathdb.domain.strategy import CombineOp

from strategist.ai.lead.deps import LeadDeps
from strategist.ai.single.agent import pinned_picked_reading
from strategist.domain.strategy.operational_spec import (
    BoundValue,
    Criterion,
    OperationalSpec,
    SpecStructure,
    StructureNode,
)
from strategist.domain.strategy.reading_plan import OfferedReading, OntoStrategy
from strategist.domain.strategy.session import StrategySession
from strategist.tests._support.run_context import lead_run_context
from strategist.tests.unit.ai.tools._strategy_edit_stubs import leaf, session_with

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


def _onto(operator: CombineOp) -> OntoStrategy:
    return OntoStrategy(operator=operator, root_step_id="taxon", root_revision="r")


def _picked(
    label: str | None,
    *,
    onto: OntoStrategy | None = None,
    session: StrategySession | None = None,
) -> RunContext[LeadDeps]:
    ctx = lead_run_context(
        user_prompt="Build a strategy from this", strategy_session=session
    )
    state = ctx.deps.state
    state.domain.offer_reading(
        OfferedReading(label=_LABEL, plan=_LABEL, gene_count=219, spec=_PLAN, onto=onto)
    )
    state.turn_markers.picked_reading = label
    return ctx


def test_the_reading_a_clicked_row_picked_pins_that_plan() -> None:
    assert (
        pinned_picked_reading(_picked(_LABEL)),
        pinned_picked_reading(_picked("Another plan")),
        pinned_picked_reading(_picked(None)),
    ) == (_PLAN_TEXT, None, None)


def test_a_picked_plan_onto_the_strategy_names_the_root_the_thread_holds() -> None:
    session = session_with(leaf("taxon"), {"taxon": 100})

    pinned = pinned_picked_reading(
        _picked(_LABEL, onto=_onto(CombineOp.INTERSECT), session=session)
    )

    assert pinned is not None
    assert "combine them with the root step taxon by INTERSECT" in pinned
    assert pinned.endswith("- structure: the current strategy INTERSECT tm")


def test_a_picked_plan_onto_a_strategy_the_thread_lost_builds_nothing() -> None:
    pinned = pinned_picked_reading(_picked(_LABEL, onto=_onto(CombineOp.MINUS)))

    assert pinned == (
        "The researcher picked a plan that builds onto the thread's strategy, "
        "and the thread holds no strategy now. Say so, and build nothing."
    )
