"""A variant of the orthology profile search runs the pattern its two species
lists derive, as a step of that search does."""

from __future__ import annotations

import pytest
from pydantic_ai import ModelRetry
from veupathdb.domain.parameters import ParamValue, StringValue
from veupathdb.wdk import WDKParameter, WDKSearch
from veupathdb_mcp.catalog import ParameterInfo

from strategist.ai.tools.standalone._variant_targets import resolved_variants
from strategist.domain.strategy.expression_handles import StatedContext
from strategist.domain.strategy.session import StrategySession
from strategist.services.experiment import variant_comparison
from strategist.services.experiment.variant_comparison import VariantInput
from strategist.tests._support.catalog_builders import derive_phyletic_values_with
from strategist.tests._support.param_infos import sheet_of
from strategist.tests._support.record_classes import (
    list_searches_under,
    serve_record_classes,
)
from strategist.tests._support.recorded_searches import (
    serve_stated_reads,
    serve_variant_judgement,
    suite_search,
)

_PROFILE = suite_search("search_genes_by_ortholog_pattern")


async def _profile_parameters(
    site_id: str, record_type: str, search_name: str, context: dict[str, str]
) -> list[ParameterInfo]:
    del site_id, record_type, search_name, context
    return sheet_of(list(_PROFILE.parameters or []))


async def _profile_definition(
    site_id: str, record_type: str, search_name: str
) -> WDKSearch:
    del site_id, record_type, search_name
    return _PROFILE


@pytest.fixture(autouse=True)
def _recorded_profile_search(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(variant_comparison, "search_parameters", _profile_parameters)
    serve_stated_reads(monkeypatch, [_PROFILE])
    serve_variant_judgement(monkeypatch, [_PROFILE])
    monkeypatch.setattr(
        variant_comparison, "read_search_definition", _profile_definition
    )
    serve_record_classes(monkeypatch)
    list_searches_under(monkeypatch, "transcript", ["GenesByOrthologPattern"])


def _profile(**lists: str) -> VariantInput:
    return VariantInput.model_validate(
        {
            "label": "in falciparum, not in human",
            "searchName": "GenesByOrthologPattern",
            "parameters": {"organism": ["Plasmodium falciparum 3D7"], **lists},
        }
    )


async def test_the_species_lists_derive_the_pattern_the_variant_runs() -> None:
    (spec,) = await resolved_variants(
        StrategySession(site_id="plasmodb"),
        [_profile(included_species="pfal", excluded_species="hsap")],
        StatedContext(site_id="plasmodb"),
    )

    assert spec.parameters["profile_pattern"] == StringValue(value="%hsap:N%pfal:Y%")


async def test_a_variant_naming_no_species_is_refused() -> None:
    with pytest.raises(ModelRetry, match="included_species"):
        await resolved_variants(
            StrategySession(site_id="plasmodb"),
            [_profile()],
            StatedContext(site_id="plasmodb"),
        )


async def test_a_comma_list_of_species_codes_derives_one_pattern() -> None:
    (spec,) = await resolved_variants(
        StrategySession(site_id="plasmodb"),
        [_profile(included_species="pfal", excluded_species="hsap,pber")],
        StatedContext(site_id="plasmodb"),
    )

    assert spec.parameters["profile_pattern"] == StringValue(
        value="%hsap:N%pber:N%pfal:Y%"
    )


async def test_a_tree_that_does_not_read_names_the_orthomcl_route(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    unread = _PROFILE.model_copy(
        update={
            "parameters": [
                p.model_copy(update={"vocabulary": []})
                if p.name == "phyletic_indent_map"
                else p
                for p in _PROFILE.parameters or []
            ]
        }
    )

    async def _unread_definition(
        site_id: str, record_type: str, search_name: str
    ) -> WDKSearch:
        del site_id, record_type, search_name
        return unread

    monkeypatch.setattr(
        variant_comparison, "read_search_definition", _unread_definition
    )

    with pytest.raises(ModelRetry, match="GroupsByPhyleticPattern"):
        await resolved_variants(
            StrategySession(site_id="plasmodb"),
            [_profile(included_species="pfal", excluded_species="hsap")],
            StatedContext(site_id="plasmodb"),
        )


async def test_the_variant_runs_the_pattern_the_write_path_derives(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _write_path(
        declarations: list[WDKParameter],
        stated: dict[str, ParamValue],
        about: StatedContext,
    ) -> dict[str, ParamValue]:
        del declarations, about
        assert stated["excluded_species"] == StringValue(value="hsap")
        assert stated["included_species"] == StringValue(value="pfal")
        return {"profile_pattern": StringValue(value="%hsap:N%pber:Y%")}

    monkeypatch.setattr(variant_comparison, "phyletic_values_required", _write_path)
    derive_phyletic_values_with(monkeypatch, _write_path)

    (spec,) = await resolved_variants(
        StrategySession(site_id="plasmodb"),
        [_profile(included_species="pfal", excluded_species="hsap")],
        StatedContext(site_id="plasmodb"),
    )

    assert spec.parameters["profile_pattern"] == StringValue(value="%hsap:N%pber:Y%")


async def test_lists_that_select_nothing_are_refused() -> None:
    with pytest.raises(ModelRetry, match="select no species"):
        await resolved_variants(
            StrategySession(site_id="plasmodb"),
            [_profile(included_species="", excluded_species="")],
            StatedContext(site_id="plasmodb"),
        )
