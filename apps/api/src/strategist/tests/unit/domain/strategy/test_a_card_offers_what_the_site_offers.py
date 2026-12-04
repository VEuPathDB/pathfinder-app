"""A card over a vocabulary slot offers the site's values, and a question about
a requirement no search states offers to drop it or keep it."""

from __future__ import annotations

from strategist.domain.strategy.constraints import (
    Constraint,
    ConstraintKind,
    ConstraintSource,
)
from strategist.domain.strategy.operational_spec import (
    Criterion,
    OpenSlot,
    RequirementLink,
)
from strategist.domain.strategy.question_options import SetValues
from strategist.domain.strategy.questions import (
    SlotQuestion,
)

_REGION = Criterion(
    id="c_sex_region",
    text="Culex quinquefasciatus JHB genes that fall within the sex-determining region",
    search_name="GenesByLocation",
    open_params=[
        OpenSlot(
            criterion_id="c_sex_region",
            param_name="chromosomeOptional",
            param_kind="single-pick-vocabulary",
            options=["1", "2", "3"],
        )
    ],
)


def test_a_card_over_a_vocabulary_slot_offers_every_value_of_the_site() -> None:
    """The vectorbase location card: the site offers chromosomes 1, 2 and 3."""
    asked = SlotQuestion(
        question=(
            "Which genomic location defines the Culex quinquefasciatus JHB "
            "sex-determining region?"
        ),
        criterion_id="c_sex_region",
        param_name="chromosomeOptional",
        options=["1", "Provide start and end coordinates"],
    ).typed(_REGION, noun="gene")

    assert [o.binding for o in asked.options] == [
        SetValues(criterion_id="c_sex_region", params={"chromosomeOptional": value})
        for value in ("1", "2", "3")
    ]


_GPI = Constraint(
    kind=ConstraintKind.COMBINATION,
    requested_value="predicted GPI anchor OR signal peptide",
    label="evidence combination",
    source=ConstraintSource.USER_EXPLICIT,
)


_GPI_STEP = Criterion(
    id="c_gpi",
    text="predicted GPI-anchor genes of Cytauxzoon felis Winnie",
    answers=[RequirementLink(requirement=_GPI.id)],
)


def test_a_question_frame_asks_about_a_criterion_carries_its_id() -> None:
    asked = SlotQuestion(question="Which GPI predictor?", criterion_id="c_gpi")

    assert asked.typed(_GPI_STEP).criterion_id == "c_gpi"


def test_a_question_frame_asks_about_a_requirement_carries_its_id() -> None:
    asked = SlotQuestion(question="Which GPI predictor?", requirements=["R1"])

    assert asked.typed(replaces=[_GPI.id]).requirement_ids == [_GPI.id]
