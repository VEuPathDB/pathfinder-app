from __future__ import annotations

from unittest.mock import AsyncMock

import pytest
import veupathdb_mcp.catalog
from veupathdb.domain.parameters import StringValue
from veupathdb.domain.strategy import CombineOp
from veupathdb_mcp.catalog import SearchMatch

from strategist.ai.single import rows
from strategist.ai.single.rows import FollowUpRowIn, suggest_next_steps
from strategist.domain.follow_ups import FollowUpRows
from strategist.domain.strategy.session import StrategySession
from strategist.platform.errors import SiteUnavailableError
from strategist.platform.refusals import ProblemsRefusal
from strategist.tests._support.eda_subset_search_doubles import PHENOTYPE_SUBSET_SEARCH
from strategist.tests._support.run_context import lead_run_context
from strategist.tests.unit.ai._row_catalog import RowCatalog, install_row_catalog
from strategist.tests.unit.ai._single_turns import held_strategy
from strategist.tests.unit.ai.tools._strategy_edit_stubs import (
    combine,
    leaf,
    session_with,
)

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


async def test_a_row_binds_its_values_as_chosen_by_its_label() -> None:
    _, bound = await rows._bound(lead_run_context(), _ADD, _TAXON, {})

    assert [(b.source, b.basis) for b in bound.values()] == [("chosen", _ADD.label)]


async def test_a_row_on_a_sheet_the_site_did_not_send_is_refused(
    written: list[object], catalog: RowCatalog
) -> None:
    catalog.unread.add(_TAXON)
    ctx = lead_run_context(strategy_session=held_strategy())

    with pytest.raises(SiteUnavailableError, match="GenesByTaxon did not arrive"):
        await suggest_next_steps(ctx, [_ADD], ["Why these genes?"], offer_finish=False)

    assert (ctx.deps.state.domain.follow_ups, written) == (FollowUpRows(), [])


async def test_a_row_on_a_search_the_site_does_not_list_names_the_listed_ones(
    written: list[object], catalog: RowCatalog, monkeypatch: pytest.MonkeyPatch
) -> None:
    catalog.unlisted.add("ExportPred")
    found = SearchMatch(
        name="GenesByExportPrediction",
        display_name="Exported Protein Prediction",
        description="",
        record_type="transcript",
    )
    monkeypatch.setattr(
        veupathdb_mcp.catalog,
        "search_for_searches",
        AsyncMock(return_value=[found]),
    )
    row = _ADD.model_copy(update={"search_name": "ExportPred", "parameters": {}})
    ctx = lead_run_context(strategy_session=held_strategy())

    with pytest.raises(ProblemsRefusal) as refused:
        await suggest_next_steps(ctx, [row], ["Why these genes?"], offer_finish=False)

    assert (
        "finds: GenesByExportPrediction (Exported Protein Prediction)"
        in str(refused.value),
        ctx.deps.state.domain.follow_ups,
        written,
    ) == (True, FollowUpRows(), [])


_INVENTED = '{"studyId":"DS_fbbd1a2e9b","displayName":"x"}'
_PLACED = (
    f"{PHENOTYPE_SUBSET_SEARCH} reads a study analysis document, and Strategist "
    "writes that document from the conversation's open analysis. Place the "
    "analysis's genes in the strategy with export_study_subset or export_de_genes, "
    "or recut an export the strategy holds with placement replace."
)


def _held_export() -> StrategySession:
    export = leaf(
        "e",
        {"eda_analysis_spec": StringValue(value=_INVENTED)},
        search_name=PHENOTYPE_SUBSET_SEARCH,
    )
    return session_with(combine("c", leaf("a"), export), {"a": 1, "e": 2, "c": 3})


@pytest.mark.parametrize(
    "row",
    [
        FollowUpRowIn(
            label="Use the analysis genes instead",
            kind="replace_step",
            search_name=PHENOTYPE_SUBSET_SEARCH,
            parameters={"eda_analysis_spec": _INVENTED},
            target_step_id="a",
        ),
        FollowUpRowIn(
            label="Recut the analysis",
            kind="change_value",
            parameters={"eda_analysis_spec": _INVENTED},
            target_step_id="e",
        ),
    ],
)
async def test_a_row_that_writes_an_analysis_document_is_refused_at_offer(
    written: list[object], row: FollowUpRowIn
) -> None:
    ctx = lead_run_context(strategy_session=_held_export())

    with pytest.raises(ProblemsRefusal) as refused:
        await suggest_next_steps(ctx, [row], ["Why these genes?"], offer_finish=False)

    assert (
        [p.sentence for p in refused.value.problems.found],
        ctx.deps.state.domain.follow_ups,
        written,
    ) == ([_PLACED], FollowUpRows(), [])
