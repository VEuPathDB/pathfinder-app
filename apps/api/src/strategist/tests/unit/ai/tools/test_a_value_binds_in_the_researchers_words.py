"""set_criterion binds a value on the scale its parameter names, and records a
value as stated when it equals the requirement the call links it to, or when a
message names the taxon of its organisms."""

from __future__ import annotations

import pytest
from pydantic import JsonValue
from veupathdb.domain.parameters import to_wire
from veupathdb.wdk import WDKParameter, WDKSearch
from veupathdb_mcp.catalog import ParamFetcher

from strategist.ai.agents.state import AgentToolState
from strategist.ai.tools.standalone import _frame_count, frame_spec
from strategist.ai.tools.standalone._frame_answers import AnsweredRequirement
from strategist.domain.strategy.constraints import (
    Constraint,
    ConstraintKind,
    ConstraintSource,
    FoldChangeValue,
    OrganismValue,
    PercentileValue,
    RequirementValue,
)
from strategist.domain.strategy.named_taxa import NamedTaxon
from strategist.domain.strategy.operational_spec import BoundValue
from strategist.tests._support.recorded_counts import percentile_count, serve_counts
from strategist.tests._support.recorded_searches import serve_recorded, suite_search
from strategist.tests.unit.ai.tools._rationale_catalog import SITE
from strategist.tests.unit.ai.tools.conftest import serve_no_other_sites
from strategist.tests.unit.ai.tools.test_frame_spec import (
    bind,
    no_validation,
    serve_site_listing,
)
from strategist.tests.unit.domain.strategy.test_a_taxon_the_message_names_takes_its_organisms import (
    ACROSS_BABESIA,
    BABESIA_LEAVES,
    BABESIA_STATED,
)

_PERCENTILE = suite_search("search_genes_by_rnaseq_gomez_diaz_percentile")
_FOLD = suite_search("search_genes_by_microarray_aaeg_blood_meal_fold_change")
_TAXON = suite_search("search_genes_by_taxon_piroplasmadb")
_TIGHTEN = "tighten it to the 95th percentile and tell me how the final count changes?"
_LOG2_ASK = (
    "Aedes aegypti genes up-regulated at blood-fed 24h over non-blood-fed, "
    "log2 fold change of 1 or more"
)
_BABESIA = "Now try Babesia microti RI instead."


def _serve(monkeypatch: pytest.MonkeyPatch, search: WDKSearch) -> None:
    serve_recorded(monkeypatch, [search])

    def _fetch_at(_site: str, _record_type: str, _search: str) -> ParamFetcher:
        async def fetch_at(_context: dict[str, str]) -> list[WDKParameter]:
            return list(search.parameters or [])

        return fetch_at

    async def _count(*_args: object, **_kwargs: object) -> int | None:
        return None

    monkeypatch.setattr(frame_spec, "wdk_fetch_at", _fetch_at)
    monkeypatch.setattr(_frame_count, "count_bound_criterion", _count)
    no_validation(monkeypatch)
    serve_site_listing(monkeypatch, SITE)
    serve_no_other_sites(monkeypatch)
    serve_counts(monkeypatch, percentile_count)


async def _bound(
    search: WDKSearch,
    params: dict[str, JsonValue],
    said: str,
    stated: list[Constraint] | None = None,
    *,
    linked: tuple[Constraint, str] | None = None,
) -> dict[str, BoundValue]:
    state = AgentToolState()
    state.request_messages = [said]
    state.stated_requirements = [
        *(() if linked is None else (linked[0],)),
        *(stated or []),
    ]
    await bind(
        state,
        search.url_segment,
        params,
        text=said,
        answers=None
        if linked is None
        else [AnsweredRequirement(requirement="R1", param=linked[1])],
    )
    [criterion] = state.operational_spec_draft.criteria
    return criterion.resolved_params


def _asked(kind: ConstraintKind, value: RequirementValue, quote: str) -> Constraint:
    return Constraint(
        kind=kind,
        requested_value=quote,
        label=quote,
        quote=quote,
        source=ConstraintSource.USER_EXPLICIT,
        value=value,
    )


@pytest.mark.asyncio
async def test_a_95th_percentile_the_researcher_wrote_is_stated(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _serve(monkeypatch, _PERCENTILE)

    bound = await _bound(
        _PERCENTILE,
        {
            "profileset_generic": None,
            "samples_percentile_generic": ["asexual blood stages"],
            "min_expression_percentile": "95",
            "max_expression_percentile": None,
            "any_or_all": None,
            "protein_coding_only": None,
        },
        _TIGHTEN,
        linked=(
            _asked(
                ConstraintKind.PERCENTILE,
                PercentileValue(end="top", share=5),
                "the 95th percentile",
            ),
            "min_expression_percentile",
        ),
    )

    held = bound["min_expression_percentile"]
    assert (to_wire(held.value), held.source, held.basis) == (
        "95",
        "stated",
        "the 95th percentile",
    )


@pytest.mark.asyncio
async def test_a_log2_number_binds_a_fold_parameter_at_its_fold(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _serve(monkeypatch, _FOLD)

    bound = await _bound(
        _FOLD,
        {
            "regulated_dir": "up-regulated",
            "samples_fc_ref_generic": ["Non-blood-fed"],
            "samples_fc_comp_generic": ["blood-fed 24h"],
            "fold_change": "1",
            "profileset_generic": None,
            "min_max_avg_ref": None,
            "min_max_avg_comp": None,
            "protein_coding_only": None,
        },
        _LOG2_ASK,
        linked=(
            _asked(
                ConstraintKind.FOLD_CHANGE,
                FoldChangeValue(cut=1, scale="log2", direction="up"),
                "log2 fold change of 1",
            ),
            "fold_change",
        ),
    )

    held = bound["fold_change"]
    assert (to_wire(held.value), held.source, held.basis) == (
        "2",
        "stated",
        "log2 fold change of 1",
    )


@pytest.mark.asyncio
async def test_an_organism_equal_to_its_linked_requirement_is_stated(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _serve(monkeypatch, _TAXON)

    bound = await _bound(
        _TAXON,
        {"organism": ["Babesia microti strain RI"]},
        _BABESIA,
        linked=(
            _asked(
                ConstraintKind.ORGANISM,
                OrganismValue(organism="Babesia microti strain RI"),
                "Babesia microti RI",
            ),
            "organism",
        ),
    )

    held = bound["organism"]
    assert (held.source, held.basis) == ("stated", "Babesia microti RI")


@pytest.mark.asyncio
async def test_the_organisms_of_a_genus_the_researcher_named_are_stated_as_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _serve(monkeypatch, _TAXON)

    bound = await _bound(
        _TAXON, {"organism": [*BABESIA_LEAVES]}, ACROSS_BABESIA, BABESIA_STATED
    )

    held = bound["organism"]
    assert (held.source, held.basis, held.taxon) == (
        "stated",
        "Babesia",
        NamedTaxon(name="Babesia", organisms=10),
    )
