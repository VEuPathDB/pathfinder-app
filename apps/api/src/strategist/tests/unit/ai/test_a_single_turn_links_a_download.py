from __future__ import annotations

import pytest
from pydantic_ai.exceptions import ModelRetry
from veupathdb_mcp.tool_payloads import StepDownloadUrl

from strategist.ai.tools.standalone import step_download
from strategist.ai.tools.standalone.step_download import get_download_url
from strategist.tests.unit.ai._single_turns import held_strategy, single_context

_URL = "https://qa.plasmodb.org/plasmo.qa/service/temporary-results/abc"


async def test_a_held_step_answers_its_download_link(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked: list[tuple[str, int, str]] = []

    async def _url(
        site_id: str, step_id: int, *, output_format: str, attributes: object
    ) -> str:
        del attributes
        asked.append((site_id, step_id, output_format))
        return _URL

    monkeypatch.setattr(step_download, "step_download_url", _url)
    ctx = single_context(held_strategy())

    answered = await get_download_url(ctx, 300, output_format="tab")

    assert answered.return_value == StepDownloadUrl(
        step_id=300, format="tab", download_url=_URL
    )
    assert asked == [("plasmodb", 300, "tab")]


async def test_a_step_the_strategy_does_not_hold_is_sent_back() -> None:
    with pytest.raises(ModelRetry):
        await get_download_url(single_context(held_strategy()), 999)
