"""An asked organism is met when a step that links it runs only on organisms its words name."""

from __future__ import annotations

from veupathdb.domain.parameters import MultiPickValue

from strategist.ai.graph.state import StrategyDomainState
from strategist.domain.strategy.constraints import (
    Constraint,
    ConstraintKind,
    ConstraintSource,
)
from strategist.domain.strategy.operational_spec import (
    BoundValue,
    Criterion,
    OperationalSpec,
    RequirementLink,
)
from strategist.domain.strategy.organism_picks import OrganismPick, organism_questions

_WORDS = "Culicidae"
_PEST = "Anopheles gambiae PEST"
_CULEX = "Culex quinquefasciatus Johannesburg"
_TSETSE = "Glossina morsitans Yale"
_EXPERIMENT = (
    "GenesByMicroarrayDirectagamPEST_microarrayExpression_E-MTAB-1621"
    "_Bloodfed_vs_Sugarfed_RSRC"
)


def _requirement() -> Constraint:
    return Constraint(
        kind=ConstraintKind.ORGANISM,
        requested_value=_WORDS,
        label=_WORDS,
        source=ConstraintSource.USER_EXPLICIT,
        quote=_WORDS,
    )


def _pick() -> OrganismPick:
    return OrganismPick(quote=_WORDS, offered=[_PEST, _CULEX], named=[_PEST, _CULEX])


def _experiment(requirement: Constraint, *organisms: str) -> Criterion:
    return Criterion(
        id="c_blood_meal",
        text="higher after a blood meal",
        search_name=_EXPERIMENT,
        answers=[RequirementLink(requirement=requirement.id, param="profileset")],
        dataset_organisms=list(organisms),
    )


def test_a_linked_experiment_on_a_named_organism_meets_the_requirement() -> None:
    requirement = _requirement()

    asked = organism_questions(
        [requirement], [_pick()], [_experiment(requirement, _PEST)]
    )

    assert asked == []


def test_a_linked_experiment_outside_the_named_organisms_is_asked() -> None:
    requirement = _requirement()

    [question] = organism_questions(
        [requirement], [_pick()], [_experiment(requirement, _TSETSE)]
    )

    assert [o.label for o in question.options] == [_PEST, _CULEX]


def test_an_unlinked_experiment_on_a_named_organism_is_asked() -> None:
    requirement = _requirement()
    unlinked = _experiment(requirement, _PEST).model_copy(update={"answers": []})

    asked = organism_questions([requirement], [_pick()], [unlinked])

    assert len(asked) == 1


def test_a_linked_organism_pick_under_the_named_organisms_meets_it() -> None:
    requirement = _requirement()
    picked = Criterion(
        id="c_kinase",
        text="kinases",
        search_name="GenesByInterproDomain",
        organism_param="organism",
        answers=[RequirementLink(requirement=requirement.id, param="organism")],
        resolved_params={
            "organism": BoundValue(
                value=MultiPickValue(values=[_PEST, _CULEX]), source="stated"
            )
        },
    )

    assert organism_questions([requirement], [_pick()], [picked]) == []


def _domain(*organisms: str) -> StrategyDomainState:
    requirement = _requirement()
    return StrategyDomainState(
        requirements=[requirement],
        organism_picks=[_pick()],
        operational_spec=OperationalSpec(
            criteria=[_experiment(requirement, *organisms)]
        ),
    )


def test_only_an_unmet_organism_is_asked_of_the_build() -> None:
    assert (_domain(_PEST).organisms_asked(), _domain(_TSETSE).organisms_asked()) == (
        [],
        [_WORDS],
    )
