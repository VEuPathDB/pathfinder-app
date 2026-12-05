from __future__ import annotations

import pytest
from veupathdb.domain import SearchContext
from veupathdb.domain.parameters import SinglePickValue
from veupathdb.domain.strategy import StrategyStepNode
from veupathdb.errors import WDKError
from veupathdb.wdk import WDKSearchResponse

from strategist.ai.single import rows
from strategist.ai.single.rows import FollowUpRowIn, suggest_next_steps
from strategist.ai.tools.standalone.stated_typing import StatedStepNode, typed_tree
from strategist.domain.strategy.expression_handles import StatedContext
from strategist.domain.strategy.operations import (
    ReplaceStrategyOp,
    UpdateStepParamsOp,
)
from strategist.domain.strategy.session import StrategyGraph, StrategySession
from strategist.services.strategies import sheet_params
from strategist.services.strategies.commit import apply_operations_and_commit
from strategist.services.strategies.context import StrategyMutationContext
from strategist.services.strategies.tree_build import build_the_tree
from strategist.tests._support.record_classes import recorded_searches
from strategist.tests._support.recorded_searches import serve_recorded_definitions
from strategist.tests._support.run_context import lead_run_context
from strategist.tests.unit.ai.tools._strategy_edit_stubs import install_stub_api

_PERCENTILE = "GenesByRNASeqpfal3D7_Gomez-Diaz_asexual_stages_ebi_rnaSeq_RSRCPercentile"
_PERCENTILE_HEAD = (
    "P. falciparum 3D7 Asexual blood stages, salivary gland sporozoite and "
    "midgut oocyst transcriptomes RNA-Seq (percentile)"
)
_PERCENTILE_NAME = f"{_PERCENTILE_HEAD}: all"


@pytest.fixture(autouse=True)
def _site(monkeypatch: pytest.MonkeyPatch) -> None:
    install_stub_api(monkeypatch)
    serve_recorded_definitions(monkeypatch, list(recorded_searches().values()))


def _session() -> StrategySession:
    graph = StrategyGraph("g1", "Expression", "plasmodb")
    graph.record_type = "transcript"
    session = StrategySession(site_id="plasmodb")
    session.graph = graph
    return session


def _deps(session: StrategySession) -> StrategyMutationContext:
    return StrategyMutationContext(site_id="plasmodb", strategy_session=session)


def _graph(session: StrategySession) -> StrategyGraph:
    graph = session.get_graph(None)
    assert graph is not None
    return graph


def _percentile(display_name: str | None = None) -> StrategyStepNode:
    return StrategyStepNode(
        id="step_p",
        search_name=_PERCENTILE,
        parameters={"protein_coding_only": SinglePickValue(value="no")},
        display_name=display_name,
    )


async def _built(session: StrategySession, stated: StatedStepNode) -> StrategyGraph:
    root = await typed_tree(StatedContext(site_id="plasmodb"), stated)
    await build_the_tree(deps=_deps(session), root=root)
    return _graph(session)


def _stated(display_name: str | None = None) -> StatedStepNode:
    return StatedStepNode(
        id="step_p",
        search_name=_PERCENTILE,
        parameters={"protein_coding_only": "no"},
        display_name=display_name,
    )


async def test_a_typed_build_stores_its_search_step_under_the_searchs_name() -> None:
    graph = await _built(_session(), _stated())

    assert graph.steps["step_p"].display_name == _PERCENTILE_NAME


async def test_a_name_the_model_gave_is_kept() -> None:
    graph = await _built(_session(), _stated("Blood-stage expression"))

    assert graph.steps["step_p"].display_name == "Blood-stage expression"


async def test_an_edit_names_the_step_it_adds() -> None:
    session = _session()

    await apply_operations_and_commit(
        deps=_deps(session),
        ops=[ReplaceStrategyOp(root=_percentile(), name="Expression")],
    )

    assert _graph(session).steps["step_p"].display_name == _PERCENTILE_NAME


@pytest.mark.parametrize(
    ("given", "shown"),
    [(None, _PERCENTILE_HEAD), ("Blood-stage expression", "Blood-stage expression")],
)
async def test_a_value_change_drops_its_label_from_a_name_the_commit_gave(
    given: str | None, shown: str
) -> None:
    session = _session()
    await apply_operations_and_commit(
        deps=_deps(session),
        ops=[ReplaceStrategyOp(root=_percentile(given), name="Expression")],
    )

    await apply_operations_and_commit(
        deps=_deps(session),
        ops=[
            UpdateStepParamsOp(
                step_id="step_p",
                parameters={"protein_coding_only": SinglePickValue(value="yes")},
            )
        ],
    )

    assert _graph(session).steps["step_p"].display_name == shown


async def test_a_sheet_the_site_does_not_answer_refuses_the_commit_and_changes_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session = _session()
    await apply_operations_and_commit(
        deps=_deps(session),
        ops=[ReplaceStrategyOp(root=_percentile(), name="Expression")],
    )
    before = {sid: s.display_name for sid, s in _graph(session).steps.items()}

    async def _unanswered(
        ctx: SearchContext, **_kw: object
    ) -> tuple[WDKSearchResponse, str]:
        msg = f"{ctx.search_name}: Service Unavailable"
        raise WDKError(msg, 503)

    monkeypatch.setattr(sheet_params, "fetch_search_details", _unanswered)
    added = StrategyStepNode(id="step_t", search_name="GenesByTaxon")

    with pytest.raises(WDKError, match="Service Unavailable"):
        await apply_operations_and_commit(
            deps=_deps(session),
            ops=[ReplaceStrategyOp(root=added, name="Organism")],
        )

    assert {sid: s.display_name for sid, s in _graph(session).steps.items()} == before


async def test_a_change_row_names_a_built_step_as_the_panel_does(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(rows, "get_stream_writer", lambda: lambda _chunk: None)
    session = _session()
    graph = await _built(session, _stated())
    shown = graph.steps["step_p"].display_label
    words = f"Set Minimum expression percentile to 90 on {shown}"
    change = FollowUpRowIn(
        label=words,
        kind="change_value",
        target_step_id="step_p",
        parameters={"min_expression_percentile": "90"},
    )

    ctx = lead_run_context(strategy_session=session)
    await suggest_next_steps(ctx, [change], ["Why these genes?"], offer_finish=False)

    assert (
        shown,
        [row.action_words for row in ctx.deps.state.domain.follow_ups.rows],
    ) == (
        _PERCENTILE_NAME,
        [words, None],
    )
