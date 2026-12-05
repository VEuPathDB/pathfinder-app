"""The sentence that sends a request to a new conversation on VEuPathDB."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

from veupathdb.wdk import get_site, get_site_router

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


def portal_conversation_url() -> str:
    return f"{strategist_page_url(get_site(portal_site_id()))}/conversation"


def _routed(url: str) -> str:
    links = _route_links.get()
    if links is not None and url not in links:
        links.append(url)
    return url


def portal_route_sentence(site_id: str) -> str:
    portal = get_site(portal_site_id()).name
    here = get_site(site_id).name
    return (
        f"{portal} holds the genes of every genomics site, so one strategy there "
        f"holds both organisms. [Open a new conversation there]"
        f"({_routed(portal_conversation_url())}); this conversation stays on "
        f"{here}. Save the result there as a gene set, and a conversation on "
        f"{here} can start from its {here} genes."
    )
