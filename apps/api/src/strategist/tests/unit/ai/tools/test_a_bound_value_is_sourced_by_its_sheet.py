"""A bound value is sourced by its sheet and its links: a read-only value and
the radio-off value are the site's, and a value is stated only by a
requirement FRAME links it to."""

from __future__ import annotations

from veupathdb.domain.parameters import ParamValue, StringValue
from veupathdb_mcp.catalog import ParameterInfo

from strategist.domain.strategy.constraints import (
    Constraint,
    ConstraintKind,
    ConstraintSource,
    TextValue,
)
from strategist.domain.strategy.operational_spec import RequirementLink
from strategist.tests._support.param_infos import sheet_of
from strategist.tests._support.recorded_searches import suite_search
from strategist.tests._support.sheet_sources import sourced_on_sheet

_GPI = Constraint(
    id="r_gpi",
    kind=ConstraintKind.TEXT,
    requested_value="GPI anchor",
    label="GPI anchor",
    quote="GPI anchor",
    source=ConstraintSource.USER_EXPLICIT,
    value=TextValue(phrase="GPI anchor"),
)


def _sheet(fixture: str) -> list[ParameterInfo]:
    return sheet_of(suite_search(fixture).parameters or [])


def _sources(
    values: dict[str, ParamValue],
    fixture: str,
    site_supplied: set[str],
    links: tuple[RequirementLink, ...] = (),
) -> dict[str, str]:
    bound = sourced_on_sheet(
        values,
        _sheet(fixture),
        requirements=[_GPI],
        links=links,
        site_supplied=site_supplied,
    )
    return {name: held.source for name, held in bound.items()}


def test_a_read_only_value_is_the_sites_and_a_linked_text_is_stated() -> None:
    assert _sources(
        {
            "text_expression": StringValue(value="GPI anchor"),
            "document_type": StringValue(value="gene"),
        },
        "search_genes_by_text",
        {"document_type"},
        (
            RequirementLink(requirement=_GPI.id, param="text_expression"),
            RequirementLink(requirement=_GPI.id, param="document_type"),
        ),
    ) == {"text_expression": "stated", "document_type": "default"}


def test_a_value_no_link_names_is_chosen() -> None:
    assert _sources(
        {"text_expression": StringValue(value="GPI anchor")},
        "search_genes_by_text",
        set(),
    ) == {"text_expression": "chosen"}


def test_the_radio_off_value_and_an_empty_list_are_the_sites() -> None:
    assert _sources(
        {"domain_accession": StringValue(value="N/A")},
        "search_genes_by_interpro_domain",
        {"domain_accession"},
    ) | _sources(
        {"included_species": StringValue(value="n/a")},
        "search_genes_by_ortholog_pattern",
        set(),
    ) == {"domain_accession": "default", "included_species": "default"}
