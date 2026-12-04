from __future__ import annotations

import asyncio
from collections.abc import Mapping

import pytest
from cachetools import TTLCache
from veupathdb.domain.parameters import (
    MultiPickValue,
    ParamValue,
    SinglePickValue,
    StringValue,
)
from veupathdb.wdk import turn_reads

from strategist.platform.config import get_settings
from strategist.services.strategies import measurements, slow_searches
from strategist.services.strategies.measurements import (
    TurnCounts,
)
from strategist.services.strategies.slow_searches import counts_slowly
from strategist.tests._support.recorded_counts import (
    PERCENTILE_SEARCH,
    serve_counts,
)

_PROFILESET = (
    "Asexual blood stages and salivary gland sporozoite and midgut oocyst "
    "transcriptomes - Sense"
)


class _Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture(autouse=True)
def clock(monkeypatch: pytest.MonkeyPatch) -> _Clock:
    held = _Clock()
    monkeypatch.setattr(
        slow_searches,
        "_SLOW_SEARCHES",
        TTLCache(maxsize=8, ttl=slow_searches.SLOW_MARK_SECONDS, timer=held),
    )
    return held


def _slow_after(monkeypatch: pytest.MonkeyPatch, seconds: str) -> None:
    monkeypatch.setenv("SLOW_COUNT_SECONDS", seconds)
    get_settings.cache_clear()


def _params(min_value: str) -> dict[str, ParamValue]:
    return {
        "profileset_generic": SinglePickValue(value=_PROFILESET),
        "samples_percentile_generic": MultiPickValue(values=["asexual blood stages"]),
        "min_expression_percentile": StringValue(value=min_value),
        "max_expression_percentile": StringValue(value="100"),
        "any_or_all": SinglePickValue(value="any"),
        "protein_coding_only": SinglePickValue(value="yes"),
        "channel": SinglePickValue(value="Channel 1"),
    }


async def _slow_count(
    _site_id: str,
    _record_type: str,
    _search_name: str,
    _params: Mapping[str, ParamValue],
    *,
    timeout_seconds: float | None = None,
) -> int | None:
    del timeout_seconds
    await asyncio.sleep(0.02)
    return 12


@pytest.mark.asyncio
async def test_a_reading_slower_than_the_mark_marks_its_search(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _slow_after(monkeypatch, "0.01")
    monkeypatch.setattr(measurements, "count_search_answer", _slow_count)

    await TurnCounts().count(
        "plasmodb", "transcript", PERCENTILE_SEARCH, _params("0"), timeout_seconds=1.0
    )

    assert counts_slowly("plasmodb", PERCENTILE_SEARCH) is True


@pytest.mark.asyncio
async def test_a_fast_count_marks_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    serve_counts(monkeypatch, lambda _s, _p: 5318)

    await TurnCounts().count(
        "plasmodb", "transcript", PERCENTILE_SEARCH, _params("0"), timeout_seconds=1.0
    )

    assert counts_slowly("plasmodb", PERCENTILE_SEARCH) is False


@pytest.mark.asyncio
async def test_one_configuration_asked_twice_at_once_is_sent_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked = serve_counts(monkeypatch, lambda _s, _p: 5318)
    counts = TurnCounts()

    with turn_reads():
        both = await asyncio.gather(
            *(
                counts.count(
                    "plasmodb",
                    "transcript",
                    PERCENTILE_SEARCH,
                    _params("80"),
                    timeout_seconds=1.0,
                )
                for _ in range(2)
            )
        )

    assert both == [5318, 5318]
    assert asked == [PERCENTILE_SEARCH]
