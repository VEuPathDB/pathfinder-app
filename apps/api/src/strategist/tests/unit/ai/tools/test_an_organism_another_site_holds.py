"""An organism the transform cannot reach, held on another site, earns the portal
route: a new conversation on the portal, never a site switch."""

from __future__ import annotations

from strategist.services.site_routes import portal_route_sentence


def test_the_portal_link_stays_under_the_base_path() -> None:
    sentence = portal_route_sentence("plasmodb")

    assert (
        "(https://qa.veupathdb.org/veupathdb.qa/app/strategist/conversation)"
        in sentence
    )
