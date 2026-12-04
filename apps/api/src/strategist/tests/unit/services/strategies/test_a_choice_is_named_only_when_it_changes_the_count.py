"""A pick names the options it did not take only when another option counts
differently; an option whose count the site refuses is no reading and makes no
caveat, and a default multi-pick is counted at every option."""

from __future__ import annotations

from collections.abc import Mapping

import pytest
from veupathdb.domain.parameters import (
    MultiPickValue,
    ParamValue,
    VocabOption,
)
from veupathdb_mcp.catalog import ParameterInfo

from strategist.domain.strategy.value_binding import bind_values
from strategist.services.strategies.pick_readings import default_reading


@pytest.mark.asyncio
async def test_every_option_of_a_large_vocabulary_is_named_with_its_separator() -> None:
    info = ParameterInfo(
        name="domain_typeahead",
        display_name="Specific Domain(s)",
        type="multi-pick-vocabulary",
        required=True,
        is_visible=True,
        site_set=False,
        help="",
        allowed_values=[
            VocabOption(value=f"PF{n:05d}", display=f"PF{n:05d}")
            for n in range(1, 2442)
        ],
    )

    async def _count(_params: Mapping[str, ParamValue]) -> int:
        return 4444

    [held] = bind_values(
        {info.name: MultiPickValue(values=["PF00001"])}, "default", [info]
    ).values()

    measured = await default_reading(_count, info.name, held, info, 37)

    assert [(m.kind, m.count, m.reading) for m in measured[:1]] == [
        ("loosest_bound", 4444, "all 2,441 options")
    ]
