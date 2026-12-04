"""The tools that read a built step's columns and a sample of its records."""

from pydantic_ai.exceptions import ModelRetry
from veupathdb.domain.strategy import walk

from strategist.ai.tools.standalone._step_read import (
    graph_step_id,
)
from strategist.domain.strategy.revision import strategy_revision
from strategist.domain.strategy.session import StrategySession
from strategist.domain.strategy.types import SyncStateProtocol

# A request for a few rows or one column answers in about a second from its send;
# a site that takes longer holds the whole check, which goes on without the read.
READ_DEADLINE_SECONDS = 20.0
_SERVER_ERROR = 500


def sample_seed(wdk_step_id: int, answer: str) -> str:
    """The seed of one step's sample, while the step answers ``answer``."""
    return f"{wdk_step_id}:{answer}"


def named_or_root(sync_state: SyncStateProtocol | None, wdk_step_id: int | None) -> int:
    """The step a read names, else the root of the built strategy."""
    if wdk_step_id is not None:
        return wdk_step_id
    root = None if sync_state is None else sync_state.wdk_root_step_id
    if root is None:
        msg = (
            "This conversation's strategy has no built root yet, so no step holds "
            "genes to read."
        )
        raise ModelRetry(msg)
    return root


def _step_answer(session: StrategySession, wdk_step_id: int) -> str:
    """The revision of what the step computes: its search, values and inputs.

    Empty when the strategy holds no step with that WDK id.
    """
    graph = session.get_graph(None)
    ast = None if graph is None else graph.to_strategy_ast()
    step_id = graph_step_id(session, wdk_step_id)
    node = (
        None
        if ast is None
        else next((n for n in walk(ast.root) if n.id == step_id), None)
    )
    if ast is None or node is None:
        return ""
    return strategy_revision(
        ast.model_copy(update={"root": node, "detached_roots": []})
    )


def step_sample_seed(session: StrategySession, wdk_step_id: int) -> str:
    """The seed of the step's sample while it computes what it computes now."""
    return sample_seed(wdk_step_id, _step_answer(session, wdk_step_id))
