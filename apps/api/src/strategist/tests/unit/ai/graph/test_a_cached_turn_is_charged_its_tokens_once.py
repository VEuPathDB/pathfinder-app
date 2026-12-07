from __future__ import annotations

from decimal import Decimal

import pytest
from assistant_core.platform.types import PaidBy
from pydantic_ai.usage import RequestUsage

from strategist.tests._support.priced_runs import charged, metered_run, priced

_LUNA = "openai:gpt-6-luna"
_OPENAI = "https://api.openai.com/v1/"

_CALLS = (
    (30_603, 30_388, 0, 179),
    (34_011, 33_272, 0, 92),
    (34_181, 534, 33_272, 121),
    (34_476, 295, 33_806, 215),
)


def _request(
    input_tokens: int, cache_write: int, cache_read: int, output_tokens: int
) -> RequestUsage:
    return priced(
        RequestUsage(
            input_tokens=input_tokens,
            cache_write_tokens=cache_write,
            cache_read_tokens=cache_read,
            output_tokens=output_tokens,
        ),
        _LUNA,
        _OPENAI,
    )


async def test_cache_tokens_inside_the_input_are_not_charged_again(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    meter = await metered_run(_LUNA, [_request(*call) for call in _CALLS])

    rows = await charged(monkeypatch, meter)

    assert len(rows) == len(_CALLS)
    assert (
        sum(tokens for tokens, _, _ in rows),
        sum((cost for _, cost, _ in rows), Decimal(0)),
        {payer for _, _, payer in rows},
    ) == (133_878, Decimal("0.009205805"), {PaidBy.DEPLOYMENT})
