from __future__ import annotations

from collections.abc import Mapping

import pytest
from veupathdb.domain import SearchContext
from veupathdb.domain.parameters import ParamValue
from veupathdb.wdk import get_wdk_client, search_turn
from veupathdb_mcp.catalog import ValidatedParams

from strategist.domain.strategy.operational_spec import Criterion
from strategist.services.strategies import reading_check
from strategist.services.strategies.reading_check import site_spelling
from strategist.tests._support.site_sends import SITE, line_held_for, served_site

_SEARCH = "GenesByTextSearch"
_REPORT = f"/record-types/transcript/searches/{_SEARCH}/reports/standard"
_CRITERION = Criterion.model_validate(
    {
        "id": "c_text",
        "text": "kinases",
        "searchName": _SEARCH,
        "recordClass": "transcript",
    }
)


async def _validated(
    search: SearchContext,
    *,
    stated: Mapping[str, ParamValue],
    context: object,
    callbacks: object,
    about: object,
) -> ValidatedParams:
    del context, callbacks, about
    await get_wdk_client(SITE).post(
        f"/record-types/{search.record_type}/searches/{search.search_name}"
        "/reports/standard",
        json={},
    )
    return ValidatedParams(params=dict(stated))


@pytest.fixture(autouse=True)
def _the_site_checks(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(reading_check, "validate_parameters", _validated)
    monkeypatch.setattr(reading_check, "CHECK_BUDGET_SECONDS", 0.5)


async def _spelled() -> str | None:
    return await site_spelling(
        SITE, "transcript", _CRITERION, "text_expression", "kinase", {}
    )


async def test_a_check_that_waits_in_the_turns_line_past_its_budget_is_read() -> None:
    with served_site() as site, search_turn() as turn:
        held = await line_held_for(turn, 1.0)
        spelled = await _spelled()

    assert (spelled, held.done(), site.sent) == ("kinase", True, [f"POST {_REPORT}"])


async def test_a_check_the_site_answers_past_its_budget_is_unanswered() -> None:
    with served_site(answers_in=60.0) as site:
        spelled = await _spelled()

    assert (spelled, site.sent) == (None, [f"POST {_REPORT}"])
