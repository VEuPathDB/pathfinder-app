from __future__ import annotations

import json

import pytest
from veupathdb.domain.parameters import MultiPickValue, VocabOption
from veupathdb_mcp.catalog import ParameterInfo

from strategist.domain.strategy.operational_spec import Measurement
from strategist.domain.strategy.value_binding import bind_values
from strategist.services.strategies import measurements
from strategist.services.strategies.measurements import (
    MeasuredBinding,
    TurnCounts,
    measure_binding,
)
from strategist.tests._support.recorded_counts import serve_counts

SAMPLES = "samples_percentile_generic"
SEARCH = (
    "GenesByMicroarraylinfJPCM5_microarrayExpression_Myler_promastigote_RSRCPercentile"
)
HOURS = ["0 hr", "2 hr", "5 hr", "10 hr", "24 hr", "48 hr", "72 hr", "120 hr"]
EVERY = Measurement(kind="every_option_taken", param=SAMPLES, reading="all 8 options")


def _samples(default: list[str]) -> ParameterInfo:
    return ParameterInfo(
        name=SAMPLES,
        display_name="Samples",
        type="multi-pick-vocabulary",
        required=True,
        is_visible=True,
        site_set=False,
        help="",
        default_value=json.dumps(default),
        allowed_values=[VocabOption(value=h, display=h) for h in HOURS],
    )


async def _read(
    picks: list[str], default: list[str], count: int | None
) -> list[Measurement]:
    info = _samples(default)
    value = MultiPickValue(values=picks)
    return await measure_binding(
        TurnCounts(),
        MeasuredBinding(
            site_id="tritrypdb",
            record_type="transcript",
            search_name=SEARCH,
            params={SAMPLES: value},
            count=count,
        ),
        values=bind_values({SAMPLES: value}, "chosen", [info]),
        infos=[info],
    )


@pytest.mark.parametrize("default", [HOURS, HOURS[:1]])
async def test_a_pick_of_every_option_records_that_it_took_every_option(
    monkeypatch: pytest.MonkeyPatch, default: list[str]
) -> None:
    serve_counts(monkeypatch, lambda _search, _params: 3016)
    measured = await _read(HOURS, default, 3016)
    assert [m for m in measured if m.kind == "every_option_taken"] == [EVERY]


async def test_a_slow_search_records_a_pick_of_every_option(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked = serve_counts(monkeypatch, lambda _search, _params: 3016)
    monkeypatch.setattr(measurements, "counts_slowly", lambda _site, _search: True)
    measured = await _read(HOURS, HOURS[:1], 3016)
    assert (EVERY in measured, asked) == (True, [])


async def test_a_bind_with_no_count_records_a_pick_of_every_option() -> None:
    measured = await _read(HOURS, HOURS[:1], None)
    assert [m for m in measured if m.kind == "every_option_taken"] == [EVERY]


async def test_a_pick_that_leaves_one_option_out_records_no_such_fact(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    serve_counts(monkeypatch, lambda _search, _params: 3016)
    measured = await _read(HOURS[:-1], HOURS, 3016)
    assert [m.kind for m in measured] == ["site_default"]
