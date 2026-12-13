"""Unit tests for WDK filter selection counts and cross-facet overlap summaries."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

import pytest
from veupathdb.domain.parameters import (
    FilterClause,
    FilterFacet,
    FilterValue,
    MultiPickValue,
)
from veupathdb.domain.strategy import StepValidation
from veupathdb.wdk import (
    WDKFilterParam,
    WDKFilterSummaryCounts,
    WDKOntologyTermSummary,
    WDKOntologyTermValueCount,
    WDKSearch,
    WDKSearchResponse,
    WDKStringParam,
)
from veupathdb_mcp.catalog import ParameterInfo

from strategist.ai.agents.state import AgentToolState
from strategist.ai.graph.runtime import AgentDeps
from strategist.ai.graph.turn_records import TurnMarkers
from strategist.ai.tools.standalone import catalog_discovery
from strategist.services.strategies import filter_summary
from strategist.services.strategies.filter_summary import FilterSelectionQuery
from strategist.tests._support.run_context import run_context_for, turn_runtime

_SITE = "plasmodb"
_SEARCH = "GenesByCopyNumber"
_PARAM = "cnv_sample_meta"
_DS_100G = "Aligned genomic sequence reads - P. falciparum from 100 Genomes project"
_DS_GEO = "Geographically dispersed P. falciparum isolates"
_TOGO_CLAUSE = {
    "field": "VAR_8e68b3e5",
    "type": "string",
    "isRange": False,
    "includeUnknown": False,
    "value": ["Togo"],
}
_DS_100G_CLAUSE = {
    "field": "VAR_36c1c67a",
    "type": "string",
    "isRange": False,
    "includeUnknown": False,
    "value": [_DS_100G],
}


def _filter_val(*clauses: dict[str, Any]) -> FilterValue:
    return FilterValue.model_validate({"filters": list(clauses)})


def _cnv_facets() -> list[FilterFacet]:
    return [
        FilterFacet(
            term="VAR_36c1c67a",
            display="Dataset",
            parent=None,
            type="string",
            is_range=False,
            units=None,
            precision=0,
            members=[_DS_100G, _DS_GEO],
        ),
        FilterFacet(
            term="VAR_8e68b3e5",
            display="country",
            parent=None,
            type="string",
            is_range=False,
            units=None,
            precision=0,
            members=["Togo", "Ghana"],
        ),
    ]


def _cnv_info(**overrides: Any) -> ParameterInfo:
    return ParameterInfo.model_validate(
        {
            "name": _PARAM,
            "display_name": "Strain/Sample",
            "type": "filter",
            "required": True,
            "is_visible": True,
            "site_set": False,
            "help": "",
            "filter_fields": _cnv_facets(),
            "filter_leaves": _cnv_facets(),
            **overrides,
        }
    )


def _cnv_search_response() -> WDKSearchResponse:
    return WDKSearchResponse(
        search_data=WDKSearch(
            url_segment=_SEARCH,
            display_name="Copy Number",
            description="Copy number",
            summary="summary",
            parameters=[
                WDKStringParam(
                    name="eda_sample_table_suffix",
                    is_visible=False,
                    initial_display_value="s3be28bbe14_sample",
                ),
                WDKFilterParam(
                    name=_PARAM,
                    display_name="Strain/Sample",
                    is_visible=True,
                    filter_data_type_display_name="samples",
                ),
            ],
        ),
        validation=StepValidation(level="NONE", is_valid=True),
    )


@dataclass
class _StubFilterWdkClient:
    """In-memory stub for WDK filter summary counts and term summaries."""

    counts_calls: list[list[dict[str, Any]]] = field(default_factory=list)
    summary_calls: list[tuple[str, list[dict[str, Any]]]] = field(default_factory=list)

    async def get_filter_summary_counts(
        self,
        _record_type: str,
        _search_name: str,
        _param_name: str,
        _context: dict[str, str],
        *,
        filters: Sequence[FilterClause] = (),
    ) -> WDKFilterSummaryCounts:
        clauses = [c.model_dump() for c in filters]
        self.counts_calls.append(clauses)
        fields = {c["field"]: tuple(c.get("value", [])) for c in clauses}
        count = {
            frozenset({("VAR_36c1c67a", (_DS_100G,)), ("VAR_8e68b3e5", ("Togo",))}): 0,
            frozenset({("VAR_36c1c67a", (_DS_100G,))}): 46,
            frozenset({("VAR_8e68b3e5", ("Togo",))}): 1,
        }.get(frozenset(fields.items()), 545)
        return WDKFilterSummaryCounts(
            filtered=count, unfiltered=545, native_filtered=count, native_unfiltered=545
        )

    async def get_ontology_term_summary(
        self,
        _record_type: str,
        _search_name: str,
        _param_name: str,
        ontology_term: str,
        _context: dict[str, str],
        *,
        filters: Sequence[FilterClause] = (),
    ) -> WDKOntologyTermSummary:
        self.summary_calls.append((ontology_term, [c.model_dump() for c in filters]))
        return WDKOntologyTermSummary(
            value_counts=[
                WDKOntologyTermValueCount(value=_DS_100G, count=46, filtered_count=0),
                WDKOntologyTermValueCount(value=_DS_GEO, count=16, filtered_count=1),
            ],
            internals_count=62,
            internals_filtered_count=1,
        )


def _patch_summary_deps(
    monkeypatch: pytest.MonkeyPatch, client: _StubFilterWdkClient
) -> None:
    async def _rt(_site: str, _search: str, _rt: str | None) -> str:
        return "transcript"

    async def _under(
        _site: str, _rt: str, _search: str, _ctx: dict[str, str]
    ) -> WDKSearchResponse:
        return _cnv_search_response()

    monkeypatch.setattr(filter_summary, "resolve_search_record_type", _rt)
    monkeypatch.setattr(filter_summary, "read_search_under", _under)
    monkeypatch.setattr(filter_summary, "get_wdk_client", lambda _site: client)


async def test_filter_selection_note_reports_count_and_cross_facet_matches(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = _StubFilterWdkClient()
    _patch_summary_deps(monkeypatch, client)

    note = await filter_summary.filter_selection_note(
        _SITE,
        _SEARCH,
        _cnv_info(),
        FilterSelectionQuery(
            active_filter=_filter_val(_TOGO_CLAUSE),
            parent_context={
                "organismSinglePick": MultiPickValue(
                    values=["Plasmodium falciparum 3D7"]
                )
            },
            record_type="transcript",
            query="Dataset",
        ),
    )

    assert note == (
        "Active filters select 1 of 545 samples. "
        f"Under active filters, Dataset (VAR_36c1c67a) matches: {_DS_GEO} (1)."
    )
    assert len(client.summary_calls) == 1
    assert client.summary_calls[0][0] == "VAR_36c1c67a"


async def test_filter_selection_note_breaks_down_empty_intersection(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = _StubFilterWdkClient()
    _patch_summary_deps(monkeypatch, client)

    note = await filter_summary.filter_selection_note(
        _SITE,
        _SEARCH,
        _cnv_info(),
        FilterSelectionQuery(
            active_filter=_filter_val(_DS_100G_CLAUSE, _TOGO_CLAUSE),
            parent_context={
                "organismSinglePick": MultiPickValue(
                    values=["Plasmodium falciparum 3D7"]
                )
            },
            record_type="transcript",
            query="Dataset",
        ),
    )

    assert note == (
        "Active filters select 0 of 545 samples. "
        "Per-clause counts: Dataset (VAR_36c1c67a) selects 46; "
        "country (VAR_8e68b3e5) selects 1; combined selects 0. "
        f"Under active filters, Dataset (VAR_36c1c67a) matches: {_DS_GEO} (1)."
    )


async def test_empty_filter_probe_note_skips_when_no_filter_value(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = _StubFilterWdkClient()
    monkeypatch.setattr(filter_summary, "get_wdk_client", lambda _site: client)

    note = await filter_summary.empty_filter_probe_note(
        _SITE,
        _SEARCH,
        "transcript",
        {"organismSinglePick": '["Plasmodium falciparum 3D7"]'},
        {"organismSinglePick": MultiPickValue(values=["Plasmodium falciparum 3D7"])},
    )

    assert note is None
    assert client.counts_calls == []


async def test_empty_filter_probe_note_explains_zero_and_skips_nonzero(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = _StubFilterWdkClient()
    monkeypatch.setattr(filter_summary, "get_wdk_client", lambda _site: client)

    zero_note = await filter_summary.empty_filter_probe_note(
        _SITE,
        _SEARCH,
        "transcript",
        {"eda_sample_table_suffix": "s3be28bbe14_sample"},
        {_PARAM: _filter_val(_DS_100G_CLAUSE, _TOGO_CLAUSE)},
    )
    nonzero_note = await filter_summary.empty_filter_probe_note(
        _SITE,
        _SEARCH,
        "transcript",
        {"eda_sample_table_suffix": "s3be28bbe14_sample"},
        {_PARAM: _filter_val(_TOGO_CLAUSE)},
    )

    assert zero_note == (
        "Filter cnv_sample_meta selects 0 of 545 records. "
        "Per-clause counts: VAR_36c1c67a selects 46; VAR_8e68b3e5 selects 1; "
        "combined selects 0. "
        "Re-read cnv_sample_meta with get_parameter_options passing candidate "
        "clauses in context_values and query='<facet>' to inspect overlapping values."
    )
    assert nonzero_note is None


async def test_get_parameter_options_merges_filter_selection_note(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    active = _filter_val(_TOGO_CLAUSE)
    parent = {
        "organismSinglePick": MultiPickValue(values=["Plasmodium falciparum 3D7"])
    }
    explicit = {**parent, _PARAM: active}
    captured_read_ctx: list[dict[str, Any]] = []
    captured_note_args: list[tuple[str, FilterSelectionQuery]] = []

    async def _typed_ctx(*_a: Any, **_kw: Any) -> tuple[dict[str, Any], list[Any]]:
        return explicit, []

    async def _read_options(
        _site: str,
        _search: str,
        _param: str,
        *,
        record_type: str | None = None,
        context_values: dict[str, Any] | None = None,
        narrowing: Any = None,
    ) -> ParameterInfo:
        del record_type, narrowing
        captured_read_ctx.append(dict(context_values or {}))
        return _cnv_info(note="Base note.")

    async def _selection_note(
        _site: str,
        _search: str,
        info: ParameterInfo,
        selection: FilterSelectionQuery,
    ) -> str:
        captured_note_args.append((info.name, selection))
        return "Active filters select 1 of 545 samples."

    monkeypatch.setattr(catalog_discovery, "typed_context_read", _typed_ctx)
    monkeypatch.setattr(catalog_discovery, "read_parameter_options", _read_options)
    monkeypatch.setattr(catalog_discovery, "filter_selection_note", _selection_note)

    runtime = turn_runtime(site_id=_SITE)
    deps = AgentDeps(
        site_id=_SITE,
        user_id=runtime.user_id,
        strategy_session=runtime.strategy_session,
        cancel_event=runtime.cancel_event,
        db_session_factory=None,
        agent_state=AgentToolState(),
        turn_markers=TurnMarkers(),
        control_sets=[],
    )
    returned = await catalog_discovery.get_parameter_options(
        run_context_for(deps, "call_1"),
        search_name=_SEARCH,
        parameter_id=_PARAM,
        record_type="transcript",
        context_values={
            "organismSinglePick": ["Plasmodium falciparum 3D7"],
            _PARAM: [{"field": "VAR_8e68b3e5", "value": ["Togo"]}],
        },
        query="Dataset",
    )

    assert captured_read_ctx == [parent]
    assert captured_note_args == [
        (
            _PARAM,
            FilterSelectionQuery(
                active_filter=active,
                parent_context=parent,
                record_type="transcript",
                query="Dataset",
            ),
        )
    ]
    assert isinstance(returned.return_value, ParameterInfo)
    assert (
        returned.return_value.note
        == "Base note. Active filters select 1 of 545 samples."
    )
