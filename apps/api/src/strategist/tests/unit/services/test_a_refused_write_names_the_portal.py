from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock

import pytest
from veupathdb.domain.strategy import StepKind, StrategyStep
from veupathdb.wdk import WDKSearchResponse, get_strategy_api
from veupathdb_mcp import catalog
from veupathdb_mcp.catalog import ValidatedParams
from veupathdb_mcp.embeddings import SemanticIndexUnavailableError

from strategist.domain.strategy.build_outcome import StepPushFailure
from strategist.services.site_routes import portal_route_sentence
from strategist.services.strategies import commit_tree
from strategist.services.strategies.step_push_planner import (
    CreateAction,
    StepPushPlan,
)
from strategist.services.strategies.sync_state import WDKSyncState
from strategist.tests._support.qa_recording import client_recording
from strategist.tests._support.refused_organism import refusal_naming

_ORTHOLOGS = WDKSearchResponse.model_validate(
    client_recording("search_genes_by_orthologs").json_body()
).search_data
_TOXO = "Toxoplasma gondii ME49"
_REFUSAL = refusal_naming("organism", _TOXO)
_SAID = f"organism has no entry {_TOXO!r}. Candidates: Plasmodium vivax P01."


async def _refuses_the_organism(*_args: Any, **_kwargs: Any) -> ValidatedParams:
    raise _REFUSAL


async def _commit_the_transform(
    monkeypatch: pytest.MonkeyPatch, holders: AsyncMock
) -> list[StepPushFailure]:
    monkeypatch.setattr(commit_tree, "validate_parameters", _refuses_the_organism)
    monkeypatch.setattr(
        catalog, "read_search_definition", AsyncMock(return_value=_ORTHOLOGS)
    )
    monkeypatch.setattr(catalog, "sites_holding_organism", holders)
    steps = {
        "step_l": StrategyStep(
            id="step_l",
            kind=StepKind.SEARCH,
            search_name="GenesByTaxon",
            record_class="transcript",
        ),
        "step_t": StrategyStep(
            id="step_t",
            kind=StepKind.TRANSFORM,
            search_name="GenesByOrthologs",
            record_class="transcript",
            primary_input_id="step_l",
        ),
    }
    run = commit_tree._Commit(
        get_strategy_api("plasmodb"), "plasmodb", steps, WDKSyncState(), {}, {}, {}
    )

    await run.validate(
        [StepPushPlan(step_id="step_t", action=CreateAction(), reason="new")]
    )

    return run.failures


async def test_a_refused_transform_names_the_portal(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    failures = await _commit_the_transform(
        monkeypatch, AsyncMock(return_value=["toxodb"])
    )

    assert failures == [
        StepPushFailure(
            step_id="step_t",
            search_name="GenesByOrthologs",
            error=(
                f"{_SAID} Transform by Orthology on plasmodb reaches Haemoproteidae "
                "and Plasmodiidae; a transform to Toxoplasma gondii ME49 runs on the "
                "VEuPathDB portal, where one strategy holds both organisms. "
                f"{portal_route_sentence('plasmodb')}"
            ),
            wdk_status=422,
        )
    ]


async def test_an_organism_no_other_site_holds_keeps_the_bare_refusal(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    failures = await _commit_the_transform(
        monkeypatch, AsyncMock(return_value=["plasmodb"])
    )

    assert [f.error for f in failures] == [_SAID]


async def test_an_index_that_does_not_answer_keeps_the_bare_refusal(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    down = AsyncMock(side_effect=SemanticIndexUnavailableError("store down"))

    failures = await _commit_the_transform(monkeypatch, down)

    assert [f.error for f in failures] == [_SAID]
