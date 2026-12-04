from __future__ import annotations

import json

from veupathdb.domain.parameters import StringValue
from veupathdb.domain.strategy import StepKind, StrategyStep

from strategist.ai.lead.case_memory import collect_case_candidates
from strategist.domain.strategy.build_outcome import BuiltCounts
from strategist.domain.strategy.session import StrategyGraph
from strategist.tests.unit.ai.lead.conftest import pipeline_state

_SEARCH = "GroupsByPhyleticPattern"
_TYPED = "APIC>=1T AND MAMM=0T"


def _graph() -> StrategyGraph:
    graph = StrategyGraph("g1", "groups", "orthomcl")
    graph.steps = {
        "c_more": StrategyStep(
            id="c_more",
            kind=StepKind.SEARCH,
            search_name=_SEARCH,
            parameters={"phyletic_expression": StringValue(value=_TYPED)},
        )
    }
    graph.recompute_roots()
    return graph


def test_a_case_records_a_typed_expression_as_written() -> None:
    state = pipeline_state(
        "orthomcl", user_prompt="groups with apicomplexan but no mammal proteins"
    )

    [(value, _)] = collect_case_candidates(
        state,
        graph=_graph(),
        counts=BuiltCounts(by_step={"c_more": 3896}, root_id="c_more"),
    )

    assert value.content["steps"] == [
        {"search_name": _SEARCH, "params": {"phyletic_expression": _TYPED}}
    ]
    assert "expr:" not in json.dumps(value.content)
