"""A build waits on a question only when its answer changes what the build writes."""

from __future__ import annotations

from veupathdb.domain.parameters import StringValue
from veupathdb.domain.strategy import CombineOp

from strategist.domain.eda_cut import ClassCount, cut_question
from strategist.domain.strategy.build_blocker import (
    BuildBlocker,
    CardWaits,
    OrganismAsked,
    SpecNotReady,
    build_blocker,
)
from strategist.domain.strategy.constraints import (
    Constraint,
    ConstraintKind,
    ConstraintSource,
)
from strategist.domain.strategy.operational_spec import (
    BoundValue,
    Criterion,
    OpenSlot,
    OperationalSpec,
    SpecStructure,
    StructureNode,
)
from strategist.domain.strategy.organism_picks import OrganismPick, organism_questions
from strategist.domain.strategy.question_options import (
    SaveComputedGroups,
    SetOperator,
    SetValues,
    TypedOption,
)
from strategist.domain.strategy.questions import (
    AskedQuestion,
    OpenQuestion,
    with_withdrawals,
)

_SPECIES = "Plasmodium falciparum"


def _spec() -> OperationalSpec:
    return OperationalSpec(
        goal="kinases expressed in gametocytes",
        criteria=[
            Criterion(
                id="c_kinase",
                text="kinases",
                search_name="GenesByInterproDomain",
                resolved_params={
                    "organism": BoundValue(
                        value=StringValue(value="Plasmodium falciparum 3D7"),
                        source="stated",
                    )
                },
            ),
            Criterion(id="c_cut", text="high in gametocytes", needs_analysis_on="DS_1"),
        ],
        structure=SpecStructure(
            root=StructureNode(kind="leaf", criterion_id="c_kinase")
        ),
    )


def _sets(criterion_id: str) -> OpenQuestion:
    return OpenQuestion(
        question=f"Which value on {criterion_id}?",
        options=[
            TypedOption(
                id=value,
                label=value,
                binding=SetValues(criterion_id=criterion_id, params={"p": value}),
            )
            for value in ("a", "b")
        ],
    )


def _requirement() -> Constraint:
    return Constraint(
        kind=ConstraintKind.ORGANISM,
        requested_value=_SPECIES,
        label="organism",
        source=ConstraintSource.USER_EXPLICIT,
        quote=_SPECIES,
    )


def _waits(blocker: BuildBlocker | None) -> bool | None:
    return None if blocker is None else blocker.waits_on_the_researcher


def test_a_value_on_a_built_criterion_binds() -> None:
    assert _sets("c_kinase").binds_into(_spec()) is True


def test_a_value_on_a_criterion_waiting_for_its_analysis_binds_nothing() -> None:
    assert _sets("c_cut").binds_into(_spec()) is False


def test_a_drop_offer_binds() -> None:
    gpi = Constraint(
        kind=ConstraintKind.PROPERTY, requested_value="GPI anchor", label="GPI"
    )
    [question] = with_withdrawals([], [gpi], criteria=[])

    assert question.binds_into(_spec()) is True


def test_an_organism_question_binds() -> None:
    [question] = organism_questions(
        [_requirement()],
        [
            OrganismPick(
                quote=_SPECIES, offered=["P. falciparum 3D7", "P. falciparum IT"]
            )
        ],
        [],
    )

    assert question.binds_into(_spec()) is True


def test_an_operator_question_binds() -> None:
    question = OpenQuestion(
        question="Which should it find?",
        options=[
            TypedOption(
                id=op.value,
                label=op.value,
                binding=SetOperator(criteria=["c_kinase", "c_cut"], operator=op),
            )
            for op in (CombineOp.INTERSECT, CombineOp.UNION)
        ],
    )

    assert question.binds_into(_spec()) is True


def test_a_save_offer_binds_nothing() -> None:
    question = OpenQuestion(
        question="Save these 2 groups as a step?",
        options=[
            TypedOption(
                id=label,
                label=label,
                binding=SaveComputedGroups(handle="cmp:1", save=save),
            )
            for label, save in (("Save", True), ("Keep the counts only", False))
        ],
    )

    assert question.binds_into(_spec()) is False


def test_an_eda_cut_card_binds_nothing() -> None:
    question = cut_question(
        "stage",
        "participants",
        [],
        [
            ClassCount(
                entity_id="e",
                variable_id="v",
                variable_name="stage",
                value=value,
                count=count,
            )
            for value, count in (("gametocyte", 12), ("schizont", 30))
        ],
    )

    assert (len(question.options), question.binds_into(_spec())) == (2, False)


def test_a_prose_question_binds_nothing() -> None:
    asked = AskedQuestion(question="Which life stage do you mean?").typed()

    assert asked.binds_into(_spec()) is False


def test_an_optionless_question_on_a_built_criterion_binds() -> None:
    question = OpenQuestion(question="Which domain?", criterion_id="c_kinase")

    assert question.binds_into(_spec()) is True


def test_a_ready_plan_is_held_back_only_by_the_questions_that_bind() -> None:
    prose = AskedQuestion(question="Which life stage do you mean?").typed()
    binding = _sets("c_kinase")

    assert build_blocker(_spec(), [prose], []) is None
    assert build_blocker(_spec(), [prose, binding], []) == CardWaits(
        questions=[binding]
    )


def test_an_organism_the_reader_asked_holds_the_build() -> None:
    assert build_blocker(_spec(), [_sets("c_kinase")], [_SPECIES]) == OrganismAsked(
        quotes=[_SPECIES], questions=[_sets("c_kinase")]
    )


def test_an_asked_organism_holds_its_question_and_every_binding_one() -> None:
    [organism] = organism_questions(
        [_requirement()], [OrganismPick(quote=_SPECIES, offered=[])], []
    )
    prose = AskedQuestion(question="Which life stage do you mean?").typed()
    binding = _sets("c_kinase")

    blocker = build_blocker(_spec(), [prose, binding, organism], [_SPECIES])

    assert (blocker is not None and blocker.asked) == [
        binding.question,
        organism.question,
    ]


def test_an_open_slot_holds_the_build_on_the_researcher() -> None:
    spec = _spec()
    spec.criteria[0].open_params = [OpenSlot(criterion_id="c_kinase", param_name="x")]

    blocker = build_blocker(spec, [], [])

    assert (blocker, _waits(blocker)) == (SpecNotReady(spec=spec), True)


def test_an_unframed_plan_holds_the_build_on_no_one() -> None:
    blocker = build_blocker(None, [], [])

    assert (blocker, _waits(blocker)) == (SpecNotReady(), False)


def test_an_asked_organism_holds_the_questions_a_card_would_hold() -> None:
    stale = AskedQuestion(
        question="Which strain did you mean?", dimension=ConstraintKind.ORGANISM
    ).typed()
    binding = _sets("c_kinase")

    asked = build_blocker(_spec(), [binding, stale], [_SPECIES])
    carded = build_blocker(_spec(), [binding, stale], [])

    assert (asked is not None and asked.asked, carded is not None and carded.asked) == (
        [binding.question],
        [binding.question],
    )


def test_a_plan_a_pass_left_unfinished_is_not_built() -> None:
    spec = _spec().model_copy(update={"unfinished": True})

    blocker = build_blocker(spec, [], [])

    assert (blocker, _waits(blocker), blocker is not None and blocker.render()) == (
        SpecNotReady(spec=spec),
        False,
        "a framing pass that finishes the plan",
    )
