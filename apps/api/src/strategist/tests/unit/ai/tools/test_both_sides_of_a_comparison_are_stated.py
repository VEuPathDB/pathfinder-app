from __future__ import annotations

from collections.abc import Sequence

import pytest
from veupathdb.domain.parameters import MultiPickValue, VocabOption

from strategist.ai.agents.state import AgentToolState
from strategist.domain.strategy.operational_spec import BoundValue, Criterion
from strategist.domain.strategy.value_choice import with_choice
from strategist.domain.strategy.value_source import stated_source

_ORGANISM = "organism"
_PF3D7 = "Plasmodium falciparum 3D7"
_PVP01 = "Plasmodium vivax P01"
_ORGANISMS = [
    VocabOption(value=name, display=name)
    for name in (_PF3D7, _PVP01, "Plasmodium knowlesi strain H")
]
_COMPARE = f"Compare {_PF3D7} versus {_PVP01} kinases."
_EXCLUDED = f"Kinases of {_PF3D7}, {_PVP01} excluded."
_EITHER = f"{_PF3D7} or {_PVP01}"
_WHICHEVER = f"Kinases of {_EITHER}, whichever."


def _side(
    criterion_id: str,
    search_name: str,
    organism: str,
    message: str,
    offered: Sequence[str] = (),
) -> Criterion:
    held = BoundValue(value=MultiPickValue(values=[organism]), source="default")
    stated = held.sourced(stated_source(organism))
    return Criterion(
        id=criterion_id,
        text=f"{organism} kinases",
        search_name=search_name,
        resolved_params={
            _ORGANISM: with_choice(
                stated, _ORGANISMS, [message], offered, "the model's reason"
            )
        },
    )


def _sources(state: AgentToolState) -> dict[str, tuple[str, str]]:
    return {
        c.id: (c.resolved_params[_ORGANISM].source, c.resolved_params[_ORGANISM].basis)
        for c in state.operational_spec_draft.criteria
    }


@pytest.mark.parametrize(
    ("message", "offered"),
    [(_COMPARE, []), (_EXCLUDED, []), (_WHICHEVER, [_EITHER])],
)
@pytest.mark.parametrize("pv_first", [False, True])
def test_both_sides_bound_on_two_searches_are_stated_in_either_order(
    message: str, offered: list[str], pv_first: bool
) -> None:
    sides = [
        _side("c_pf", "GenesByTaxon", _PF3D7, message, offered),
        _side("c_pv", "GenesByMolecularWeight", _PVP01, message, offered),
    ]
    state = AgentToolState()

    for side in reversed(sides) if pv_first else sides:
        state.frame_set_criterion(side)

    assert _sources(state) == {
        "c_pf": ("stated", _PF3D7),
        "c_pv": ("stated", _PVP01),
    }


def test_an_alternative_is_chosen_again_once_the_other_is_dropped() -> None:
    state = AgentToolState()
    for criterion_id, search_name, organism in (
        ("c_pf", "GenesByTaxon", _PF3D7),
        ("c_pv", "GenesByMolecularWeight", _PVP01),
    ):
        state.frame_set_criterion(
            _side(criterion_id, search_name, organism, _WHICHEVER, [_EITHER])
        )

    state.frame_drop_criterion("c_pv", "the request compares one organism")

    assert _sources(state) == {"c_pf": ("chosen", "the model's reason")}


_SPECIES = "excluded_species"
_HUMAN_TOO = (
    f"{_PF3D7} or {_PVP01} kinases with no ortholog in Homo sapiens, either one."
)
_EITHER_ONE = f"{_PF3D7} or {_PVP01} kinases with no ortholog in Homo sapiens"


def _excluded_human() -> Criterion:
    species = [
        VocabOption(value="pfal", display="Plasmodium falciparum"),
        VocabOption(value="hsap", display="Homo sapiens"),
    ]
    held = BoundValue(value=MultiPickValue(values=["hsap"]), source="default")
    stated = held.sourced(stated_source("Homo sapiens"))
    return Criterion(
        id="c_profile",
        text="no human ortholog",
        search_name="GenesByOrthologPattern",
        resolved_params={
            _SPECIES: with_choice(
                stated, species, [_HUMAN_TOO], [_EITHER_ONE], "the model's reason"
            )
        },
    )


@pytest.mark.parametrize("profile_first", [False, True])
def test_a_judgement_does_not_depend_on_the_order_of_the_criteria(
    profile_first: bool,
) -> None:
    sides = [
        _side("c_pf", "GenesByTaxon", _PF3D7, _HUMAN_TOO, [_EITHER_ONE]),
        _excluded_human(),
    ]
    state = AgentToolState()

    for side in reversed(sides) if profile_first else sides:
        state.frame_set_criterion(side)

    judged = {
        c.id: next(iter(c.resolved_params.values())).source
        for c in state.operational_spec_draft.criteria
    }
    assert judged == {"c_pf": "chosen", "c_profile": "stated"}
