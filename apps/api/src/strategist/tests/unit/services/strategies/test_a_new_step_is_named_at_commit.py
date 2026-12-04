from __future__ import annotations

import pytest
from veupathdb.domain.parameters import SinglePickValue
from veupathdb.domain.strategy import StrategyStepNode
from veupathdb_mcp.catalog import ResolveContext

from strategist.ai.tools.standalone.stated_typing import StatedStepNode, typed_tree
from strategist.domain.strategy.operations import ReplaceStrategyOp
from strategist.domain.strategy.session import StrategyGraph, StrategySession
from strategist.services.strategies.commit import apply_operations_and_commit
from strategist.services.strategies.context import StrategyMutationContext
from strategist.services.strategies.spec_build import build_strategy_from_spec
from strategist.tests._support.record_classes import recorded_searches
from strategist.tests._support.recorded_searches import serve_recorded_definitions
from strategist.tests.unit.ai.tools._strategy_edit_stubs import install_stub_api

_PERCENTILE = "GenesByRNASeqpfal3D7_Gomez-Diaz_asexual_stages_ebi_rnaSeq_RSRCPercentile"
_PERCENTILE_NAME = (
    "P. falciparum 3D7 Asexual blood stages, salivary gland sporozoite and "
    "midgut oocyst transcriptomes RNA-Seq (percentile): all"
)


def _session() -> StrategySession:
    graph = StrategyGraph("g1", "Expression", "plasmodb")
    graph.record_type = "transcript"
    session = StrategySession(site_id="plasmodb")
    session.graph = graph
    return session


async def _built(session: StrategySession, stated: StatedStepNode) -> StrategyGraph:
    root = await typed_tree(ResolveContext(site_id="plasmodb"), stated)
    await build_strategy_from_spec(
        deps=StrategyMutationContext(site_id="plasmodb", strategy_session=session),
        root=root,
    )
    graph = session.get_graph(None)
    assert graph is not None
    return graph


async def test_a_typed_build_stores_its_search_step_under_the_searchs_name(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    install_stub_api(monkeypatch)
    serve_recorded_definitions(monkeypatch, list(recorded_searches().values()))
    stated = StatedStepNode(
        id="step_p",
        search_name=_PERCENTILE,
        parameters={"protein_coding_only": "no"},
    )

    graph = await _built(_session(), stated)

    assert graph.steps["step_p"].display_name == _PERCENTILE_NAME


async def test_a_name_the_model_gave_is_kept(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    install_stub_api(monkeypatch)
    serve_recorded_definitions(monkeypatch, list(recorded_searches().values()))
    stated = StatedStepNode(
        id="step_p",
        search_name=_PERCENTILE,
        parameters={"protein_coding_only": "no"},
        display_name="Blood-stage expression",
    )

    graph = await _built(_session(), stated)

    assert graph.steps["step_p"].display_name == "Blood-stage expression"


async def test_an_edit_names_the_step_it_adds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    install_stub_api(monkeypatch)
    serve_recorded_definitions(monkeypatch, list(recorded_searches().values()))
    session = _session()
    added = StrategyStepNode(
        id="step_p",
        search_name=_PERCENTILE,
        parameters={"protein_coding_only": SinglePickValue(value="no")},
    )

    await apply_operations_and_commit(
        deps=StrategyMutationContext(site_id="plasmodb", strategy_session=session),
        ops=[ReplaceStrategyOp(root=added, name="Expression")],
    )

    graph = session.get_graph(None)
    assert graph is not None
    assert graph.steps["step_p"].display_name == _PERCENTILE_NAME
