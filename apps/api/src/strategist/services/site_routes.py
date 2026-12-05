"""The sentence that sends a request to a new conversation on the sites that hold it."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from contextvars import ContextVar

from veupathdb.wdk import get_site, get_site_router

from strategist.domain.listed_names import joined
from strategist.services.site_pages import strategist_page_url

_route_links: ContextVar[list[str] | None] = ContextVar("route_links", default=None)


@contextmanager
def route_links_into(links: list[str]) -> Iterator[None]:
    token = _route_links.set(links)
    try:
        yield
    finally:
        _route_links.reset(token)


def portal_site_id() -> str:
    return next(site.id for site in get_site_router().list_sites() if site.is_portal)


def new_conversation_url(site_id: str) -> str:
    return f"{strategist_page_url(get_site(site_id))}/conversation"


def _routed(url: str) -> str:
    links = _route_links.get()
    if links is not None and url not in links:
        links.append(url)
    return url


def _together(organisms: int) -> str:
    match organisms:
        case 0 | 1:
            return ""
        case 2:
            return ", so one strategy there holds both organisms"
        case _:
            return f", so one strategy there holds all {organisms} organisms"


def site_route_sentence(site_id: str, holders: Sequence[str], organisms: int) -> str:
    portal = portal_site_id()
    offered = [s for s in dict.fromkeys(holders) if s not in (site_id, portal)]
    if site_id != portal:
        offered.append(portal)
    opened = [
        f"[{'one' if index else 'a new conversation'} on {get_site(site).name}]"
        f"({_routed(new_conversation_url(site))})"
        for index, site in enumerate(offered)
    ]
    held = (
        f", which holds the genes of every genomics site{_together(organisms)}"
        if site_id != portal
        else ""
    )
    here = get_site(site_id).name
    return (
        f"Open {joined(opened, 'or')}{held}. This conversation stays on {here}. "
        f"Save the result there as a gene set, and a conversation on {here} can "
        f"start from its {here} genes."
    )


def other_site_names(site_id: str) -> dict[str, str]:
    return {
        site.id: site.name
        for site in get_site_router().list_sites()
        if site.id != site_id
    }


def row_route_refusal(site_id: str, named: str) -> str:
    here = get_site(site_id).name
    return (
        f"A row runs in this conversation on {here}, so a click cannot open "
        f"{get_site(named).name}. Name the route in the reply instead: "
        f"{site_route_sentence(site_id, [named], 1)}"
    )
