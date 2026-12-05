from __future__ import annotations

from collections.abc import Awaitable
from functools import wraps
from typing import Protocol

from langgraph.runtime import Runtime

from strategist.ai.graph.rebuild import rebuilt_state
from strategist.ai.graph.runtime import Context
from strategist.ai.graph.state import PipelineState
from strategist.services.site_routes import route_links_into


class TurnNode[R](Protocol):
    def __call__(
        self, state: PipelineState, *, runtime: Runtime[Context]
    ) -> Awaitable[R]: ...


def turn_node[R](node: TurnNode[R]) -> TurnNode[R]:
    @wraps(node)
    async def run(state: PipelineState, *, runtime: Runtime[Context]) -> R:
        rebuilt = rebuilt_state(state)
        with route_links_into(rebuilt.turn_markers.route_links):
            return await node(rebuilt, runtime=runtime)

    return run
