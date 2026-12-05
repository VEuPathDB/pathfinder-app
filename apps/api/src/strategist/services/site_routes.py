"""The sentence that sends a request to a new conversation on VEuPathDB."""

from __future__ import annotations

from veupathdb.wdk import get_site, get_site_router

from strategist.services.site_pages import strategist_page_url


def portal_site_id() -> str:
    return next(site.id for site in get_site_router().list_sites() if site.is_portal)


def portal_conversation_url() -> str:
    return f"{strategist_page_url(get_site(portal_site_id()))}/conversation"


def portal_route_sentence(site_id: str) -> str:
    portal = get_site(portal_site_id()).name
    here = get_site(site_id).name
    return (
        f"{portal} holds the genes of every genomics site, so one strategy there "
        f"holds both organisms. [Open a new conversation there]"
        f"({portal_conversation_url()}); this conversation stays on {here}. Save "
        f"the result there as a gene set, and a conversation on {here} can start "
        f"from its {here} genes."
    )
