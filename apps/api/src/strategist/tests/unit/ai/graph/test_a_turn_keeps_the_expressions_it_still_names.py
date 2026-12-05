from __future__ import annotations

from uuid import uuid4

import pytest
from assistant_core.graph.turn_state import DurableCall, PendingDurableCall
from langgraph.runtime import Runtime
from veupathdb.domain.parameters import PHYLETIC_EXPRESSION_PARAM
from veupathdb.domain.strategy import CombineOp

from strategist.ai.graph import nodes
from strategist.ai.graph.expression_store import held_by_handle
from strategist.ai.graph.state import PipelineState, StrategyDomainState
from strategist.domain.follow_ups import FollowUpRow, FollowUpRows
from strategist.domain.strategy.expression_handles import expression_handle
from strategist.tests._support.run_context import turn_runtime

_OFFERED = "pfal>=1 AND tgon=0"
_PARKED = "pfal=0 AND tgon>=1"
_SPENT = "pfal>=1 AND pviv>=1"


def _state() -> PipelineState:
    offered, parked = expression_handle(_OFFERED), expression_handle(_PARKED)
    row = FollowUpRow(
        id="r1",
        label="Keep those with a P. falciparum 3D7 protein and no T. gondii one",
        kind="add_step",
        search_name="GroupsByPhyleticPattern",
        parameters={PHYLETIC_EXPRESSION_PARAM: offered},
        operator=CombineOp.INTERSECT,
    )
    return PipelineState(
        conversation_id=uuid4(),
        user_id=uuid4(),
        site_id="orthomcl",
        mode="build",
        user_prompt="Which groups are in P. falciparum 3D7 only?",
        pending_durable_call=PendingDurableCall(
            phase="single",
            tool_call_id="c1",
            tool_name="run_control_tests_on_step",
            prior_messages_json=f'[{{"content": "wrote {parked}"}}]',
            durable_calls=[
                DurableCall(
                    tool_call_id="c1",
                    tool_name="run_control_tests_on_step",
                    task_id=uuid4(),
                    durable_tool_name="run_control_tests_on_step",
                )
            ],
        ),
        domain=StrategyDomainState(
            follow_ups=FollowUpRows().replaced_by([row]),
            written_expressions={
                offered: _OFFERED,
                parked: _PARKED,
                expression_handle(_SPENT): _SPENT,
            },
        ),
    )


def test_a_turn_keeps_only_the_expressions_a_row_or_a_parked_call_names() -> None:
    held = held_by_handle(_state())

    assert held.expressions == {
        expression_handle(_OFFERED): _OFFERED,
        expression_handle(_PARKED): _PARKED,
    }


async def _no_turn_message(**kwargs: object) -> None:
    del kwargs


async def test_the_end_of_a_turn_drops_the_expressions_nothing_names(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(nodes, "write_turn_message", _no_turn_message)

    ended = await nodes.finalize_turn_node(
        _state(), Runtime(context=turn_runtime(site_id="orthomcl"))
    )

    assert ended.update is not None
    domain = StrategyDomainState.model_validate(ended.update["domain"])
    assert sorted(domain.written_expressions.values()) == sorted([_OFFERED, _PARKED])
