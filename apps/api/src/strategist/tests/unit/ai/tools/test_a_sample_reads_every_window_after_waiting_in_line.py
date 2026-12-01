from __future__ import annotations

import asyncio
import json
from collections.abc import Iterator

import httpx
import pytest
import respx
from pydantic_ai import ToolFailed
from veupathdb.auth_context import veupathdb_auth_token_ctx
from veupathdb.wdk import SearchTurn, get_site, get_wdk_client, search_turn

from strategist.ai.tools.standalone import results
from strategist.ai.tools.standalone._sample_page import StepSample
from strategist.domain.strategy.session import StrategySession
from strategist.tests._support.tool_returns import returned

from .conftest import agent_run_context

SITE = "plasmodb"
STEP = 227421610
SEED = "227421610:a1f7573c4ce2d1f3"
TOTAL = 116


@pytest.fixture
def signed_in() -> Iterator[None]:
    reset = veupathdb_auth_token_ctx.set("a-registered-token")
    yield
    veupathdb_auth_token_ctx.reset(reset)


def _record(offset: int) -> dict[str, object]:
    gene = f"PF3D7_{offset:07d}"
    return {
        "displayName": gene,
        "id": [{"name": "source_id", "value": f"{gene}.1"}],
        "attributes": {"gene_source_id": gene},
    }


async def _hold(turn: SearchTurn, seconds: float) -> None:
    async with turn.line(get_wdk_client(SITE).site_id):
        await asyncio.sleep(seconds)


class _Site:
    def __init__(
        self, turn: SearchTurn, *, held_for: float = 0.0, answers_in: float = 0.0
    ) -> None:
        self.turn = turn
        self.held_for = held_for
        self.answers_in = answers_in
        self.offsets: list[int] = []
        self.holders: list[asyncio.Task[None]] = []

    async def answer(self, request: httpx.Request) -> httpx.Response:
        page = json.loads(request.content)["reportConfig"]["pagination"]
        self.offsets.append(page["offset"])
        if page["numRecords"] == 0:
            self.holders.append(asyncio.create_task(_hold(self.turn, self.held_for)))
            await asyncio.sleep(0)
            return httpx.Response(
                200, json={"meta": {"totalCount": TOTAL}, "records": []}
            )
        await asyncio.sleep(self.answers_in)
        return httpx.Response(
            200,
            json={
                "meta": {"totalCount": TOTAL, "attributes": ["gene_source_id"]},
                "records": [_record(page["offset"])],
            },
        )


def _served(
    monkeypatch: pytest.MonkeyPatch, router: respx.MockRouter, site: _Site
) -> None:
    async def read_as(session: StrategySession, wdk_step_id: int) -> tuple[str, None]:
        del session, wdk_step_id
        return "transcript", None

    async def selected(
        site_id: str, record_type: str, graph: object, *, own_search: str | None
    ) -> list[str]:
        del site_id, record_type, graph, own_search
        return []

    monkeypatch.setattr(results, "read_as", read_as)
    monkeypatch.setattr(results, "sample_attributes", selected)
    monkeypatch.setattr(results, "step_sample_seed", lambda session, step: SEED)
    monkeypatch.setattr(results, "READ_DEADLINE_SECONDS", 0.5)
    base = get_site(SITE).service_url
    router.get(f"{get_site(SITE).web_base_url}/app").mock(
        return_value=httpx.Response(200)
    )
    router.get(f"{base}/users/current").mock(
        return_value=httpx.Response(200, json={"id": 1000000104, "isGuest": False})
    )
    router.post(url__regex=rf".*/steps/{STEP}/reports/standard$").mock(
        side_effect=site.answer
    )


@pytest.mark.usefixtures("signed_in")
async def test_a_window_that_waits_in_line_past_the_budget_is_still_read(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with respx.mock(assert_all_mocked=True) as router, search_turn() as turn:
        site = _Site(turn, held_for=1.0)
        _served(monkeypatch, router, site)
        sample = await results.get_sample_records(agent_run_context(), STEP, limit=2)

    assert (
        site.offsets,
        [holder.done() for holder in site.holders],
        [record["id"] for record in returned(sample, StepSample).records],
    ) == ([0, 50, 70], [True], ["PF3D7_0000050", "PF3D7_0000070"])


@pytest.mark.usefixtures("signed_in")
async def test_a_window_the_site_answers_past_the_budget_fails_the_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with respx.mock(assert_all_mocked=True) as router, search_turn() as turn:
        site = _Site(turn, answers_in=5.0)
        _served(monkeypatch, router, site)
        with pytest.raises(ToolFailed) as failed:
            await results.get_sample_records(agent_run_context(), STEP, limit=2)

    assert (site.offsets, failed.value.message) == (
        [0, 50],
        (
            "get_sample_records got no answer from the site (no answer within "
            f"0.5 s for step {STEP}). Nothing was read and the strategy is "
            "unchanged. Say that the site did not answer this read, and answer "
            "from what the turn already holds."
        ),
    )
