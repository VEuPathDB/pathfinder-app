"""An organism vocabulary read that finds no entry for the organism says which
site holds it and links a new conversation there and on VEuPathDB."""

from __future__ import annotations

import asyncio
from collections.abc import Collection
from unittest.mock import AsyncMock

import pytest
from veupathdb.domain.parameters import PhrasingMatch, VocabLookup
from veupathdb.wdk import WDKSearch, WDKSearchResponse
from veupathdb_mcp import catalog
from veupathdb_mcp.catalog import OrganismHolders, ParameterInfo

from strategist.ai.tools.standalone import catalog_discovery
from strategist.platform.config import get_settings
from strategist.services.site_routes import route_links_into
from strategist.services.strategies import organism_elsewhere
from strategist.tests._support.qa_recording import client_recording
from strategist.tests._support.recorded_searches import suite_search
from strategist.tests.unit.ai.tools.conftest import agent_run_context

_ORTHOLOGS = WDKSearchResponse.model_validate(
    client_recording("search_genes_by_orthologs").json_body()
).search_data
_TAXON = suite_search("search_genes_by_taxon")
_FALCIPARUM = "Plasmodium falciparum 3D7"
_TOXO = "Toxoplasma gondii ME49"
_PLASMODB = "https://qa.plasmodb.org/plasmo.qa/app/strategist/conversation"
_TOXODB = "https://qa.toxodb.org/toxo.qa/app/strategist/conversation"
_VEUPATHDB = "https://qa.veupathdb.org/veupathdb.qa/app/strategist/conversation"


def _organism_read(
    term: str | list[str],
    matches: list[PhrasingMatch],
    *,
    organism_param: bool = True,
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
        vocab_lookup=VocabLookup(
            terms=[term] if isinstance(term, str) else term, matches=matches
        ),
    )


async def _read(
    monkeypatch: pytest.MonkeyPatch,
    site_id: str,
    answer: ParameterInfo,
    holders: AsyncMock,
    search: WDKSearch = _TAXON,
) -> tuple[ParameterInfo, list[str]]:
    async def _listed(_site_id: str, names: Collection[str]) -> dict[str, str]:
        return dict.fromkeys(names, "transcript")

    monkeypatch.setattr(
        catalog_discovery, "read_parameter_options", AsyncMock(return_value=answer)
    )
    monkeypatch.setattr(catalog, "sites_holding_organism", holders)
    monkeypatch.setattr(organism_elsewhere, "search_record_types", _listed)
    monkeypatch.setattr(
        catalog, "read_search_definition", AsyncMock(return_value=search)
    )
    links: list[str] = []
    with route_links_into(links):
        returned = await catalog_discovery.get_parameter_options(
            agent_run_context(site_id=site_id),
            search_name=search.url_segment,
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
            f"{_FALCIPARUM} is on PlasmoDB. Open [a new conversation on PlasmoDB]"
            f"({_PLASMODB}) or [one on VEuPathDB]({_VEUPATHDB}), which holds the "
            "genes of every genomics site. This conversation stays on VectorBase. "
            "Save the result there as a gene set, and a conversation on "
            "VectorBase can start from its VectorBase genes."
        ),
        [_PLASMODB, _VEUPATHDB],
    )


async def test_an_organism_plasmodb_does_not_hold_names_toxodb(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    read, links = await _read(
        monkeypatch,
        "plasmodb",
        _organism_read(_TOXO, []),
        AsyncMock(return_value=OrganismHolders(sites=["toxodb"])),
    )

    assert read.note is not None
    assert read.note.startswith(
        f"{_TOXO} is on ToxoDB. Open [a new conversation on ToxoDB]({_TOXODB})"
    )
    assert "both organisms" not in read.note
    assert links == [_TOXODB, _VEUPATHDB]


async def test_a_transform_read_says_veupathdb_holds_both_organisms(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    read, links = await _read(
        monkeypatch,
        "plasmodb",
        _organism_read(_TOXO, []),
        AsyncMock(return_value=OrganismHolders(sites=["toxodb"])),
        _ORTHOLOGS,
    )

    assert (read.note, links) == (
        (
            f"{_TOXO} is on ToxoDB. Open [a new conversation on ToxoDB]({_TOXODB}) "
            f"or [one on VEuPathDB]({_VEUPATHDB}), which holds the genes of every "
            "genomics site, so one strategy there holds both organisms. This "
            "conversation stays on PlasmoDB. Save the result there as a gene set, "
            "and a conversation on PlasmoDB can start from its PlasmoDB genes."
        ),
        [_TOXODB, _VEUPATHDB],
    )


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

    assert links == [_TOXODB, _VEUPATHDB]
    assert read.note is not None
    assert read.note.startswith(
        f"{_TOXO} is on ToxoDB; CryptoDB did not answer, so it was not checked. "
        f"Open [a new conversation on ToxoDB]({_TOXODB})"
    )


async def test_veupathdb_reads_no_other_site(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    holders = AsyncMock(return_value=OrganismHolders(sites=["toxodb"]))

    read, links = await _read(
        monkeypatch, "veupathdb", _organism_read(_TOXO, []), holders
    )

    assert (read.note, links, holders.await_count) == (None, [], 0)


_GONDII = "Toxoplasma gondii"
_STAYS = (
    "This conversation stays on PlasmoDB. Save the result there as a gene set, "
    "and a conversation on PlasmoDB can start from its PlasmoDB genes."
)


def _held_by_term(answers: dict[str, OrganismHolders]) -> AsyncMock:
    async def _holders(organism: str, *, budget_seconds: float) -> OrganismHolders:
        del budget_seconds
        return answers[organism]

    return AsyncMock(side_effect=_holders)


async def test_every_phrasing_is_answered_past_one_that_was_not_read(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    holders = _held_by_term(
        {
            _GONDII: OrganismHolders(unanswered=["cryptodb"]),
            _TOXO: OrganismHolders(sites=["toxodb"]),
        }
    )

    read, links = await _read(
        monkeypatch, "plasmodb", _organism_read([_GONDII, _TOXO], []), holders
    )

    assert (read.note, links) == (
        (
            f"Which site holds {_GONDII} was not read: CryptoDB did not answer. "
            f"{_TOXO} is on ToxoDB. Open [a new conversation on ToxoDB]({_TOXODB}) "
            f"or [one on VEuPathDB]({_VEUPATHDB}), which holds the genes of every "
            f"genomics site. {_STAYS}"
        ),
        [_TOXODB, _VEUPATHDB],
    )


async def test_every_phrasing_that_was_not_read_says_so(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    holders = _held_by_term(
        {
            _GONDII: OrganismHolders(unanswered=["cryptodb"]),
            _TOXO: OrganismHolders(unanswered=["toxodb"]),
        }
    )

    read, links = await _read(
        monkeypatch, "plasmodb", _organism_read([_GONDII, _TOXO], []), holders
    )

    assert (read.note, links) == (
        (
            f"Which site holds {_GONDII} was not read: CryptoDB did not answer. "
            f"Which site holds {_TOXO} was not read: ToxoDB did not answer."
        ),
        [],
    )


async def test_the_phrasings_are_read_at_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    started = asyncio.Barrier(2)

    async def _holders(organism: str, *, budget_seconds: float) -> OrganismHolders:
        del organism, budget_seconds
        async with asyncio.timeout(1):
            await started.wait()
        return OrganismHolders(sites=["toxodb"])

    read, _ = await _read(
        monkeypatch,
        "plasmodb",
        _organism_read([_GONDII, _TOXO], []),
        AsyncMock(side_effect=_holders),
    )

    assert read.note is not None
    assert read.note.startswith(f"{_GONDII} is on ToxoDB. {_TOXO} is on ToxoDB. ")
