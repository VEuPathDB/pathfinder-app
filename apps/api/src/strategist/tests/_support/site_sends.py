from __future__ import annotations

import asyncio
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field

import httpx
import respx
from pydantic import JsonValue
from veupathdb.auth_context import veupathdb_auth_token_ctx
from veupathdb.wdk import SearchTurn, get_site, get_wdk_client

SITE = "plasmodb"
USER_ID = 1000000104


@dataclass
class SiteSends:
    answers_in: float
    body: JsonValue
    service_path: str
    sent: list[str] = field(default_factory=list)

    async def answer(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path.removeprefix(self.service_path)
        self.sent.append(f"{request.method} {path}")
        await asyncio.sleep(self.answers_in)
        return httpx.Response(200, json=self.body)


@contextmanager
def served_site(
    *, answers_in: float = 0.0, body: JsonValue = None
) -> Iterator[SiteSends]:
    site = get_site(SITE)
    sends = SiteSends(
        answers_in=answers_in,
        body={} if body is None else body,
        service_path=httpx.URL(site.service_url).path,
    )
    reset = veupathdb_auth_token_ctx.set("a-registered-token")
    try:
        with respx.mock(assert_all_mocked=True, assert_all_called=False) as router:
            router.get(f"{site.web_base_url}/app").mock(
                return_value=httpx.Response(200)
            )
            router.get(f"{site.service_url}/users/current").mock(
                return_value=httpx.Response(200, json={"id": USER_ID, "isGuest": False})
            )
            router.route(url__startswith=site.service_url).mock(
                side_effect=sends.answer
            )
            yield sends
    finally:
        veupathdb_auth_token_ctx.reset(reset)


async def hold_the_line(turn: SearchTurn, seconds: float) -> None:
    async with turn.line(get_wdk_client(SITE).site_id):
        await asyncio.sleep(seconds)


async def line_held_for(turn: SearchTurn, seconds: float) -> asyncio.Task[None]:
    held = asyncio.create_task(hold_the_line(turn, seconds))
    await asyncio.sleep(0)
    return held
