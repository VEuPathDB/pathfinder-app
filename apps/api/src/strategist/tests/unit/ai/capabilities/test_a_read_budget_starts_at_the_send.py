from __future__ import annotations

import asyncio
from collections.abc import Iterator

import httpx
import pytest
import respx
from pydantic_ai import ToolFailed
from veupathdb.auth_context import veupathdb_auth_token_ctx
from veupathdb.wdk import VEuPathDBClient, get_site, search_turn

from strategist.ai.capabilities.site_reads import read_in_time

SITE = "plasmodb"
_REPORT = "/record-types/transcript/searches/GenesByTextSearch/reports/standard"
_ANSWER = {"meta": {"totalCount": 3}, "records": []}


@pytest.fixture
def signed_in() -> Iterator[None]:
    reset = veupathdb_auth_token_ctx.set("a-registered-token")
    yield
    veupathdb_auth_token_ctx.reset(reset)


def _site(router: respx.MockRouter, seconds: float) -> list[str]:
    sent: list[str] = []

    async def answer(request: httpx.Request) -> httpx.Response:
        sent.append(request.url.path)
        await asyncio.sleep(seconds)
        return httpx.Response(200, json=_ANSWER)

    router.get(f"{get_site(SITE).web_base_url}/app").mock(
        return_value=httpx.Response(200)
    )
    router.post(url__regex=r".*/reports/standard$").mock(side_effect=answer)
    return sent


def _client() -> VEuPathDBClient:
    return VEuPathDBClient(base_url=get_site(SITE).service_url, site_id=SITE)


async def _held(line: asyncio.Lock, seconds: float) -> None:
    async with line:
        await asyncio.sleep(seconds)


@pytest.mark.usefixtures("signed_in")
async def test_a_send_past_its_budget_is_one_failed_call() -> None:
    client = _client()
    with respx.mock(assert_all_mocked=True, assert_all_called=False) as router:
        sent = _site(router, 1.0)
        with pytest.raises(ToolFailed) as failed:
            await read_in_time(
                "get_sample_records",
                "step 42",
                lambda: client.post(_REPORT, json={}),
                budget_seconds=0.01,
            )

    assert ([path.endswith(_REPORT) for path in sent], str(failed.value)) == (
        [True],
        (
            "get_sample_records got no answer from the site (no answer within "
            "0.01 s for step 42). Nothing was read and the strategy is unchanged. "
            "Say that the site did not answer this read, and answer from what the "
            "turn already holds."
        ),
    )


@pytest.mark.usefixtures("signed_in")
async def test_time_in_the_turns_line_does_not_count_against_the_budget() -> None:
    client = _client()
    with respx.mock(assert_all_mocked=True) as router, search_turn() as turn:
        _site(router, 0.0)
        ahead = asyncio.create_task(_held(turn.line(SITE), 1.0))
        await asyncio.sleep(0)
        answer = await read_in_time(
            "get_sample_records",
            "step 42",
            lambda: client.post(_REPORT, json={}),
            budget_seconds=0.5,
        )

    assert (ahead.done(), answer) == (True, _ANSWER)
