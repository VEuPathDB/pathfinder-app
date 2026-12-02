"""A criterion link names the requirement that took the place of the one it named."""

from __future__ import annotations

from strategist.domain.strategy.constraints import (
    Constraint,
    ConstraintKind,
    ConstraintSource,
    ReplacedLifecycle,
    WithdrawnLifecycle,
)
from strategist.domain.strategy.operational_spec import (
    Criterion,
    OperationalSpec,
    RequirementLink,
)
from strategist.domain.strategy.requirement_lifecycle import (
    RetiredRequirement,
    followed_links,
    relinked,
)


def _stated(kind: ConstraintKind, value: str) -> Constraint:
    return Constraint(
        kind=kind,
        requested_value=value,
        label=kind.value,
        source=ConstraintSource.USER_EXPLICIT,
        quote=value,
    )


_MOUSE = _stated(ConstraintKind.ORGANISM, "Mus musculus C57BL/6J")
_CHR17 = _stated(ConstraintKind.UNTYPED, "chromosome 17")
_CHR19 = _stated(ConstraintKind.UNTYPED, "chromosome 19")
_MHC = _stated(ConstraintKind.UNTYPED, "MHC class I protein complex")
_LOCATION = Criterion(
    id="c_chr17",
    text="Mus musculus C57BL/6J genes on chromosome 17",
    search_name="GenesByLocation",
    answers=[
        RequirementLink(requirement=_CHR17.id, param="chromosomeOptional"),
        RequirementLink(requirement=_MOUSE.id, param="organismSinglePick"),
    ],
)
_GO = Criterion(
    id="c_go",
    text="genes with the GO term MHC class I protein complex",
    search_name="GenesByGoTerm",
    answers=[RequirementLink(requirement=_MHC.id, param="GoTerms")],
)
_SPEC = OperationalSpec(criteria=[_LOCATION, _GO])


def _replaced(old: Constraint, new: Constraint) -> RetiredRequirement:
    return RetiredRequirement(constraint=old, lifecycle=ReplacedLifecycle(by=new.id))


def _withdrawn(old: Constraint) -> RetiredRequirement:
    return RetiredRequirement(
        constraint=old, lifecycle=WithdrawnLifecycle(turn_id="m2")
    )


def test_a_link_follows_the_requirement_that_replaced_it() -> None:
    moved = followed_links([], [_replaced(_CHR17, _CHR19)], [_MOUSE, _CHR19, _MHC])

    assert relinked(_SPEC, moved).criteria[0].answers == [
        RequirementLink(requirement=_CHR19.id, param="chromosomeOptional"),
        RequirementLink(requirement=_MOUSE.id, param="organismSinglePick"),
    ]


def test_a_withdrawn_requirement_keeps_its_links() -> None:
    moved = followed_links([], [_withdrawn(_CHR17)], [_MOUSE, _MHC])

    assert relinked(_SPEC, moved) == _SPEC


def test_a_criterion_that_links_neither_is_unchanged() -> None:
    moved = followed_links([], [_replaced(_CHR17, _CHR19)], [_MOUSE, _CHR19, _MHC])

    assert relinked(_SPEC, moved).criteria[1] is _GO


def test_a_replacement_recorded_before_moves_no_link_again() -> None:
    held = [_replaced(_CHR17, _CHR19)]

    assert followed_links(held, held, [_MOUSE, _CHR19, _MHC]) == {}


def test_a_restored_requirement_takes_back_the_links_of_its_replacement() -> None:
    moved = followed_links([_replaced(_CHR17, _CHR19)], [], [_MOUSE, _CHR17, _MHC])

    assert moved == {_CHR19.id: _CHR17.id}


def test_a_chain_of_replacements_reaches_the_last() -> None:
    chr1 = _stated(ConstraintKind.UNTYPED, "chromosome 1")

    moved = followed_links(
        [], [_replaced(_CHR17, _CHR19), _replaced(_CHR19, chr1)], [_MOUSE, chr1]
    )

    assert moved == {_CHR17.id: chr1.id, _CHR19.id: chr1.id}


def test_two_links_that_meet_on_one_requirement_are_held_once() -> None:
    both = Criterion(
        id="c_both",
        text="genes on chromosome 17 or 19",
        answers=[
            RequirementLink(requirement=_CHR17.id, param="chromosomeOptional"),
            RequirementLink(requirement=_CHR19.id, param="chromosomeOptional"),
        ],
    )

    spec = relinked(OperationalSpec(criteria=[both]), {_CHR17.id: _CHR19.id})

    assert spec.criteria[0].answers == [
        RequirementLink(requirement=_CHR19.id, param="chromosomeOptional")
    ]
