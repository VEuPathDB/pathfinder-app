"""An organism another site holds earns a link to a new conversation on that site,
and one on VEuPathDB, which holds the genes of every genomics site."""

from __future__ import annotations

from strategist.services.site_routes import route_links_into, site_route_sentence

_TOXODB = "https://qa.toxodb.org/toxo.qa/app/strategist/conversation"
_CRYPTODB = "https://qa.cryptodb.org/cryptodb.qa/app/strategist/conversation"
_VEUPATHDB = "https://qa.veupathdb.org/veupathdb.qa/app/strategist/conversation"
_STAYS = (
    "This conversation stays on PlasmoDB. Save the result there as a gene set, "
    "and a conversation on PlasmoDB can start from its PlasmoDB genes."
)


def test_one_organism_links_the_site_that_holds_it_and_veupathdb() -> None:
    links: list[str] = []

    with route_links_into(links):
        sentence = site_route_sentence("plasmodb", ["toxodb"], organisms=1)

    assert (sentence, links) == (
        (
            f"Open [a new conversation on ToxoDB]({_TOXODB}) or [one on VEuPathDB]"
            f"({_VEUPATHDB}), which holds the genes of every genomics site. {_STAYS}"
        ),
        [_TOXODB, _VEUPATHDB],
    )


def test_two_organisms_are_held_together_on_veupathdb() -> None:
    sentence = site_route_sentence("plasmodb", ["toxodb"], organisms=2)

    assert sentence == (
        f"Open [a new conversation on ToxoDB]({_TOXODB}) or [one on VEuPathDB]"
        f"({_VEUPATHDB}), which holds the genes of every genomics site, so one "
        f"strategy there holds both organisms. {_STAYS}"
    )


def test_every_site_that_holds_an_organism_is_linked_once() -> None:
    links: list[str] = []

    with route_links_into(links):
        sentence = site_route_sentence(
            "plasmodb", ["toxodb", "cryptodb", "toxodb"], organisms=3
        )

    assert (sentence, links) == (
        (
            f"Open [a new conversation on ToxoDB]({_TOXODB}), [one on CryptoDB]"
            f"({_CRYPTODB}) or [one on VEuPathDB]({_VEUPATHDB}), which holds the "
            "genes of every genomics site, so one strategy there holds all 3 "
            f"organisms. {_STAYS}"
        ),
        [_TOXODB, _CRYPTODB, _VEUPATHDB],
    )


def test_veupathdb_links_only_the_site_that_holds_the_organism() -> None:
    links: list[str] = []

    with route_links_into(links):
        sentence = site_route_sentence("veupathdb", ["toxodb"], organisms=2)

    assert (sentence, links) == (
        (
            f"Open [a new conversation on ToxoDB]({_TOXODB}). This conversation "
            "stays on VEuPathDB. Save the result there as a gene set, and a "
            "conversation on VEuPathDB can start from its VEuPathDB genes."
        ),
        [_TOXODB],
    )
