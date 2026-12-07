from __future__ import annotations

from decimal import Decimal

import pytest
from assistant_core.platform.types import PaidBy
from pydantic_ai.usage import RequestUsage

from strategist.tests._support.priced_runs import charged, metered_run, priced

_HAIKU = "anthropic:claude-haiku-5-5"
_ANTHROPIC = "https://api.anthropic.com"


async def test_each_haiku_request_is_charged_at_the_tier_its_own_prompt_reaches(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    requests = [
        priced(
            RequestUsage(input_tokens=tokens, output_tokens=1_000), _HAIKU, _ANTHROPIC
        )
        for tokens in (80_000, 80_000, 150_000)
    ]

    meter = await metered_run(_HAIKU, requests)

    assert [r.cost for r in requests] == [
        Decimal("0.0085"),
        Decimal("0.0085"),
        Decimal("0.0775"),
    ]
    assert await charged(monkeypatch, meter) == [
        (81_000, Decimal("0.0085"), PaidBy.DEPLOYMENT),
        (81_000, Decimal("0.0085"), PaidBy.DEPLOYMENT),
        (151_000, Decimal("0.0775"), PaidBy.DEPLOYMENT),
    ]
