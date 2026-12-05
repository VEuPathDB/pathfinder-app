from __future__ import annotations

import pytest
from pydantic_ai.exceptions import ModelRetry

from strategist.ai.single import rows
from strategist.ai.single.rows import FollowUpRowIn, suggest_next_steps
from strategist.domain.strategy.session import StrategySession
from strategist.services.site_routes import route_links_into
from strategist.tests._support.run_context import lead_run_context

_PLASMODB = "https://qa.plasmodb.org/plasmo.qa/app/strategist/conversation"
_VEUPATHDB = "https://qa.veupathdb.org/veupathdb.qa/app/strategist/conversation"
_HERE = FollowUpRowIn(
    label="Build only the ME49 signal-peptide subset on ToxoDB", kind="other"
)


@pytest.fixture(autouse=True)
def _written(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(rows, "get_stream_writer", lambda: lambda _chunk: None)


async def test_a_row_that_names_another_site_is_refused_with_its_route() -> None:
    elsewhere = FollowUpRowIn(
        label=(
            "Check whether VEuPathDB's all-organisms site can support the "
            "cross-species ortholog query"
        ),
        kind="other",
    )
    ctx = lead_run_context(
        site_id="toxodb", strategy_session=StrategySession(site_id="toxodb")
    )
    links: list[str] = []

    with route_links_into(links), pytest.raises(ModelRetry) as refused:
        await suggest_next_steps(ctx, [elsewhere, _HERE], offer_finish=False)

    assert (str(refused.value), links) == (
        (
            "A row runs in this conversation on ToxoDB, so a click cannot open "
            "VEuPathDB. Name the route in the reply instead: Open [a new "
            f"conversation on VEuPathDB]({_VEUPATHDB}), which holds the genes of every "
            "genomics site. This conversation stays on ToxoDB. Save the result there as a gene set, and a conversation on "
            "ToxoDB can start from its ToxoDB genes."
        ),
        [_VEUPATHDB],
    )


async def test_a_component_site_is_routed_beside_veupathdb() -> None:
    elsewhere = FollowUpRowIn(label="Open PlasmoDB for the Pf genes", kind="other")
    ctx = lead_run_context(
        site_id="toxodb", strategy_session=StrategySession(site_id="toxodb")
    )
    links: list[str] = []

    with route_links_into(links), pytest.raises(ModelRetry):
        await suggest_next_steps(ctx, [elsewhere, _HERE], offer_finish=False)

    assert links == [_PLASMODB, _VEUPATHDB]


async def test_a_row_that_names_its_own_site_is_stored() -> None:
    ctx = lead_run_context(
        site_id="toxodb", strategy_session=StrategySession(site_id="toxodb")
    )
    other = FollowUpRowIn(label="Explain how the count was reached", kind="other")

    await suggest_next_steps(ctx, [_HERE, other], offer_finish=False)

    assert [row.label for row in ctx.deps.state.domain.follow_ups.rows] == [
        _HERE.label,
        other.label,
    ]
