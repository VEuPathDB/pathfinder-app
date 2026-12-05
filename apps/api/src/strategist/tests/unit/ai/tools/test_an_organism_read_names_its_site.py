"""An organism vocabulary read that finds no entry for the organism says which
site holds it and links a new conversation on VEuPathDB."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest
from veupathdb.domain.parameters import PhrasingMatch, VocabLookup
from veupathdb_mcp import catalog
from veupathdb_mcp.catalog import OrganismHolders, ParameterInfo

from strategist.ai.tools.standalone import catalog_discovery
from strategist.platform.config import get_settings
from strategist.services.site_routes import route_links_into
from strategist.tests.unit.ai.tools.conftest import agent_run_context

_ORTHOLOGS = "GenesByOrthologs"
_FALCIPARUM = "Plasmodium falciparum 3D7"
_TOXO = "Toxoplasma gondii ME49"
_NEW_CONVERSATION = "https://qa.veupathdb.org/veupathdb.qa/app/strategist/conversation"


def _organism_read(
    term: str, matches: list[PhrasingMatch], *, organism_param: bool = True
) -> ParameterInfo:
    return ParameterInfo(
        name="organism",
        display_name="Organism",
        type="multi-pick-vocabulary",
        required=True,
        is_visible=True,
        organism_param=organism_param,
        site_set=False,
        help="Select organism(s) you wish to query against.",
        vocab_lookup=VocabLookup(terms=[term], matches=matches),
    )


async def _read(
    monkeypatch: pytest.MonkeyPatch,
    site_id: str,
    answer: ParameterInfo,
    holders: AsyncMock,
) -> tuple[ParameterInfo, list[str]]:
    monkeypatch.setattr(
        catalog_discovery, "read_parameter_options", AsyncMock(return_value=answer)
    )
    monkeypatch.setattr(catalog, "sites_holding_organism", holders)
    links: list[str] = []
    with route_links_into(links):
        returned = await catalog_discovery.get_parameter_options(
            agent_run_context(site_id=site_id),
            search_name=_ORTHOLOGS,
            parameter_id="organism",
            record_type="transcript",
            query=answer.vocab_lookup.terms if answer.vocab_lookup else None,
        )
    assert isinstance(returned.return_value, ParameterInfo)
    return returned.return_value, links


async def test_an_organism_vectorbase_does_not_hold_names_plasmodb(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    holders = AsyncMock(return_value=OrganismHolders(sites=["plasmodb"]))

    read, links = await _read(
        monkeypatch, "vectorbase", _organism_read(_FALCIPARUM, []), holders
    )

    holders.assert_awaited_once_with(
        _FALCIPARUM, budget_seconds=get_settings().site_preload_timeout_seconds
    )
    assert (read.note, links) == (
        (
            f"{_FALCIPARUM} is on PlasmoDB. VEuPathDB holds the genes of every "
            "genomics site, so one strategy there holds both organisms. [Open a "
            f"new conversation there]({_NEW_CONVERSATION}); this conversation "
            "stays on VectorBase. Save the result there as a gene set, and a "
            "conversation on VectorBase can start from its VectorBase genes."
        ),
        [_NEW_CONVERSATION],
    )


async def test_an_organism_plasmodb_does_not_hold_names_toxodb(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    read, _ = await _read(
        monkeypatch,
        "plasmodb",
        _organism_read(_TOXO, []),
        AsyncMock(return_value=OrganismHolders(sites=["toxodb"])),
    )

    assert read.note is not None
    assert read.note.startswith(f"{_TOXO} is on ToxoDB. VEuPathDB holds")


async def test_an_organism_the_site_holds_reads_no_other_site(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    held = PhrasingMatch(
        term=_FALCIPARUM,
        phrasing="plasmodium falciparum 3d7",
        reach="phrase",
        values=[_FALCIPARUM],
    )
    holders = AsyncMock(return_value=OrganismHolders(sites=["plasmodb"]))

    read, links = await _read(
        monkeypatch, "plasmodb", _organism_read(_FALCIPARUM, [held]), holders
    )

    assert (read.note, links, holders.await_count) == (None, [], 0)


async def test_a_parameter_that_is_not_an_organism_reads_no_other_site(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    holders = AsyncMock(return_value=OrganismHolders(sites=["toxodb"]))

    read, links = await _read(
        monkeypatch,
        "plasmodb",
        _organism_read(_TOXO, [], organism_param=False),
        holders,
    )

    assert (read.note, links, holders.await_count) == (None, [], 0)


async def test_an_organism_no_site_holds_has_no_route(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    read, links = await _read(
        monkeypatch,
        "plasmodb",
        _organism_read(_TOXO, []),
        AsyncMock(return_value=OrganismHolders(sites=["plasmodb"])),
    )

    assert (read.note, links) == (None, [])


async def test_a_site_that_does_not_answer_says_the_site_was_not_read(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    read, links = await _read(
        monkeypatch,
        "plasmodb",
        _organism_read(_TOXO, []),
        AsyncMock(return_value=OrganismHolders(unanswered=["toxodb"])),
    )

    assert (read.note, links) == (
        f"Which site holds {_TOXO} was not read: ToxoDB did not answer.",
        [],
    )


async def test_a_site_that_does_not_answer_leaves_the_others_answer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    read, links = await _read(
        monkeypatch,
        "plasmodb",
        _organism_read(_TOXO, []),
        AsyncMock(
            return_value=OrganismHolders(sites=["toxodb"], unanswered=["cryptodb"])
        ),
    )

    assert links == [_NEW_CONVERSATION]
    assert read.note is not None
    assert read.note.startswith(
        f"{_TOXO} is on ToxoDB; CryptoDB did not answer, so it was not checked. "
        "VEuPathDB holds"
    )


async def test_veupathdb_reads_no_other_site(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    holders = AsyncMock(return_value=OrganismHolders(sites=["toxodb"]))

    read, links = await _read(
        monkeypatch, "veupathdb", _organism_read(_TOXO, []), holders
    )

    assert (read.note, links, holders.await_count) == (None, [], 0)
