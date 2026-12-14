"""The own-site answer is the list's prefix, and other sites' experiments follow it."""

from __future__ import annotations

from collections.abc import Sequence
from unittest.mock import AsyncMock

import pytest
from assistant_core.platform.types import JSONObject
from pydantic import BaseModel, Field
from veupathdb_mcp import catalog
from veupathdb_mcp.catalog import ExperimentMatch, SearchMatch
from veupathdb_mcp.embeddings import SemanticIndexUnavailableError

from strategist.ai.agents.state import AgentToolState
from strategist.ai.tools.standalone.catalog import search_for_searches
from strategist.tests._support.experiment_cards import CRYPTO, TOXO
from strategist.tests._support.tool_returns import returned
from strategist.tests.unit.ai.tools.conftest import agent_run_context, summary_of

_QUERY = "sporozoite RNA-Seq time course"
_NOTE = (
    "Datasets on other VEuPathDB sites (for reference or orthology context). None "
    "can be bound on plasmodb. Each one's condition, stage or organism can be "
    "named in a search on plasmodb."
)


class _Shown(BaseModel):
    dataset_id: str = Field(alias="datasetId")


class _Block(BaseModel):
    experiments: list[_Shown]


class _OtherSites(BaseModel):
    other_sites: _Block = Field(alias="otherSites")


def _match(name: str, display_name: str, similarity: float) -> SearchMatch:
    return SearchMatch(
        name=name,
        display_name=display_name,
        description=f"Find genes by {display_name}",
        record_type="transcript",
        relevance=1.0,
        semantic_similarity=similarity,
    )


_OWN = [
    _match("GenesByRNASeqpfal3D7_Su_strand_specific_RSRC", "Sporozoite RNA-Seq", 0.61),
    _match("GenesByExportPred", "Exported Protein", 0.42),
]


def _serve(
    monkeypatch: pytest.MonkeyPatch, elsewhere: Sequence[ExperimentMatch]
) -> AsyncMock:
    monkeypatch.setattr(catalog, "search_for_searches", AsyncMock(return_value=_OWN))
    ranked = AsyncMock(return_value=list(elsewhere))
    monkeypatch.setattr(catalog, "rank_experiments_elsewhere", ranked)
    monkeypatch.setattr(catalog, "get_raw_searches", AsyncMock(return_value=[]))
    return ranked


async def _answer(state: AgentToolState) -> list[JSONObject]:
    ctx = agent_run_context(agent_state=state)
    return returned(
        await search_for_searches(ctx, query=_QUERY, record_type="transcript"),
        list[JSONObject],
    )


async def _own_site_answer(monkeypatch: pytest.MonkeyPatch) -> list[JSONObject]:
    _serve(monkeypatch, [])
    return await _answer(AgentToolState())


@pytest.mark.asyncio
async def test_the_own_site_list_is_the_prefix_and_other_sites_follow(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    today = await _own_site_answer(monkeypatch)
    ranked = _serve(monkeypatch, [CRYPTO, TOXO])

    answer = await _answer(AgentToolState())

    ranked.assert_awaited_once_with("plasmodb", _QUERY)
    assert answer[: len(today)] == today
    assert answer[len(today) :] == [
        {
            "otherSites": {
                "note": _NOTE,
                "experiments": [
                    {
                        "site": "cryptodb",
                        "datasetId": "DS_63b0de882c",
                        "similarity": 0.52,
                        "line": (
                            "Cryptosporidium parvum Iowa II | RNASeq | "
                            "Transcriptome of 48 hours in vitro infection "
                            "(Isaza et al.)"
                        ),
                        "name": "Transcriptome of 48 hours in vitro infection",
                        "organism": "Cryptosporidium parvum Iowa II",
                        "assay": "RNASeq",
                        "attribution": "Isaza et al.",
                    },
                    {
                        "site": "toxodb",
                        "datasetId": "DS_0d220fc0c6",
                        "similarity": 0.41,
                        "line": (
                            "Toxoplasma gondii ME49 | RNASeq | Mouse brain "
                            "bradyzoite transcriptomes at 28, 90, 120 days post "
                            "infection (Garfoot et al.)"
                        ),
                        "name": (
                            "Mouse brain bradyzoite transcriptomes at 28, 90, "
                            "120 days post infection"
                        ),
                        "organism": "Toxoplasma gondii ME49",
                        "assay": "RNASeq",
                        "attribution": "Garfoot et al.",
                    },
                ],
            }
        }
    ]


@pytest.mark.asyncio
async def test_a_dataset_shown_once_is_not_shown_by_the_next_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    today = await _own_site_answer(monkeypatch)
    state = AgentToolState()
    _serve(monkeypatch, [CRYPTO])
    await _answer(state)
    _serve(monkeypatch, [TOXO, CRYPTO])

    answer = await _answer(state)

    assert len(answer) == len(today) + 1
    block = _OtherSites.model_validate(answer[-1]).other_sites
    assert [shown.dataset_id for shown in block.experiments] == ["DS_0d220fc0c6"]
    assert list(state.elsewhere) == ["DS_63b0de882c", "DS_0d220fc0c6"]


@pytest.mark.asyncio
async def test_a_pass_that_saw_every_ranked_dataset_answers_as_today(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    today = await _own_site_answer(monkeypatch)
    state = AgentToolState()
    _serve(monkeypatch, [CRYPTO])
    await _answer(state)

    assert await _answer(state) == today


@pytest.mark.asyncio
async def test_an_unavailable_index_says_other_sites_were_not_read(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    today = await _own_site_answer(monkeypatch)
    monkeypatch.setattr(
        catalog,
        "rank_experiments_elsewhere",
        AsyncMock(side_effect=SemanticIndexUnavailableError("store down")),
    )
    state = AgentToolState()

    assert await _answer(state) == [
        *today,
        {
            "otherSites": {
                "note": "Other sites not read: the search index did not answer.",
                "experiments": [],
            }
        },
    ]
    assert state.elsewhere == {}


@pytest.mark.asyncio
async def test_the_summary_names_the_goal_and_counts_the_others(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _serve(monkeypatch, [CRYPTO, TOXO])
    ctx = agent_run_context(agent_state=AgentToolState())

    chunk = summary_of(
        await search_for_searches(
            ctx,
            query=_QUERY,
            record_type="transcript",
            criterion="sporozoite expression",
        )
    )

    assert (chunk.data["action"], chunk.data["result"]) == (
        "Searched catalog: sporozoite expression",
        "2 searches; 2 related datasets on 2 other sites",
    )


@pytest.mark.asyncio
async def test_one_other_site_is_counted_in_the_singular(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _serve(monkeypatch, [CRYPTO])
    ctx = agent_run_context(agent_state=AgentToolState())

    chunk = summary_of(
        await search_for_searches(ctx, query=_QUERY, record_type="transcript")
    )

    assert (chunk.data["action"], chunk.data["result"]) == (
        "Searched available searches",
        "2 searches; 1 related dataset on 1 other site",
    )
