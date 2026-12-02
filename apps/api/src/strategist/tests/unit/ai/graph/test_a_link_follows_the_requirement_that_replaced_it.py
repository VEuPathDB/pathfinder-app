"""The thread's framed spec links the requirement that replaced the one a
criterion answered, and a declined message takes the links back."""

from __future__ import annotations

from uuid import uuid4

from strategist.ai.graph.plan_state import PlanState
from strategist.ai.graph.turn_records import TurnMarkers
from strategist.ai.lead.intent import IntentClassification, UserIntent
from strategist.domain.strategy.constraints import (
    Constraint,
    ConstraintKind,
    ConstraintSource,
)
from strategist.domain.strategy.operational_spec import (
    Criterion,
    OperationalSpec,
    RequirementLink,
)


def _stated(kind: ConstraintKind, value: str) -> Constraint:
    return Constraint(
        kind=kind,
        requested_value=value,
        label=value,
        source=ConstraintSource.USER_EXPLICIT,
        quote=value,
    )


_MOUSE = _stated(ConstraintKind.ORGANISM, "Mus musculus C57BL/6J")
_CHR17 = _stated(ConstraintKind.COUNT, "chromosome 17")
_CHR19 = _stated(ConstraintKind.COUNT, "chromosome 19")
_SPEC = OperationalSpec(
    criteria=[
        Criterion(
            id="c_chr17",
            text="Mus musculus C57BL/6J genes on chromosome 17",
            search_name="GenesByLocation",
            answers=[
                RequirementLink(requirement=_CHR17.id, param="chromosomeOptional"),
                RequirementLink(requirement=_MOUSE.id, param="organismSinglePick"),
            ],
        )
    ]
)


def _edited_to_chromosome_19() -> PlanState:
    state = PlanState(
        turn_markers=TurnMarkers(message_id=uuid4()),
        requirements=[_MOUSE, _CHR17],
        operational_spec=_SPEC,
        answered_spec=_SPEC,
    )
    state.record(
        UserIntent(
            classification=IntentClassification.EDIT_STRATEGY,
            inferred_goal="g",
            explicit_constraints=[_CHR19],
            withdrawn_ids=[_CHR17.id],
        ),
        ["Change the chromosome to 19. How does the count change?"],
    )
    return state


def _links(spec: OperationalSpec | None) -> list[tuple[str, str | None]]:
    assert spec is not None
    return [(link.requirement, link.param) for link in spec.criteria[0].answers]


def test_a_link_follows_the_requirement_that_replaced_it() -> None:
    state = _edited_to_chromosome_19()

    assert _links(state.operational_spec) == [
        (_CHR19.id, "chromosomeOptional"),
        (_MOUSE.id, "organismSinglePick"),
    ]


def test_the_answered_spec_keeps_what_the_strategy_answered() -> None:
    state = _edited_to_chromosome_19()

    assert state.answered_spec == _SPEC


def test_a_declined_message_takes_its_links_back() -> None:
    state = _edited_to_chromosome_19()

    state.withdraw_this_messages_requirements()

    assert (state.requirements, _links(state.operational_spec)) == (
        [_MOUSE, _CHR17],
        [(_CHR17.id, "chromosomeOptional"), (_MOUSE.id, "organismSinglePick")],
    )


def _relinked_to(requirement: Constraint) -> OperationalSpec:
    [criterion] = _SPEC.criteria
    return _SPEC.model_copy(
        update={
            "criteria": [
                criterion.model_copy(
                    update={
                        "answers": [
                            RequirementLink(
                                requirement=requirement.id, param="chromosomeOptional"
                            ),
                            RequirementLink(
                                requirement=_MOUSE.id, param="organismSinglePick"
                            ),
                        ]
                    }
                )
            ]
        }
    )


def _both_chromosomes_held() -> PlanState:
    return PlanState(
        turn_markers=TurnMarkers(message_id=uuid4()),
        requirements=[_MOUSE, _CHR17, _CHR19],
        operational_spec=_relinked_to(_CHR19),
        answered_spec=_SPEC,
    )


def test_a_requirement_whose_link_moved_to_another_is_replaced_by_it() -> None:
    state = _both_chromosomes_held()

    state.retire_moved_links(_SPEC, state.operational_spec)

    assert (
        state.requirements,
        [(r.constraint.id, r.replacement()) for r in state.retired_requirements],
    ) == ([_MOUSE, _CHR19], [(_CHR17.id, _CHR19.id)])


def test_a_requirement_another_criterion_still_links_is_kept() -> None:
    state = _both_chromosomes_held()
    kept = state.operational_spec
    assert kept is not None
    still = kept.model_copy(
        update={
            "criteria": [
                *kept.criteria,
                Criterion(
                    id="c_chr17_again",
                    text="genes on chromosome 17",
                    search_name="GenesByLocation",
                    answers=[
                        RequirementLink(
                            requirement=_CHR17.id, param="chromosomeOptional"
                        )
                    ],
                ),
            ]
        }
    )

    state.retire_moved_links(_SPEC, still)

    assert (state.requirements, state.retired_requirements) == (
        [_MOUSE, _CHR17, _CHR19],
        [],
    )
