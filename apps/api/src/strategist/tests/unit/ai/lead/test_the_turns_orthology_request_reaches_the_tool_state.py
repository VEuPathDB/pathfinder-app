"""The dispatch reads the orthology shape of the thread's requirements into the
tool state, and a carry names its organism only for a transform the tree adds."""

from __future__ import annotations

from strategist.ai.graph.state import PipelineState
from strategist.ai.lead.dispatch_context import agent_deps_for
from strategist.domain.strategy.constraints import OrthologResult
from strategist.domain.strategy.operational_spec import (
    Criterion,
    OperationalSpec,
    SpecStructure,
    StructureNode,
)
from strategist.domain.strategy.orthology_request import OrthologyRequest
from strategist.tests.unit.ai.lead.conftest import lead_deps, pipeline_state
from strategist.tests.unit.domain.strategy._orthology import ortholog_requirement

_ME49 = "Toxoplasma gondii ME49"


def _stating(result: OrthologResult) -> PipelineState:
    state = pipeline_state("veupathdb", user_prompt="these genes")
    state.domain.requirements = [ortholog_requirement(_ME49, result=result)]
    return state


def test_the_threads_carry_reaches_the_tool_state() -> None:
    state = _stating("orthologs")

    tool_state = agent_deps_for(lead_deps(state), call_id="call_test").agent_state

    assert tool_state.orthology_request == OrthologyRequest(
        shape="transform", target=_ME49
    )
    assert tool_state.carried_to("c_to_me49") == _ME49


def test_a_transform_the_found_tree_holds_is_carried_nowhere() -> None:
    state = _stating("orthologs")
    state.domain.spec_before_dispatch = OperationalSpec(
        criteria=[Criterion(id="c_seed", text="seed"), Criterion(id="c_to", text="to")],
        structure=SpecStructure(
            root=StructureNode(
                kind="transform",
                criterion_id="c_to",
                inputs=[StructureNode(kind="leaf", criterion_id="c_seed")],
            )
        ),
    )

    tool_state = agent_deps_for(lead_deps(state), call_id="call_test").agent_state

    assert tool_state.carried_to("c_to") == ""
    assert tool_state.carried_to("c_to_me49") == _ME49


def test_a_kept_gene_carries_no_transform() -> None:
    state = _stating("source_genes")

    tool_state = agent_deps_for(lead_deps(state), call_id="call_test").agent_state

    assert tool_state.orthology_request == OrthologyRequest(
        shape="round_trip", target=_ME49
    )
    assert tool_state.carried_to("c_to_me49") == ""
