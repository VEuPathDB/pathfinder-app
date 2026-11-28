from __future__ import annotations

from veupathdb.domain.parameters import MultiPickValue, NumberValue, StringValue

from strategist.domain.strategy.constraints import (
    Constraint,
    ConstraintKind,
    ConstraintSource,
    FoldChangeValue,
    OrganismValue,
    PropertyValue,
    RequirementValue,
    TextValue,
)
from strategist.domain.strategy.operational_spec import (
    BoundValue,
    Criterion,
    RequirementLink,
)
from strategist.domain.strategy.stated_source import StatedSource
from strategist.domain.strategy.value_source import stating_requirement, value_source

_FOLD = "fold_change"
_TEXT = "text_expression"
_ORGANISM = "organism"
_PF = "Plasmodium falciparum 3D7"


def _asked(kind: ConstraintKind, value: RequirementValue, quote: str) -> Constraint:
    return Constraint(
        id=f"r_{kind.value}",
        kind=kind,
        requested_value=quote,
        label=quote,
        quote=quote,
        source=ConstraintSource.USER_EXPLICIT,
        value=value,
    )


def _fold(cut: float) -> Constraint:
    return _asked(
        ConstraintKind.FOLD_CHANGE,
        FoldChangeValue(cut=cut, direction="up"),
        f"at least {cut:g}-fold up",
    )


def _criterion(
    values: dict[str, BoundValue], *links: tuple[Constraint, str]
) -> Criterion:
    return Criterion(
        id="c_one",
        text="the criterion",
        search_name="GenesByRNASeqFoldChange",
        organism_param=_ORGANISM if _ORGANISM in values else None,
        resolved_params=values,
        param_display_names={_FOLD: "Fold change"},
        answers=[RequirementLink(requirement=r.id, param=p) for r, p in links],
    )


def _number(value: float) -> BoundValue:
    return BoundValue(value=NumberValue(value=value), source="chosen")


def test_a_value_equal_to_its_linked_requirement_is_stated_by_it() -> None:
    asked = _fold(2)
    criterion = _criterion({_FOLD: _number(2)}, (asked, _FOLD))

    assert stating_requirement(criterion, _FOLD, [asked]) == asked


def test_a_value_unequal_to_its_linked_requirement_is_stated_by_none() -> None:
    asked = _fold(2)
    criterion = _criterion({_FOLD: _number(3)}, (asked, _FOLD))

    assert [stating_requirement(criterion, _FOLD, [asked])] == [None]


def test_an_equal_value_no_link_names_is_stated_by_none() -> None:
    asked = _fold(2)
    criterion = _criterion({_FOLD: _number(2)})

    assert [stating_requirement(criterion, _FOLD, [asked])] == [None]


def test_a_property_linked_to_a_parameter_states_it_through_the_link() -> None:
    asked = _asked(
        ConstraintKind.PROPERTY, PropertyValue(phrase="secreted"), "secreted"
    )
    bound = BoundValue(value=StringValue(value="signal peptide"), source="chosen")
    criterion = _criterion({_TEXT: bound}, (asked, _TEXT))

    assert stating_requirement(criterion, _TEXT, [asked]) == asked


def test_an_exact_phrase_states_only_the_equal_text() -> None:
    asked = _asked(
        ConstraintKind.TEXT, TextValue(phrase="surface antigen", exact=True), "x"
    )
    held = BoundValue(value=StringValue(value='"Surface antigen"'), source="chosen")
    cut = BoundValue(value=StringValue(value="antigen"), source="chosen")

    assert [
        stating_requirement(_criterion({_TEXT: b}, (asked, _TEXT)), _TEXT, [asked])
        for b in (held, cut)
    ] == [asked, None]


def test_an_organism_pick_equal_to_its_linked_organism_is_stated() -> None:
    asked = _asked(ConstraintKind.ORGANISM, OrganismValue(organism=_PF), "Pf 3D7")
    pick = BoundValue(value=MultiPickValue(values=[_PF]), source="chosen")
    criterion = _criterion({_ORGANISM: pick}, (asked, _ORGANISM))

    assert stating_requirement(criterion, _ORGANISM, [asked]) == asked


def test_a_stated_value_carries_the_quote_of_the_requirement_that_states_it() -> None:
    asked = _fold(2)

    assert value_source(
        NumberValue(value=2), placeholder=False, unset=True, stated_by=asked
    ) == StatedSource(words="at least 2-fold up")


def test_a_value_no_requirement_states_is_the_default_or_chosen() -> None:
    assert [
        value_source(NumberValue(value=2), placeholder=False, unset=unset)
        for unset in (True, False)
    ] == ["default", "chosen"]
