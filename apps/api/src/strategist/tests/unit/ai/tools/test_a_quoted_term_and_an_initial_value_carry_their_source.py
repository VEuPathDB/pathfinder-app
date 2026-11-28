"""An exact phrase states only the text equal to it, and a number at the
initial value the site publishes is the site's unless a linked requirement
states it."""

from __future__ import annotations

from veupathdb.domain.parameters import StringValue

from strategist.domain.strategy.constraints import (
    Constraint,
    ConstraintKind,
    ConstraintSource,
    CountValue,
    RequirementValue,
    TextValue,
)
from strategist.domain.strategy.operational_spec import RequirementLink
from strategist.tests._support.param_infos import sheet_of
from strategist.tests._support.recorded_searches import client_search, suite_search
from strategist.tests._support.sheet_sources import sourced_on_sheet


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


_GPI = _asked(
    ConstraintKind.TEXT, TextValue(phrase="GPI anchored", exact=True), '"GPI anchored"'
)
_START = _asked(
    ConstraintKind.COUNT,
    CountValue(feature="start", op=">=", value=1),
    "that start at 1",
)


def _text_term(text: str) -> tuple[str, str]:
    held = sourced_on_sheet(
        {"text_expression": StringValue(value=text)},
        sheet_of(suite_search("search_genes_by_text").parameters or []),
        requirements=[_GPI],
        links=[RequirementLink(requirement=_GPI.id, param="text_expression")],
    )["text_expression"]
    return held.source, held.basis


def _location(
    values: dict[str, str], links: list[RequirementLink]
) -> dict[str, tuple[str, bool]]:
    """The plasmodb GenesByLocation sheet publishes start 1 and end 0."""
    bound = sourced_on_sheet(
        {name: StringValue(value=value) for name, value in values.items()},
        sheet_of(client_search("search_genes_by_location").parameters or []),
        requirements=[_START],
        links=links,
    )
    return {name: (held.source, held.at_default) for name, held in bound.items()}


def test_a_term_equal_to_the_exact_phrase_is_stated_by_its_quote() -> None:
    assert [_text_term(t) for t in ('"GPI anchored"', '"gpi Anchored"')] == [
        ("stated", '"GPI anchored"'),
        ("stated", '"GPI anchored"'),
    ]


def test_a_term_cut_from_the_exact_phrase_is_chosen() -> None:
    assert _text_term("GPI") == ("chosen", "the model's reason")


def test_the_start_at_its_published_initial_value_is_the_sites() -> None:
    assert _location({"start_point": "1", "end_point": "0"}, []) == {
        "start_point": ("default", True),
        "end_point": ("default", True),
    }


def test_an_initial_value_a_linked_requirement_states_is_stated() -> None:
    assert _location(
        {"start_point": "1"},
        [RequirementLink(requirement=_START.id, param="start_point")],
    ) == {"start_point": ("stated", True)}
