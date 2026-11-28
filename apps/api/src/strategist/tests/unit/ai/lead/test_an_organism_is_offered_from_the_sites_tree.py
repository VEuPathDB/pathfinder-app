"""An organism the words leave open is offered from the organisms the site's tree places under them."""

from __future__ import annotations

import pytest

from strategist.ai.lead.held_intent import hold_the_intent
from strategist.ai.lead.intent import IntentClassification, UserIntent
from strategist.domain.strategy.constraints import (
    Constraint,
    ConstraintKind,
    ConstraintSource,
    OrganismValue,
)
from strategist.domain.strategy.organism_picks import OrganismPick
from strategist.tests.unit.ai.lead.conftest import lead_deps, pipeline_state

BLOOD_MEAL = "Which genes are upregulated in female mosquitoes after a blood meal?"
CULICIDAE = "Which Culicidae genes are upregulated after a blood meal?"
GENUS = "Which Culex genes are upregulated after a blood meal?"


def _organism(quote: str, words: str) -> Constraint:
    return Constraint(
        kind=ConstraintKind.ORGANISM,
        requested_value=quote,
        label=quote,
        source=ConstraintSource.USER_EXPLICIT,
        quote=quote,
        value=OrganismValue(organism=words),
    )


async def _picks(message: str, quote: str, words: str) -> list[OrganismPick]:
    deps = lead_deps(pipeline_state("vectorbase", user_prompt=message))
    intent = UserIntent(
        classification=IntentClassification.NEW_STRATEGY,
        inferred_goal="[test] organism",
        explicit_constraints=[_organism(quote, words)],
    )
    await hold_the_intent(deps, intent, message)
    [held] = deps.state.domain.requirements
    assert held.organism is None
    return deps.state.domain.organism_picks


@pytest.mark.usefixtures("recorded_site_organisms")
async def test_words_that_name_no_organism_of_the_site_are_not_asked() -> None:
    picks = await _picks(BLOOD_MEAL, "female mosquitoes", "mosquitoes")

    assert picks == []


@pytest.mark.usefixtures("recorded_site_organisms")
async def test_a_family_of_the_tree_is_offered_the_organisms_under_it() -> None:
    [pick] = await _picks(CULICIDAE, "Culicidae", "Culicidae")

    assert (pick.offered, len(pick.named)) == (
        [
            "Aedes aegypti LVP_AGWG",
            "Aedes albopictus C6/36 cell line",
            "Aedes albopictus Foshan",
            "Aedes albopictus Foshan FPA",
            "Aedes albopictus Foshan FPA2023",
        ],
        55,
    )
    assert "Glossina morsitans Yale" not in pick.named


@pytest.mark.usefixtures("recorded_site_organisms")
async def test_a_genus_is_offered_its_own_organisms() -> None:
    [pick] = await _picks(GENUS, "Culex", "Culex")

    assert pick.named == [
        "Culex pipiens pallens TS",
        "Culex quinquefasciatus JHB 2020",
        "Culex quinquefasciatus Johannesburg",
    ]


@pytest.mark.usefixtures("recorded_site_organisms")
async def test_a_family_the_reader_chose_is_held_by_its_name() -> None:
    deps = lead_deps(pipeline_state("vectorbase", user_prompt=BLOOD_MEAL))
    intent = UserIntent(
        classification=IntentClassification.NEW_STRATEGY,
        inferred_goal="[test] organism",
        explicit_constraints=[_organism("female mosquitoes", "Culicidae")],
    )

    await hold_the_intent(deps, intent, BLOOD_MEAL)

    [held] = deps.state.domain.requirements
    [pick] = deps.state.domain.organism_picks
    assert (held.requested_value, held.organism, pick.quote, len(pick.named)) == (
        "Culicidae",
        None,
        "female mosquitoes",
        55,
    )
