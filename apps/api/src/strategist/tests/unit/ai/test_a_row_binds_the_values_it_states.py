from __future__ import annotations

import pytest
from pydantic_ai.exceptions import ModelRetry
from veupathdb.domain.strategy import CombineOp

from strategist.ai.single import rows
from strategist.ai.single.rows import FollowUpRowIn, suggest_next_steps
from strategist.domain.follow_ups import FollowUpRows
from strategist.platform.errors import SiteUnavailableError
from strategist.tests._support.run_context import lead_run_context
from strategist.tests.unit.ai._row_catalog import RowCatalog, install_row_catalog

_TAXON = "GenesByTaxon"
_ADD = FollowUpRowIn(
    label="Add the Plasmodium vivax P01 genes",
    kind="add_step",
    search_name=_TAXON,
    parameters={"organism": ["Plasmodium vivax P01"]},
    operator=CombineOp.UNION,
)


@pytest.fixture
def written(monkeypatch: pytest.MonkeyPatch) -> list[object]:
    payloads: list[object] = []
    monkeypatch.setattr(rows, "get_stream_writer", lambda: payloads.append)
    return payloads


@pytest.fixture(autouse=True)
def catalog(monkeypatch: pytest.MonkeyPatch) -> RowCatalog:
    return install_row_catalog(monkeypatch)


async def test_a_row_binds_its_values_as_stated_by_its_label() -> None:
    _, bound = await rows._bound(lead_run_context(), _ADD, _TAXON, {})

    assert [(b.source, b.basis) for b in bound.values()] == [("stated", _ADD.label)]


async def test_a_row_on_a_sheet_the_site_did_not_send_is_refused(
    written: list[object], catalog: RowCatalog
) -> None:
    catalog.unread.add(_TAXON)
    ctx = lead_run_context()

    with pytest.raises(SiteUnavailableError, match="GenesByTaxon did not arrive"):
        await suggest_next_steps(ctx, [_ADD], offer_finish=False)

    assert (ctx.deps.state.domain.follow_ups, written) == (FollowUpRows(), [])


async def test_a_row_on_a_search_the_site_does_not_list_is_retried(
    written: list[object], catalog: RowCatalog
) -> None:
    catalog.unlisted.add(_TAXON)
    ctx = lead_run_context()

    with pytest.raises(ModelRetry, match="plasmodb lists no search GenesByTaxon"):
        await suggest_next_steps(ctx, [_ADD], offer_finish=False)

    assert (ctx.deps.state.domain.follow_ups, written) == (FollowUpRows(), [])
