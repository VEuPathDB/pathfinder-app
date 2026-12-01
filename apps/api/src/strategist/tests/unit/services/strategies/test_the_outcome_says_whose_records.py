"""The build a strategy leaves says whose genes its records are when a transform
carried them to another organism, and the ledger prints it."""

from __future__ import annotations

import pytest
from veupathdb.domain.parameters import MultiPickValue, SinglePickValue
from veupathdb.domain.strategy import StrategyStepNode, flatten_tree

from strategist.ai.lead import sub_agent_dispatch
from strategist.ai.lead.dispatch_context import agent_deps_for
from strategist.ai.lead.ledger_render import render_build_full
from strategist.ai.lead.ledger_sections import BuildSection
from strategist.domain.strategy.build_outcome import BuildOutcome
from strategist.domain.strategy.orthology import OrganismChange
from strategist.domain.strategy.session import StrategyGraph, StrategySession
from strategist.services.strategies import spec_build
from strategist.services.strategies.commit_tree import CommittedTree
from strategist.services.strategies.context import StrategyMutationContext
from strategist.services.strategies.graph_outcome import outcome_for_graph
from strategist.services.strategies.spec_build import build_strategy_from_spec
from strategist.services.strategies.sync_state import WDKSyncState
from strategist.tests._support.analysis_catalog import serve_the_catalog
from strategist.tests._support.wdk_write_stubs import no_stored_thread
from strategist.tests.unit.ai.lead.conftest import lead_deps, pipeline_state
from strategist.tests.unit.ai.tools._strategy_edit_stubs import install_stub_api

_SOURCE = "Plasmodium falciparum 3D7"
_TARGET = "Plasmodium vivax P01"
# The parameter plasmodb marks as the organism of each search of the carry.
_MARKS = {"GenesWithSignalPeptide": "organism", "GenesByOrthologs": "organism"}


def _graph(*organisms: str) -> StrategyGraph:
    """The seed, then one orthology transform per organism, in order."""
    node = StrategyStepNode(
        id="step_seed",
        search_name="GenesWithSignalPeptide",
        parameters={"organism": MultiPickValue(values=[_SOURCE])},
    )
    for index, organism in enumerate(organisms):
        node = StrategyStepNode(
            id=f"step_leg{index}",
            search_name="GenesByOrthologs",
            parameters={
                "organism": MultiPickValue(values=[organism]),
                "isSyntenic": SinglePickValue(value="no"),
            },
            primary_input=node,
        )
    graph = StrategyGraph(graph_id="g1", name="Orthologs", site_id="plasmodb")
    graph.record_type = "transcript"
    graph.steps = flatten_tree(node)
    graph.recompute_roots()
    return graph


def _outcome(graph: StrategyGraph) -> OrganismChange | None:
    return outcome_for_graph(
        graph=graph,
        sync_state=WDKSyncState(organism_params=_MARKS),
        failed_step_ids=[],
    ).organism_change


def test_a_carry_records_the_organism_of_the_records() -> None:
    assert _outcome(_graph(_TARGET)) == OrganismChange(
        seed=[_SOURCE], records=[_TARGET]
    )


def test_a_carry_there_and_back_and_a_seed_alone_record_no_change() -> None:
    assert (_outcome(_graph(_TARGET, _SOURCE)), _outcome(_graph())) == (None, None)


def test_the_ledger_prints_whose_records_they_are() -> None:
    graph = _graph(_TARGET)
    outcome = outcome_for_graph(
        graph=graph,
        sync_state=WDKSyncState(organism_params=_MARKS),
        failed_step_ids=[],
    )

    rendered = render_build_full(BuildSection(outcome=outcome))

    records = [line for line in rendered.splitlines() if line.startswith("- records")]
    assert records == [f"- records: {_TARGET} (the seed searched {_SOURCE})"]


async def test_a_build_of_a_carry_records_the_organism_of_the_records(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    install_stub_api(monkeypatch)
    serve_the_catalog(monkeypatch)

    async def _marks(*_args: object) -> dict[str, str]:
        return _MARKS

    monkeypatch.setattr(spec_build, "tree_organism_parameters", _marks)
    session = StrategySession(site_id="plasmodb")
    session.graph = StrategyGraph("g1", "Orthologs", "plasmodb")
    session.graph.record_type = "transcript"
    root = _graph(_TARGET).to_strategy_ast()
    assert root is not None

    outcome = await build_strategy_from_spec(
        deps=StrategyMutationContext(site_id="plasmodb", strategy_session=session),
        root=root.root,
    )

    assert outcome.organism_change == OrganismChange(seed=[_SOURCE], records=[_TARGET])


async def test_a_resync_after_recovery_reads_the_organism_of_the_tree_it_left(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _commit(*, sync_state: WDKSyncState, **_kwargs: object) -> CommittedTree:
        sync_state.organism_params = dict(_MARKS)
        return CommittedTree(
            pushed=[],
            failures=[],
            drafts=[],
            skipped=[],
            sync=None,
            record_type="transcript",
            held={},
            put=True,
        )

    monkeypatch.setattr(sub_agent_dispatch, "commit_tree", _commit)
    no_stored_thread(monkeypatch)
    session = StrategySession(site_id="plasmodb")
    session.graph = _graph(_TARGET)
    deps = lead_deps(pipeline_state(user_prompt="carry"), strategy_session=session)

    fresh = await sub_agent_dispatch._resync_outcome(
        agent_deps_for(deps, call_id="call_test"), BuildOutcome()
    )

    assert fresh.organism_change == OrganismChange(seed=[_SOURCE], records=[_TARGET])
