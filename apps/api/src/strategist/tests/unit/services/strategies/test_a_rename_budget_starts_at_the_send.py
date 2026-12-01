from __future__ import annotations

import pytest
from veupathdb.wdk import get_wdk_client, search_turn

from strategist.domain.unread import Unread
from strategist.services.strategies import naming
from strategist.services.strategies.naming import NamedThread, put_the_name_on_wdk
from strategist.tests._support.site_sends import (
    SITE,
    USER_ID,
    line_held_for,
    served_site,
)

_STRATEGY = 9
_PATH = f"/users/{USER_ID}/strategies/{_STRATEGY}"
_NAMED = NamedThread(name="kinases", site_id=SITE, wdk_strategy_id=_STRATEGY)


class _SiteStrategies:
    async def update_strategy(self, strategy_id: int, *, name: str) -> None:
        client = get_wdk_client(SITE)
        path = f"/users/{USER_ID}/strategies/{strategy_id}"
        await client.patch(path, json={"name": name})
        await client.get(path)


@pytest.fixture(autouse=True)
def _the_site_strategies(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(naming, "get_strategy_api", lambda _site: _SiteStrategies())
    monkeypatch.setattr(naming, "WDK_RENAME_SECONDS", 0.5)


async def test_a_rename_that_waits_in_the_turns_line_past_its_budget_is_sent() -> None:
    with served_site() as site, search_turn() as turn:
        held = await line_held_for(turn, 1.0)
        refused = await put_the_name_on_wdk(_NAMED)

    assert (refused, held.done(), site.sent) == (
        None,
        True,
        [f"PATCH {_PATH}", f"GET {_PATH}"],
    )


async def test_a_rename_the_site_answers_past_its_budget_is_reported() -> None:
    with served_site(answers_in=60.0) as site:
        refused = await put_the_name_on_wdk(_NAMED)

    assert (refused, site.sent) == (
        Unread(reason="TimeoutError"),
        [f"PATCH {_PATH}"],
    )
