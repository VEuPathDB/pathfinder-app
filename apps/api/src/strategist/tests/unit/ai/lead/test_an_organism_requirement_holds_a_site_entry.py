from __future__ import annotations

import pytest
from assistant_core.graph.turn_state import UserQuestionAnswer
from pydantic_ai import ModelRetry

from strategist.ai.lead.deltas import FrameResult
from strategist.ai.lead.frame_requirements import questions_for_the_card
from strategist.ai.lead.held_intent import hold_the_intent
from strategist.ai.lead.intent import IntentClassification, UserIntent
from strategist.ai.lead.lead_consult import apply_option_bindings
from strategist.ai.lead.sub_agent_dispatch import build_the_spec
from strategist.ai.lead.sub_agent_tools import LeadDeps
from strategist.domain.strategy.constraints import (
    Constraint,
    ConstraintKind,
    ConstraintSource,
    OrganismValue,
)
from strategist.domain.strategy.operational_spec import OperationalSpec
from strategist.tests.unit.ai.lead.conftest import lead_deps, pipeline_state

PEST = (
    "Find Anopheles gambiae PEST genes with a predicted signal peptide and 2 to 99 "
    "transmembrane domains."
)
NEOSPORA = "Carry these to their orthologs in Neospora caninum Liverpool."
SPECIES = "I'm investigating stage-specific expression in Plasmodium falciparum."
PF = "Plasmodium falciparum 3D7"


def _organism(quote: str, words: str) -> Constraint:
    return Constraint(
        kind=ConstraintKind.ORGANISM,
        requested_value=words,
        label="organism",
        source=ConstraintSource.USER_EXPLICIT,
        quote=quote,
        value=OrganismValue(organism=words),
    )


def _intent(*constraints: Constraint) -> UserIntent:
    return UserIntent(
        classification=IntentClassification.NEW_STRATEGY,
        inferred_goal="[test] organism",
        explicit_constraints=list(constraints),
    )


def _deps(site_id: str, message: str) -> LeadDeps:
    return lead_deps(pipeline_state(site_id, user_prompt=message))


def _held(deps: LeadDeps) -> list[tuple[str, str | None]]:
    return [
        (c.requested_value, c.organism)
        for c in deps.state.domain.requirements
        if c.kind is ConstraintKind.ORGANISM
    ]


@pytest.mark.usefixtures("recorded_site_organisms")
@pytest.mark.parametrize(
    ("site", "message", "entry"),
    [
        ("vectorbase", PEST, "Anopheles gambiae PEST"),
        ("toxodb", NEOSPORA, "Neospora caninum Liverpool"),
    ],
)
async def test_an_entry_the_reader_chose_holds_that_entry(
    site: str, message: str, entry: str
) -> None:
    deps = _deps(site, message)

    await hold_the_intent(deps, _intent(_organism(entry, entry)), message)

    assert _held(deps) == [(entry, entry)]
    assert deps.state.domain.organism_picks == []


@pytest.mark.usefixtures("recorded_site_organisms")
@pytest.mark.parametrize(
    "words", ["malaria", "3D7", "P. falciparum", "plasmodium  FALCIPARUM 3d7"]
)
async def test_a_name_the_site_does_not_list_is_held_unnamed(words: str) -> None:
    message = f"Which genes of {words} have a signal peptide?"
    deps = _deps("plasmodb", message)

    await hold_the_intent(deps, _intent(_organism(words, words)), message)

    assert (_held(deps), deps.state.domain.organism_picks) == ([(words, None)], [])


@pytest.mark.usefixtures("recorded_site_organisms")
async def test_a_species_of_several_strains_is_asked_on_the_card() -> None:
    deps = _deps("plasmodb", SPECIES)
    words = "Plasmodium falciparum"

    await hold_the_intent(deps, _intent(_organism(words, words)), SPECIES)

    domain = deps.state.domain
    assert _held(deps) == [(words, None)]
    [pick] = domain.organism_picks
    assert (pick.quote, pick.offered, len(pick.named)) == (
        words,
        [
            PF,
            "Plasmodium falciparum 7G8",
            "Plasmodium falciparum 7G8 2019",
            "Plasmodium falciparum CD01",
            "Plasmodium falciparum Dd2",
        ],
        20,
    )
    [question] = questions_for_the_card(deps, FrameResult(), [])
    assert question.question == (
        'Which organism of this site do you mean by "Plasmodium falciparum"?'
    )
    assert [o.label for o in question.options] == domain.organism_picks[0].offered
    assert question.binds_into(OperationalSpec()) is True

    domain.record_questions([question])
    apply_option_bindings(
        deps.state,
        [
            UserQuestionAnswer(
                question_id="q1", prompt=question.question, chosen_labels=[PF]
            )
        ],
        sheets={},
    )

    assert _held(deps) == [(PF, PF)]
    assert questions_for_the_card(deps, FrameResult(), []) == []


@pytest.mark.usefixtures("recorded_site_organisms")
async def test_a_requirement_with_no_organism_value_is_held_untyped() -> None:
    deps = _deps("plasmodb", SPECIES)
    stored = _organism("Plasmodium falciparum", "Plasmodium falciparum").model_copy(
        update={"value": None}
    )

    await hold_the_intent(deps, _intent(stored), SPECIES)

    assert (_held(deps), deps.state.domain.organism_picks) == (
        [("Plasmodium falciparum", None)],
        [],
    )


async def test_an_intent_with_no_requirement_reads_no_organism_list(
    recorded_site_organisms: list[str],
) -> None:
    deps = _deps("vectorbase", PEST)
    intent = _intent()

    held = await hold_the_intent(deps, intent, PEST)

    assert (recorded_site_organisms, held) == ([], intent)


@pytest.mark.usefixtures("recorded_site_organisms")
async def test_no_build_runs_while_the_card_asks_the_organism() -> None:
    deps = _deps("plasmodb", SPECIES)
    words = "Plasmodium falciparum"
    await hold_the_intent(deps, _intent(_organism(words, words)), SPECIES)

    with pytest.raises(ModelRetry) as refused:
        await build_the_spec(deps, call_id="call_build")

    assert refused.value.message == (
        "The strategy cannot be built until the researcher names the organism "
        'of "Plasmodium falciparum". Ask the card\'s question; do NOT re-frame.'
    )
