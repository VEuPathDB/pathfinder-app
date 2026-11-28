"""A value that states nothing is the site's: a placeholder, the radio-off
value and the sheet default are unset, and a value at its default that no
requirement states is the site's."""

from __future__ import annotations

from veupathdb.domain.parameters import (
    ParamValue,
    SinglePickValue,
    StringValue,
)
from veupathdb_mcp.catalog import ParameterInfo

from strategist.domain.strategy.operational_spec import (
    BoundValue,
)
from strategist.domain.strategy.value_binding import bind_values
from strategist.domain.strategy.value_source import (
    source_kind,
    value_source,
)
from strategist.tests._support.param_infos import sheet_of
from strategist.tests._support.recorded_searches import client_search, suite_search


def _param(fixture: str, name: str) -> ParameterInfo:
    sheet = sheet_of(suite_search(fixture).parameters or [])
    return next(info for info in sheet if info.name == name)


def _location(name: str) -> ParameterInfo:
    """A parameter of plasmodb GenesByLocation as the client library recorded it."""
    sheet = sheet_of(client_search("search_genes_by_location").parameters or [])
    return next(info for info in sheet if info.name == name)


def _read(value: ParamValue, info: ParameterInfo) -> BoundValue:
    return bind_values({info.name: value}, "chosen", [info])[info.name]


def _unset(value: ParamValue, info: ParameterInfo) -> bool:
    return _read(value, info).unset


def _source(value: ParamValue, info: ParameterInfo) -> str:
    held = _read(value, info)
    return source_kind(
        value_source(value, placeholder=held.placeholder, unset=held.unset)
    )


def test_the_radio_off_value_is_unset_under_an_empty_sheet_default() -> None:
    accession = _param("search_genes_by_interpro_domain", "domain_accession")

    assert (
        accession.default_value,
        _unset(StringValue(value="N/A"), accession),
        _unset(StringValue(value="PF05795"), accession),
    ) == ("", True, False)


def test_a_site_placeholder_is_unset_whatever_it_names() -> None:
    sequence = _location("sequenceId")

    assert [
        _read(StringValue(value=text), sequence).placeholder
        for text in ("(Example: chr22)", "(Example: Pf3D7_04_v3)", "n/a", "chr22")
    ] == [True, True, True, False]


def test_a_term_the_vocabulary_offers_is_never_a_placeholder() -> None:
    """The parameter's own sheet decides a placeholder, not a text pattern."""
    status = ParameterInfo.model_validate(
        {
            "name": "status",
            "display_name": "Status",
            "type": "single-pick-vocabulary",
            "required": True,
            "is_visible": True,
            "site_set": False,
            "help": "",
            "default_value": "",
            "allowed_values": [{"value": "N/A", "display": "not applicable"}],
        }
    )

    assert _unset(SinglePickValue(value="N/A"), status) is False
    assert _source(SinglePickValue(value="N/A"), status) == "chosen"


def test_a_value_at_the_sheet_default_is_unset() -> None:
    any_or_all = _param("search_genes_by_rnaseq_gomez_diaz_percentile", "any_or_all")

    assert (
        _read(SinglePickValue(value="any"), any_or_all).at_default,
        _read(SinglePickValue(value="all"), any_or_all).at_default,
    ) == (True, False)


def test_the_radio_off_value_is_the_sites_even_under_an_empty_default() -> None:
    accession = _param("search_genes_by_interpro_domain", "domain_accession")

    assert _source(StringValue(value="N/A"), accession) == "default"


def test_a_pick_at_its_default_that_no_requirement_states_is_the_sites() -> None:
    any_or_all = _param("search_genes_by_rnaseq_gomez_diaz_percentile", "any_or_all")

    assert [
        _source(SinglePickValue(value=term), any_or_all) for term in ("any", "all")
    ] == ["default", "chosen"]
