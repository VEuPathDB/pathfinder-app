from __future__ import annotations

from unittest.mock import AsyncMock

import pytest
from veupathdb_mcp import catalog
from veupathdb_mcp.catalog import SearchMatch

from strategist.ai.agents.state import AgentToolState
from strategist.ai.tools.standalone.catalog import search_for_searches
from strategist.domain.strategy.strategy_check import UnavailableCriterion
from strategist.tests.unit.ai.tools.conftest import (
    agent_run_context,
    serve_no_other_sites,
)


def _serve(monkeypatch: pytest.MonkeyPatch, *matches: SearchMatch) -> None:
    monkeypatch.setattr(
        catalog, "search_for_searches", AsyncMock(return_value=list(matches))
    )
    serve_no_other_sites(monkeypatch)


def _signal(similarity: float | None) -> SearchMatch:
    return SearchMatch(
        name="GenesWithSignalPeptide",
        display_name="Signal Peptide",
        description="Find genes by Signal Peptide",
        record_type="transcript",
        relevance=1.0,
        semantic_similarity=similarity,
    )


async def _lookup(state: AgentToolState, criterion: str | None) -> None:
    await search_for_searches(
        agent_run_context(site_id="piroplasmadb", agent_state=state),
        query="GPI anchor",
        record_type="transcript",
        criterion=criterion,
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("matches", [(), (_signal(0.2),)])
async def test_a_lookup_with_no_fitting_search_records_the_criterion(
    monkeypatch: pytest.MonkeyPatch, matches: tuple[SearchMatch, ...]
) -> None:
    _serve(monkeypatch, *matches)
    state = AgentToolState()

    await _lookup(state, "GPI anchor")

    assert state.unavailable_criteria.listed() == [
        UnavailableCriterion(
            criterion="GPI anchor", query="GPI anchor", reason="no_search"
        )
    ]


@pytest.mark.asyncio
async def test_a_lookup_without_a_criterion_records_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _serve(monkeypatch)
    state = AgentToolState()

    await _lookup(state, None)

    assert state.unavailable_criteria.listed() == []


@pytest.mark.asyncio
@pytest.mark.parametrize("similarity", [0.6, None])
async def test_a_lookup_that_finds_a_close_or_unscored_search_records_nothing(
    monkeypatch: pytest.MonkeyPatch, similarity: float | None
) -> None:
    _serve(monkeypatch, _signal(similarity))
    state = AgentToolState()

    await _lookup(state, "GPI anchor")

    assert state.unavailable_criteria.listed() == []
