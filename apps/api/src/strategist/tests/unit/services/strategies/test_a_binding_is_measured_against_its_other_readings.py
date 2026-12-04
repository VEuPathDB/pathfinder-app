"""The counts the site returns for other readings of a bound value, from the
recorded reports: the loosest bound, the wildcard form, the site search, and a
species group read both ways."""

from __future__ import annotations

import asyncio
from collections.abc import Mapping
from dataclasses import dataclass

import pytest
from veupathdb.domain.parameters import (
    MultiPickValue,
    ParamValue,
    SinglePickValue,
    StringValue,
)
from veupathdb.wdk import (
    SiteSearchResponse,
    turn_reads,
)

from strategist.services.strategies.measurements import (
    TurnCounts,
)
from strategist.tests._support.recorded_counts import (
    PERCENTILE_SEARCH,
    recorded_count,
    recorded_site_search,
    serve_counts,
    wire,
)

_BUDGET = 1.0
_PROFILESET = (
    "Asexual blood stages and salivary gland sporozoite and midgut oocyst "
    "transcriptomes - Sense"
)


def _percentile_params(min_value: str) -> dict[str, ParamValue]:
    return {
        "profileset_generic": SinglePickValue(value=_PROFILESET),
        "samples_percentile_generic": MultiPickValue(values=["asexual blood stages"]),
        "min_expression_percentile": StringValue(value=min_value),
        "max_expression_percentile": StringValue(value="100"),
        "any_or_all": SinglePickValue(value="any"),
        "protein_coding_only": SinglePickValue(value="yes"),
        "channel": SinglePickValue(value="Channel 1"),
    }


def _percentile_count(_search: str, params: Mapping[str, ParamValue]) -> int:
    if wire(params, "max_expression_percentile") == "0":
        return 0
    if wire(params, "min_expression_percentile") == "0":
        return recorded_count("report_percentile_min_0")
    return recorded_count("report_percentile_min_80")


@dataclass
class _SlowSiteSearch:
    async def search(
        self, _text: str, *, organisms: list[str] | None = None, limit: int = 20
    ) -> SiteSearchResponse:
        del organisms, limit
        await asyncio.sleep(1)
        return recorded_site_search("site_search_vsp")

    def get_site_search_client(self, _site_id: str) -> _SlowSiteSearch:
        return self


@pytest.mark.asyncio
async def test_a_turn_counts_one_configuration_once_per_site(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked = serve_counts(monkeypatch, _percentile_count)
    counts = TurnCounts()
    params = _percentile_params("0")

    with turn_reads():
        first = await counts.count(
            "plasmodb", "transcript", PERCENTILE_SEARCH, params, timeout_seconds=_BUDGET
        )
        again = await counts.count(
            "plasmodb",
            "transcript",
            PERCENTILE_SEARCH,
            dict(reversed(params.items())),
            timeout_seconds=_BUDGET,
        )
        elsewhere = await counts.count(
            "toxodb", "transcript", PERCENTILE_SEARCH, params, timeout_seconds=_BUDGET
        )

    assert (first, again, elsewhere) == (5318, 5318, 5318)
    assert asked == [PERCENTILE_SEARCH, PERCENTILE_SEARCH]


@pytest.mark.asyncio
async def test_a_count_that_did_not_arrive_is_read_again(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked = serve_counts(monkeypatch, lambda _s, _p: None)
    counts = TurnCounts()
    params = _percentile_params("0")

    await counts.count(
        "plasmodb", "transcript", PERCENTILE_SEARCH, params, timeout_seconds=_BUDGET
    )
    await counts.count(
        "plasmodb", "transcript", PERCENTILE_SEARCH, params, timeout_seconds=_BUDGET
    )

    assert asked == [PERCENTILE_SEARCH, PERCENTILE_SEARCH]
