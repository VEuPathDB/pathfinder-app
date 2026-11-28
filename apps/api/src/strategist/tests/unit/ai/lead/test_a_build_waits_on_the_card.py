"""A plan whose card holds a question that binds is not built until the researcher answers."""

from __future__ import annotations

import pytest
from pydantic_ai import ModelRetry
from veupathdb.domain.parameters import StringValue

from strategist.ai.graph._lead_delta import _open_questions
from strategist.ai.graph.state import StrategyDomainState
from strategist.ai.lead.derive import derive_ledger
from strategist.ai.lead.lead_pins import pinned_operational_spec
from strategist.ai.lead.sub_agent_dispatch import build_strategy
from strategist.ai.lead.sub_agent_tools import LeadDeps
from strategist.ai.lead.turn_contract import LeadResponse
from strategist.domain.strategy.constraints import (
    Constraint,
    ConstraintKind,
    ConstraintSource,
)
from strategist.domain.strategy.operational_spec import (
    BoundValue,
    Criterion,
    OperationalSpec,
    SpecStructure,
    StructureNode,
)
from strategist.domain.strategy.organism_picks import OrganismPick
from strategist.domain.strategy.question_options import (
    SaveComputedGroups,
    TypedOption,
)
from strategist.domain.strategy.questions import (
    AskedQuestion,
    OpenQuestion,
    with_withdrawals,
)
from strategist.tests._support.run_context import run_context_for
from strategist.tests.unit.ai.lead.conftest import lead_deps, pipeline_state

_DROP = (
    "No search on this site states 'predicted GPI anchor'. Drop it from the request?"
)
_SAVE = "Save these 2 groups as a step?"
_ASKED = "Which comparator group do you mean?"
_FELIS = "Cytauxzoon felis"


def _signal_peptide() -> OperationalSpec:
    return OperationalSpec(
        goal="Cytauxzoon felis genes with a GPI anchor or a signal peptide",
        criteria=[
            Criterion(
                id="c_signal_peptide",
                text="predicted signal peptide",
                search_name="GenesWithSignalPeptide",
                resolved_params={
                    "organism": BoundValue(
                        value=StringValue(value="Cytauxzoon felis strain Winnie"),
                        source="chosen",
                    )
                },
                result_count=288,
            )
        ],
        structure=SpecStructure(
            root=StructureNode(kind="leaf", criterion_id="c_signal_peptide")
        ),
    )


def _domain(*questions: OpenQuestion) -> StrategyDomainState:
    return StrategyDomainState(
        operational_spec=_signal_peptide(), open_questions=list(questions)
    )


def _deps(domain: StrategyDomainState) -> LeadDeps:
    return lead_deps(pipeline_state("piroplasmadb", domain=domain))


def _drop_question() -> OpenQuestion:
    gpi = Constraint(
        kind=ConstraintKind.PROPERTY,
        requested_value="predicted GPI anchor",
        label="GPI anchor",
    )
    [question] = with_withdrawals([], [gpi], criteria=[])
    return question


def _save_offer() -> OpenQuestion:
    return OpenQuestion(
        question=_SAVE,
        options=[
            TypedOption(
                id=label,
                label=label,
                binding=SaveComputedGroups(handle="cmp:1", save=save),
            )
            for label, save in (("Save them as a step", True), ("Keep", False))
        ],
    )


def _organism_asked() -> StrategyDomainState:
    domain = _domain()
    domain.requirements = [
        Constraint(
            kind=ConstraintKind.ORGANISM,
            requested_value=_FELIS,
            label="organism",
            source=ConstraintSource.USER_EXPLICIT,
            quote=_FELIS,
        )
    ]
    domain.hold_organism_picks(
        [OrganismPick(quote=_FELIS, offered=["C. felis Winnie", "C. felis other"])]
    )
    return domain


def test_a_plan_with_an_unanswered_card_is_not_ready() -> None:
    domain = _domain(_drop_question())

    spec = domain.operational_spec
    assert spec is not None
    assert (spec.ready_to_build, domain.build_blocker() is None) == (True, False)


def test_a_plan_with_no_open_question_is_ready() -> None:
    assert (_domain().build_blocker(), _domain().waits_on_the_researcher()) == (
        None,
        False,
    )


def test_a_save_offer_does_not_hold_the_build() -> None:
    assert [_domain(_save_offer()).build_blocker()] == [None]


def test_the_pin_shows_what_the_build_waits_on() -> None:
    pin = pinned_operational_spec(run_context_for(_deps(_domain(_drop_question()))))

    assert pin is not None
    assert "- ready_to_build: False" in pin
    assert f"- build waits on: the card's answer to: {_DROP}" in pin


def test_the_ledger_says_the_card_needs_the_researcher() -> None:
    deps = _deps(_domain(_drop_question()))

    frame = derive_ledger(deps.state, None).frame

    assert (frame.open_slot_count, frame.needs_user, frame.ready_to_build) == (
        0,
        True,
        False,
    )


async def test_the_build_names_each_question_it_waits_on_and_its_options() -> None:
    deps = _deps(_domain(_drop_question(), _save_offer()))

    with pytest.raises(ModelRetry) as refused:
        await build_strategy(run_context_for(deps))

    said = str(refused.value)
    assert (_DROP in said, _SAVE in said, "frame_problem" in said) == (
        True,
        False,
        False,
    )
    assert "(options: Drop predicted GPI anchor | Keep predicted GPI anchor)" in said
    assert deps.state.domain.last_build_outcome is None


def test_an_organism_the_reader_asked_holds_the_pin() -> None:
    pin = pinned_operational_spec(run_context_for(_deps(_organism_asked())))

    assert pin is not None
    assert "- ready_to_build: False" in pin
    assert f'- build waits on: the researcher naming the organism of "{_FELIS}"' in pin


async def test_an_organism_the_reader_asked_holds_the_build() -> None:
    deps = _deps(_organism_asked())

    with pytest.raises(ModelRetry, match=f'names the organism of "{_FELIS}"'):
        await build_strategy(run_context_for(deps))


def test_a_complete_reply_keeps_only_the_questions_the_build_waits_on() -> None:
    domain = _domain(_drop_question(), _save_offer())

    kept = _open_questions(domain, LeadResponse(prose="Done.", next_state="complete"))

    assert [q.question for q in kept] == [_DROP]


def test_the_leads_copy_of_a_pass_question_still_holds_the_build() -> None:
    domain = _domain()
    domain.record_the_pass_questions([OpenQuestion(question=_ASKED)])
    reply = LeadResponse(
        prose="Which group?",
        asked_questions=[
            AskedQuestion(
                question=_ASKED,
                dimension=ConstraintKind.COMPARATOR,
                recommended_value="gametocyte",
            )
        ],
    )

    [kept] = _open_questions(domain, reply)

    assert (
        kept.dimension,
        kept.asked_by_a_pass,
        kept.binds_into(_signal_peptide()),
    ) == (
        ConstraintKind.COMPARATOR,
        True,
        True,
    )
