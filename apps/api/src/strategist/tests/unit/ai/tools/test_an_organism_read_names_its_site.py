"""An organism vocabulary read that finds no entry for the organism says which
site holds it and links a new conversation there and on VEuPathDB."""

from __future__ import annotations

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
from strategist.tests._support.organism_holders import held_as, held_by_name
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
    monkeypatch.setattr(catalog, "sites_holding_organisms", holders)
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
    holders = held_as(OrganismHolders(sites=["plasmodb"]))

    read, links = await _read(
        monkeypatch, "vectorbase", _organism_read(_FALCIPARUM, []), holders
    )

    holders.assert_awaited_once_with(
        [_FALCIPARUM], budget_seconds=get_settings().site_preload_timeout_seconds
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
        held_as(OrganismHolders(sites=["toxodb"])),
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
        held_as(OrganismHolders(sites=["toxodb"])),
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
    holders = held_as(OrganismHolders(sites=["plasmodb"]))

    read, links = await _read(
        monkeypatch, "plasmodb", _organism_read(_FALCIPARUM, [held]), holders
    )

    assert (read.note, links, holders.await_count) == (None, [], 0)


async def test_a_parameter_that_is_not_an_organism_reads_no_other_site(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    holders = held_as(OrganismHolders(sites=["toxodb"]))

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
        held_as(OrganismHolders(sites=["plasmodb"])),
    )

    assert (read.note, links) == (None, [])


async def test_a_site_that_does_not_answer_says_the_site_was_not_read(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    read, links = await _read(
        monkeypatch,
        "plasmodb",
        _organism_read(_TOXO, []),
        held_as(OrganismHolders(unanswered=["toxodb"])),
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
        held_as(OrganismHolders(sites=["toxodb"], unanswered=["cryptodb"])),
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
    holders = held_as(OrganismHolders(sites=["toxodb"]))

    read, links = await _read(
        monkeypatch, "veupathdb", _organism_read(_TOXO, []), holders
    )

    assert (read.note, links, holders.await_count) == (None, [], 0)


_GONDII = "Toxoplasma gondii"
_STAYS = (
    "This conversation stays on PlasmoDB. Save the result there as a gene set, "
    "and a conversation on PlasmoDB can start from its PlasmoDB genes."
)


async def test_every_phrasing_is_answered_past_one_that_was_not_read(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    holders = held_by_name(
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
    holders = held_by_name(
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


async def test_every_phrasing_is_read_in_one_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    holders = held_as(OrganismHolders(sites=["toxodb"]))

    read, _ = await _read(
        monkeypatch, "plasmodb", _organism_read([_GONDII, _TOXO], []), holders
    )

    holders.assert_awaited_once_with(
        [_GONDII, _TOXO],
        budget_seconds=get_settings().site_preload_timeout_seconds,
    )
    assert read.note is not None
    assert read.note.startswith(f"{_GONDII} is on ToxoDB. {_TOXO} is on ToxoDB. ")


_PROFILE = WDKSearchResponse.model_validate(
    client_recording("search_genes_by_ortholog_pattern").json_body()
).search_data


async def test_an_organism_the_profile_search_names_is_found_here(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _definition(_site_id: str, _record_type: str, name: str) -> WDKSearch:
        return _PROFILE if name == _PROFILE.url_segment else _ORTHOLOGS

    elsewhere, _links = await _read(
        monkeypatch,
        "plasmodb",
        _organism_read(_TOXO, []),
        held_as(OrganismHolders(sites=["toxodb"])),
        _ORTHOLOGS,
    )
    monkeypatch.setattr(catalog, "read_search_definition", _definition)
    links: list[str] = []
    with route_links_into(links):
        returned = await catalog_discovery.get_parameter_options(
            agent_run_context(site_id="plasmodb"),
            search_name=_ORTHOLOGS.url_segment,
            parameter_id="organism",
            record_type="transcript",
            query=[_TOXO],
        )

    assert isinstance(returned.return_value, ParameterInfo)
    assert (returned.return_value.note, links) == (
        (
            f"Orthology Phylogenetic Profile on PlasmoDB names {_TOXO} (tgon), so "
            "PlasmoDB genes with or without orthologs in it are found on PlasmoDB. "
            f"{elsewhere.note}"
        ),
        [_TOXODB, _VEUPATHDB],
    )
