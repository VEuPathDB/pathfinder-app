from __future__ import annotations

from collections.abc import Generator

import pytest
from veupathdb.auth_context import veupathdb_auth_token_ctx
from veupathdb.domain.strategy import CombineOp

from strategist.ai.single.rows import FollowUpRowIn, suggest_next_steps
from strategist.domain.strategy.session import StrategyGraph, StrategySession
from strategist.platform.refusals import ProblemsRefusal
from strategist.tests._support.run_context import lead_run_context

pytestmark = [pytest.mark.live_wdk]

_SITE = "plasmodb"


@pytest.fixture
def registered(require_wdk_creds: str) -> Generator[None]:
    reset = veupathdb_auth_token_ctx.set(require_wdk_creds)
    try:
        yield
    finally:
        veupathdb_auth_token_ctx.reset(reset)


def _gene_strategy() -> StrategySession:
    session = StrategySession(site_id=_SITE)
    graph = StrategyGraph(graph_id="g1", name="Signal peptide", site_id=_SITE)
    graph.record_type = "transcript"
    session.graph = graph
    return session


@pytest.mark.usefixtures("registered")
async def test_a_row_naming_a_search_the_site_does_not_list_is_refused() -> None:
    row = FollowUpRowIn(
        label="Keep those with an exported protein prediction (ExportPred)",
        kind="add_step",
        search_name="ExportPred",
        operator=CombineOp.INTERSECT,
    )
    ctx = lead_run_context(site_id=_SITE, strategy_session=_gene_strategy())

    with pytest.raises(ProblemsRefusal) as refused:
        await suggest_next_steps(ctx, [row], ["Why these genes?"], offer_finish=False)

    assert str(refused.value).startswith(f"{_SITE} lists no search ExportPred (")
