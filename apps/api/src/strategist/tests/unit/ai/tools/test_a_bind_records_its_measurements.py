"""A bound criterion records its parameters' display names, the label of each
pick and the counts of the other readings of each value the site set, and the
tool names each measurement in one clause."""

from __future__ import annotations

import pytest
from pydantic import JsonValue
from veupathdb.domain.parameters import FilterValue, SinglePickValue, StringMembers
from veupathdb.wdk import WDKParameter, turn_reads
from veupathdb_mcp.catalog import ParameterInfo, ParamFetcher

from strategist.ai.agents.state import AgentToolState
from strategist.ai.tools.standalone import _frame_count, frame_spec
from strategist.ai.tools.standalone._frame_answers import AnsweredRequirement
from strategist.ai.tools.standalone._frame_measure import labelled_picks
from strategist.ai.tools.standalone._frame_proposals import CriterionCall
from strategist.domain.strategy.constraints import (
    Constraint,
    ConstraintKind,
    ConstraintSource,
    UntypedValue,
)
from strategist.domain.strategy.operational_spec import (
    BoundValue,
    Criterion,
    Measurement,
)
from strategist.domain.value_caveats import assumed_value_caveats
from strategist.tests._support.param_infos import sheet_of
from strategist.tests._support.recorded_counts import (
    PERCENTILE_SEARCH,
    percentile_count,
    recorded_count,
    serve_counts,
)
from strategist.tests._support.recorded_searches import serve_recorded, suite_search
from strategist.tests.unit.ai.tools._rationale_catalog import SITE
from strategist.tests.unit.ai.tools.conftest import serve_no_other_sites
from strategist.tests.unit.ai.tools.test_frame_spec import (
    bind,
    no_validation,
    serve_site_listing,
)

_PERCENTILE = suite_search("search_genes_by_rnaseq_gomez_diaz_percentile")
_REQUEST = "genes expressed in asexual blood stages"
_STAGES = Constraint(
    kind=ConstraintKind.UNTYPED,
    requested_value="asexual blood stages",
    label="asexual blood stages",
    quote="asexual blood stages",
    source=ConstraintSource.USER_EXPLICIT,
    value=UntypedValue(text="asexual blood stages"),
)
_PARAMS: dict[str, JsonValue] = {
    "profileset_generic": None,
    "samples_percentile_generic": ["asexual blood stages"],
    "min_expression_percentile": None,
    "max_expression_percentile": None,
    "any_or_all": None,
    "protein_coding_only": None,
}


def _sheet() -> list[ParameterInfo]:
    return sheet_of(list(_PERCENTILE.parameters or []))


def _serve(
    monkeypatch: pytest.MonkeyPatch, bound_count: int | None, *, measured: bool = True
) -> list[str]:
    serve_recorded(monkeypatch, [_PERCENTILE])

    def _fetch_at(_site: str, _record_type: str, _search: str) -> ParamFetcher:
        async def fetch_at(_context: dict[str, str]) -> list[WDKParameter]:
            return list(_PERCENTILE.parameters or [])

        return fetch_at

    async def _count(*_args: object, **_kwargs: object) -> int | None:
        return bound_count

    monkeypatch.setattr(frame_spec, "wdk_fetch_at", _fetch_at)
    monkeypatch.setattr(_frame_count, "count_bound_criterion", _count)
    no_validation(monkeypatch)
    serve_site_listing(monkeypatch, SITE)
    serve_no_other_sites(monkeypatch)

    return serve_counts(
        monkeypatch, percentile_count if measured else lambda _s, _p: None
    )


async def _bound(state: AgentToolState) -> tuple[Criterion, list[str]]:
    state.request_messages = [_REQUEST]
    state.stated_requirements = [_STAGES]
    result = await bind(
        state,
        PERCENTILE_SEARCH,
        dict(_PARAMS),
        text=_REQUEST,
        answers=[
            AnsweredRequirement(requirement="R1", param="samples_percentile_generic")
        ],
    )
    [criterion] = state.operational_spec_draft.criteria
    return criterion, result.measurements


@pytest.mark.asyncio
async def test_a_default_percentile_is_recorded_with_its_loosest_bound(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _serve(monkeypatch, recorded_count("report_percentile_min_80"))

    criterion, clauses = await _bound(AgentToolState())

    assert criterion.resolved_params["min_expression_percentile"].source == "default"
    assert [m for m in criterion.measurements if m.kind == "loosest_bound"] == [
        Measurement(
            kind="loosest_bound",
            param="min_expression_percentile",
            count=5318,
            reading="0",
        )
    ]
    assert (
        "Minimum expression percentile at the site's default of 80: 1,087 genes; "
        "at 0: 5,318"
    ) in clauses


@pytest.mark.asyncio
async def test_the_caveat_names_the_parameter_by_its_display_name(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _serve(monkeypatch, recorded_count("report_percentile_min_80"))
    state = AgentToolState()

    await _bound(state)

    caveats = assumed_value_caveats(state.operational_spec_draft)
    assert [c.sentence for c in caveats if c.kind == "assumed_value"] == [
        (
            "Minimum expression percentile is 80, the site's default: 1,087 genes "
            "at that value, 5,318 at 0"
        )
    ]
    assert [c.sentence for c in caveats if c.kind == "chosen_among"] == [
        "Protein Coding Only: is yes, the site's default; the options not taken: all",
    ]
    assert [c.sentence for c in caveats if c.kind == "unmeasured_value"] == []


@pytest.mark.asyncio
async def test_a_number_whose_reading_did_not_arrive_is_a_caveat_and_a_pick_is_silent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _serve(monkeypatch, recorded_count("report_percentile_min_80"), measured=False)
    state = AgentToolState()

    _, clauses = await _bound(state)

    caveats = assumed_value_caveats(state.operational_spec_draft)
    assert [c.sentence for c in caveats if c.kind == "unmeasured_value"] == [
        (
            "Minimum expression percentile is 80, the site's default: its effect "
            "was not measured, since the count at 0 did not arrive"
        ),
        (
            "Maximum expression percentile is 100, the site's default: its effect "
            "was not measured, since the count at 0 did not arrive"
        ),
    ]
    assert (
        "Minimum expression percentile at the site's default of 80: 1,087 genes; "
        "at 0: not measured"
    ) in clauses


@pytest.mark.asyncio
async def test_every_pick_is_recorded_with_its_label(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _serve(monkeypatch, recorded_count("report_percentile_min_80"))

    criterion, clauses = await _bound(AgentToolState())

    labels = {m.param: m.label for m in criterion.measurements if m.label}
    assert labels["protein_coding_only"] == "protein coding"
    assert criterion.param_display_names["samples_percentile_generic"] == "Samples"
    assert "Protein Coding Only: yes is labelled 'protein coding'" in clauses


@pytest.mark.asyncio
async def test_a_binding_that_counted_nothing_reads_no_other_count(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked = _serve(monkeypatch, None)
    state = AgentToolState()

    criterion, _ = await _bound(state)

    assert asked == []
    assert [m.param for m in criterion.measurements if m.kind == "bound_count"] == [
        "min_expression_percentile",
        "max_expression_percentile",
        "any_or_all",
        "protein_coding_only",
    ]


@pytest.mark.asyncio
async def test_a_default_on_a_binding_that_counted_nothing_was_not_measured(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _serve(monkeypatch, None)
    state = AgentToolState()

    await _bound(state)

    caveats = assumed_value_caveats(state.operational_spec_draft)
    assert [c.sentence for c in caveats if c.kind == "unmeasured_value"][:2] == [
        (
            "Minimum expression percentile is 80, the site's default: its effect "
            "was not measured, since the count of the search at 80 did not arrive"
        ),
        (
            "Maximum expression percentile is 100, the site's default: its effect "
            "was not measured, since the count of the search at 100 did not arrive"
        ),
    ]


@pytest.mark.asyncio
async def test_a_second_bind_of_the_same_values_reads_the_turns_counts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A count that arrived is read once a turn."""
    asked = _serve(monkeypatch, recorded_count("report_percentile_min_80"))
    state = AgentToolState()

    with turn_reads():
        await _bound(state)
        first = len(asked)
        await _bound(state)

    assert (first, len(asked)) == (4, 4)


def _maybe() -> dict[str, BoundValue]:
    return {
        "protein_coding_only": BoundValue(
            value=SinglePickValue(value="maybe"), source="chosen"
        )
    }


async def _fetch_sheet(_context: dict[str, str]) -> list[WDKParameter]:
    return list(_PERCENTILE.parameters or [])


def _call(proposed: str | None) -> CriterionCall:
    return CriterionCall(
        criterion_id="c1",
        search_name=PERCENTILE_SEARCH,
        text=_REQUEST,
        params={},
    ).with_values(
        {}
        if proposed is None
        else {"protein_coding_only": SinglePickValue(value=proposed)}
    )


@pytest.mark.asyncio
async def test_a_proposed_pick_its_vocabulary_does_not_label_is_refused() -> None:
    _, unlabelled = await labelled_picks(
        _fetch_sheet, _sheet(), _call("maybe"), _maybe()
    )

    assert "['protein coding', 'all']" in unlabelled.text()


@pytest.mark.asyncio
async def test_a_value_the_site_supplied_without_a_label_is_recorded_unlabelled() -> (
    None
):
    labels, _ = await labelled_picks(_fetch_sheet, _sheet(), _call(None), _maybe())

    assert labels == []


_SNPS = suite_search("search_genes_by_ngs_snps")
_SAMPLES = "variation_sample_meta"


def _snps_sheet() -> list[ParameterInfo]:
    return sheet_of(list(_SNPS.parameters or []))


async def _fetch_snps(_context: dict[str, str]) -> list[WDKParameter]:
    return list(_SNPS.parameters or [])


@pytest.mark.asyncio
async def test_a_filter_clause_on_a_field_the_sheet_lacks_is_refused_by_its_labels() -> (
    None
):
    held = FilterValue(
        filters=[
            StringMembers(
                field="VAR_00000000",
                type="string",
                is_range=False,
                include_unknown=False,
                value=["female"],
            )
        ]
    )
    bound = {_SAMPLES: BoundValue(value=held, source="chosen")}
    call = CriterionCall(
        criterion_id="c1",
        search_name=_SNPS.url_segment,
        text="SNPs in female samples",
        params={},
    ).with_values({_SAMPLES: held})

    _, unlabelled = await labelled_picks(_fetch_snps, _snps_sheet(), call, bound)

    assert "'sex'" in unlabelled.text()
    assert "VAR_00000000" in unlabelled.text()
