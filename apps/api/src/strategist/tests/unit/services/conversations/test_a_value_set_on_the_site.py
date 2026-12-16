"""A value moved on VEuPathDB reaches the stored graph before anything else.

The count refresh reads the strategy on the site under the write lock, so a
count is stored beside the value it counts.
"""

from __future__ import annotations

import pytest
from veupathdb.domain.parameters import NumberValue
from veupathdb.domain.strategy import CombineOp

from strategist.services.conversations import strategy_ops
from strategist.services.strategies.context import StrategyMutationContext
from strategist.tests.unit.services.conversations._site_edit_doubles import (
    EXPORT,
    JOIN,
    SCORE,
    TAXON,
    WDK,
    install_the_site,
    join_params,
    refresh,
    the_site,
)

pytestmark = pytest.mark.unrecorded_searches("GenesByExportPred")


class TestAValueSetOnTheSite:
    async def test_the_refresh_stores_the_sites_value_beside_its_count(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        repo = install_the_site(monkeypatch, the_site())

        await refresh(repo)

        assert (repo.value(EXPORT, SCORE), repo.stored.step_counts) == (
            NumberValue(value=12),
            {EXPORT: 85, TAXON: 5000, JOIN: 2},
        )

    async def test_a_value_the_site_holds_in_the_stored_form_is_left_alone(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        repo = install_the_site(monkeypatch, the_site(score="10"))
        before = repo.stored.root.model_copy(deep=True)

        await refresh(repo)

        assert repo.stored.root == before

    async def test_an_operator_flipped_on_the_site_is_stored(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        site = the_site(score="10")
        site["steps"][str(WDK[JOIN])]["searchConfig"]["parameters"] = join_params(
            "UNION"
        )
        repo = install_the_site(monkeypatch, site)

        await refresh(repo)

        assert repo.stored.root.operator is CombineOp.UNION


class TestTheRefreshDefersTheGeneSetRefreshOnlyWhenTheSiteMoved:
    async def test_a_moved_value_defers_one_refresh_and_a_still_site_none(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        deferred: list[str] = []

        async def _defer(deps: StrategyMutationContext) -> None:
            deferred.append(deps.site_id)

        monkeypatch.setattr(strategy_ops, "defer_the_gene_set_refresh", _defer)
        moved = install_the_site(monkeypatch, the_site())
        await refresh(moved)
        still = install_the_site(monkeypatch, the_site(score="10"))
        await refresh(still)

        assert deferred == ["plasmodb"]
