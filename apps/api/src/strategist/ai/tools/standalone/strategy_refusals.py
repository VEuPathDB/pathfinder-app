"""What the strategy tools say when a write does not happen.

Each refusal names what refused the write, so a caller never reports a local
check as an answer from VEuPathDB.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Final, cast

from assistant_core.graph.tool_summary import with_summary
from assistant_core.platform.types import JSONObject
from pydantic_ai import RunContext
from pydantic_ai.exceptions import ModelRetry
from pydantic_ai.messages import ToolReturn
from veupathdb.domain.strategy import StrategyStep
from veupathdb_mcp import ToolErrorPayload, tool_error

from strategist.ai.graph.runtime import AgentDeps
from strategist.ai.tools.standalone._analysis_searches import document_refused
from strategist.ai.tools.standalone._validation_helpers import (
    StepOkResponse,
    graph_not_found,
)
from strategist.domain.strategy.combine_naming import step_label
from strategist.domain.strategy.operations.apply import PlanDeparturesError
from strategist.platform.errors import ErrorCode
from strategist.platform.refusals import ProblemsRefusal
from strategist.services.eda.analysis_kinds import AnalysisDocumentError
from strategist.services.strategies.commit import CommitResult

_NO_GRAPH: Final = "No such strategy in this conversation"
_FIND_THE_STRATEGY: Final = "Find the strategy"


def _refused(
    ctx: RunContext[AgentDeps],
    payload: ToolErrorPayload,
    *,
    action: str,
    result: str,
) -> ToolReturn[JSONObject]:
    """An error payload the model reads, with the write it did not make and why."""
    return with_summary(
        cast("JSONObject", payload.model_dump(by_alias=True, mode="json")),
        action=action,
        result=result,
        ctx=ctx,
        status="warn",
    )


def no_graph(
    ctx: RunContext[AgentDeps],
    graph_id: str | None,
) -> ToolReturn[JSONObject]:
    """The call named a graph the session does not hold."""
    return _refused(
        ctx, graph_not_found(graph_id), action=_FIND_THE_STRATEGY, result=_NO_GRAPH
    )


def _graph_missing(
    ctx: RunContext[AgentDeps],
    payload: ToolErrorPayload,
) -> ToolReturn[StepOkResponse | ToolErrorPayload]:
    """The edit named a graph the session does not hold."""
    return with_summary(
        payload, action=_FIND_THE_STRATEGY, result=_NO_GRAPH, ctx=ctx, status="warn"
    )


def _step_edit_refused(
    ctx: RunContext[AgentDeps],
    payload: ToolErrorPayload,
    step: StrategyStep,
) -> ToolReturn[StepOkResponse | ToolErrorPayload]:
    """A step edit VEuPathDB did not take."""
    return with_summary(
        payload,
        action=f"Change {step_label(step)}",
        result="VEuPathDB refused the edit",
        ctx=ctx,
        status="warn",
    )


def operation_refused_message(detail: str, *, wrote: str) -> str:
    """Why a write was refused before it reached VEuPathDB.

    The write rolls back whole, so the strategy holds what it held. ``wrote``
    names what the call would have done, in the caller's own words.
    """
    return (
        f'One operation this {wrote} writes was refused: "{detail}". Nothing '
        f"was applied: the strategy still holds every step and every value it "
        f"held, and VEuPathDB was not asked. Change the operation the message "
        f"names and send it again, or report what could not be written and "
        f"stop. Do not offer to rebuild the strategy from scratch."
    )


@contextmanager
def departures_refused() -> Iterator[None]:
    try:
        yield
    except AnalysisDocumentError as exc:
        raise document_refused(exc) from exc
    except PlanDeparturesError as exc:
        raise ProblemsRefusal(exc.problems, closing="Nothing was written.") from exc


def wdk_refused_the_edit(result: CommitResult) -> ToolErrorPayload | None:
    """The answer for every step of the edit that did not reach VEuPathDB.

    A refusal of the values is a retry, because other values can pass. Any
    other answer is the tool's own, because a retry cannot mend it.
    """
    if not result.failures:
        return None
    answers = "; ".join(
        f"{failure.step_id} ({failure.search_name}): {failure.error}"
        for failure in result.failures
    )
    step_ids = ", ".join(sorted(result.failed_step_ids))
    if all(failure.wdk_refused_the_values for failure in result.failures):
        msg = (
            f"WDK_REJECTED: VEuPathDB does not accept the values written on {step_ids}. "
            f"A step VEuPathDB held still runs the search and values it held, "
            f"a new step is not on VEuPathDB, and every other step of the "
            f"strategy is untouched and was not refused. {answers}. Bind those "
            f"criteria again with values "
            f"VEuPathDB accepts, or tell the user exactly what VEuPathDB "
            f"refused and stop. Do not offer to rebuild the strategy from "
            f"scratch, and do not drop the steps it holds."
        )
        raise ModelRetry(msg)
    return tool_error(ErrorCode.WDK_ERROR, answers, stepIds=step_ids)
