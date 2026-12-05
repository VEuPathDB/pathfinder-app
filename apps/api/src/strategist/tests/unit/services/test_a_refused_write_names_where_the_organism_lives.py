from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any
from unittest.mock import AsyncMock

import pytest
from veupathdb.domain.strategy import StepKind, StrategyStep
from veupathdb.errors import ValidationError
from veupathdb.wdk import WDKSearchResponse, get_strategy_api
from veupathdb_mcp import catalog
from veupathdb_mcp.catalog import OrganismHolders, ValidatedParams

from strategist.domain.strategy.build_outcome import StepPushFailure
from strategist.services.site_routes import (
    new_conversation_url,
    portal_site_id,
    route_links_into,
    site_route_sentence,
)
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


def _refusing(refusal: ValidationError) -> Callable[..., Awaitable[ValidatedParams]]:
    async def refuse(*_args: Any, **_kwargs: Any) -> ValidatedParams:
        raise refusal

    return refuse


async def _commit_the_transform(
    monkeypatch: pytest.MonkeyPatch,
    holders: AsyncMock,
    refusal: ValidationError = _REFUSAL,
    definition: AsyncMock | None = None,
) -> list[StepPushFailure]:
    monkeypatch.setattr(commit_tree, "validate_parameters", _refusing(refusal))
    monkeypatch.setattr(
        catalog,
        "read_search_definition",
        definition or AsyncMock(return_value=_ORTHOLOGS),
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


async def test_a_refused_transform_names_where_the_organism_lives(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    failures = await _commit_the_transform(
        monkeypatch, AsyncMock(return_value=OrganismHolders(sites=["toxodb"]))
    )

    assert failures == [
        StepPushFailure(
            step_id="step_t",
            search_name="GenesByOrthologs",
            error=(
                f"{_SAID} Transform by Orthology on PlasmoDB reaches Haemoproteidae "
                f"and Plasmodiidae. {_TOXO} is on ToxoDB. "
                f"{site_route_sentence('plasmodb', ['toxodb'], organisms=2)}"
            ),
            wdk_status=422,
        )
    ]


async def test_an_organism_no_other_site_holds_keeps_the_bare_refusal(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    failures = await _commit_the_transform(
        monkeypatch, AsyncMock(return_value=OrganismHolders(sites=["plasmodb"]))
    )

    assert [f.error for f in failures] == [_SAID]


async def test_a_site_that_does_not_answer_is_named_in_the_refusal(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    down = AsyncMock(return_value=OrganismHolders(unanswered=["toxodb"]))

    failures = await _commit_the_transform(monkeypatch, down)

    said = (
        f"{_SAID} Transform by Orthology on PlasmoDB reaches Haemoproteidae and "
        f"Plasmodiidae. Which site holds {_TOXO} was not read: ToxoDB did not answer."
    )
    assert [f.error for f in failures] == [said]


async def test_a_refusal_that_names_no_value_reads_no_definition(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    definition = AsyncMock(return_value=_ORTHOLOGS)
    holders = AsyncMock(return_value=OrganismHolders(sites=["toxodb"]))
    bare = ValidationError(title="Invalid parameter value", detail=_SAID, errors=[])

    failures = await _commit_the_transform(monkeypatch, holders, bare, definition)

    assert [f.error for f in failures] == [_SAID]
    definition.assert_not_awaited()
    holders.assert_not_awaited()


async def test_a_refused_transform_vouches_for_its_links(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    links: list[str] = []

    with route_links_into(links):
        await _commit_the_transform(
            monkeypatch, AsyncMock(return_value=OrganismHolders(sites=["toxodb"]))
        )

    assert links == [
        new_conversation_url("toxodb"),
        new_conversation_url(portal_site_id()),
    ]


async def test_a_bare_refusal_vouches_for_no_link(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    links: list[str] = []

    with route_links_into(links):
        await _commit_the_transform(
            monkeypatch, AsyncMock(return_value=OrganismHolders(sites=["plasmodb"]))
        )

    assert links == []


async def test_a_refusal_names_the_holder_when_another_site_did_not_answer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    failures = await _commit_the_transform(
        monkeypatch,
        AsyncMock(
            return_value=OrganismHolders(sites=["toxodb"], unanswered=["cryptodb"])
        ),
    )

    said = (
        f"{_SAID} Transform by Orthology on PlasmoDB reaches Haemoproteidae and "
        f"Plasmodiidae. {_TOXO} is on ToxoDB; CryptoDB did not answer, so it was "
        f"not checked. {site_route_sentence('plasmodb', ['toxodb'], organisms=2)}"
    )
    assert [f.error for f in failures] == [said]
