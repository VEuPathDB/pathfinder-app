from __future__ import annotations

import pytest
from langgraph.runtime import Runtime

from strategist.ai.conversation.turn_failure import turn_failure_text
from strategist.ai.graph.explore_node import make_explore_node
from strategist.ai.single.agent import build_single_agent
from strategist.domain.modes import SINGLE_PHASE
from strategist.domain.strategy.session import StrategySession
from strategist.domain.unread import Unread
from strategist.platform.errors import AppError, ErrorCode
from strategist.tests._support.explore_turns import (
    explore_state,
    install_explore_doubles,
)
from strategist.tests._support.run_context import turn_runtime

_REASON = "root: Value error, combine step cannot use the same step on both inputs"
_TOLD = (
    "The strategy stored for this conversation cannot be read, so nothing was "
    f"changed: {_REASON}"
)


async def test_a_build_turn_on_an_unreadable_strategy_is_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    install_explore_doubles(monkeypatch)
    session = StrategySession("plasmodb")
    session.unreadable = Unread(reason=_REASON)
    state = explore_state("Add a kinase step").model_copy(update={"mode": "build"})
    runtime = Runtime(
        context=turn_runtime(user_id=state.user_id, strategy_session=session)
    )
    node = make_explore_node(build_agent=build_single_agent, phase=SINGLE_PHASE)

    with pytest.raises(AppError) as refused:
        await node(state, runtime=runtime)

    assert (
        refused.value.code,
        turn_failure_text(refused.value, graph_ran=True),
    ) == (
        ErrorCode.STRATEGY_AST_CORRUPT,
        _TOLD,
    )
