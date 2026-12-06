from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from pydantic_ai import RunContext
from pydantic_ai.exceptions import ModelRetry
from veupathdb_mcp.records import UnknownNameError

from strategist.ai.lead.deps import LeadDeps
from strategist.domain.strategy.combine_naming import step_label
from strategist.domain.strategy.session import NoResultStep, StrategySession


def held_result_step(ctx: RunContext[LeadDeps], wdk_step_id: int | None) -> int:
    match ctx.deps.strategy_session.result_step(wdk_step_id):
        case NoResultStep(detail=detail):
            raise ModelRetry(detail)
        case int() as step:
            return step


def result_named(session: StrategySession, step: int) -> str:
    held = session.held_wdk_step(step)
    sync = session.sync_state
    if held is None or (sync is not None and sync.wdk_root_step_id == step):
        return "the result"
    return step_label(held)


@contextmanager
def columns_named_or_retried() -> Iterator[None]:
    try:
        yield
    except UnknownNameError as refused:
        raise ModelRetry(str(refused)) from refused


__all__ = ["columns_named_or_retried", "held_result_step", "result_named"]
