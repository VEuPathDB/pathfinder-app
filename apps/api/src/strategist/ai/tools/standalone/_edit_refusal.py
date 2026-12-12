from __future__ import annotations

from pydantic import JsonValue

from strategist.ai.graph.runtime import AgentDeps
from strategist.ai.tools.standalone._step_read import own_class
from strategist.domain.strategy.operations import GraphOperation, UpdateStepParamsOp


async def refusal_context(deps: AgentDeps, op: GraphOperation) -> dict[str, JsonValue]:
    """What a refused value is reported with: the record type and the search of
    the step the operation patches."""
    session = deps.strategy_session
    graph = session.get_graph(None)
    match op:
        case UpdateStepParamsOp() if graph is not None:
            step = graph.get_step(op.step_id)
            if step is not None and step.search_name:
                return {
                    "recordType": await own_class(session, step),
                    "searchName": step.search_name,
                }
        case _:
            pass
    return {}
