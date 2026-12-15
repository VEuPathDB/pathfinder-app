"""The control tests VERIFY runs on a built step or on a search of its own."""

from collections.abc import Awaitable, Callable, Mapping
from functools import wraps
from typing import Any, NoReturn
from uuid import UUID

from assistant_core.capabilities.refused_calls import CallRefused
from assistant_core.graph.tool_summary import summary_chunks, with_summary
from assistant_core.platform.logging import get_logger
from assistant_core.tasks.declaration import declare_durable_tool
from assistant_core.tasks.decorator import DurableOutcome
from pydantic import BaseModel, ConfigDict, JsonValue
from pydantic_ai import RunContext
from pydantic_ai.exceptions import ModelRetry
from pydantic_ai.messages import ToolReturn
from pydantic_ai.ui.vercel_ai.response_types import BaseChunk

from strategist.ai.graph.runtime import AgentDeps
from strategist.ai.graph.stream_events import control_test_results_event
from strategist.ai.graph.turn_records import ControlTestRun, ControlTestTarget
from strategist.ai.tools.standalone._result_step import result_named
from strategist.ai.tools.standalone.control_counts import ControlCounts
from strategist.ai.tools.standalone.control_repeats import (
    RepeatedControlTest,
    every_step_tested,
    repeated_control_test,
)
from strategist.ai.tools.standalone.saved_control_sets import unattached_set
from strategist.domain.unread import Unread
from strategist.platform.durable_worker import durable_agent_tool
from strategist.services.evidence.control_sets import (
    SavedControls,
    UnknownControlSetError,
    saved_control_set,
)
from strategist.services.experiment.metrics import (
    metric_text,
    metrics_from_control_result,
)

logger = get_logger(__name__)


def _control_scores(counts: ControlCounts) -> str:
    """What the test recovered and how well it scored.

    Precision and MCC need a negative set. A test that ran none reports
    recall alone, and a test of negatives alone counts what it returned.
    """
    if counts.positive_controls_count is None and not counts.negative_controls_count:
        return "no controls tested"
    if counts.positive_controls_count is None:
        return (
            f"{counts.negative_controls_count} negative controls: "
            f"{counts.negative_intersection or 0} returned"
        )
    metrics = metrics_from_control_result(counts.measured())
    scored = (
        f"precision {metric_text(metrics.precision)}, MCC {metric_text(metrics.mcc)}"
        if counts.negative_controls_count is not None
        else "no negative controls tested"
    )
    return (
        f"{counts.positive_intersection or 0} of "
        f"{counts.positive_controls_count or 0} positive controls recovered; "
        f"recall {metric_text(metrics.sensitivity)}, {scored}"
    )


def controls_summary(counts: ControlCounts) -> str:
    """What the test recovered, how well it scored, and what a sweep could vary."""
    match counts.tunable_parameters:
        case Unread(reason=reason):
            knobs = f"tunable parameters not read: {reason}"
        case [*names] if names:
            knobs = f"tunable parameters: {', '.join(names)}"
        case _:
            knobs = "no tunable parameters"
    return f"{_control_scores(counts)}; {knobs}"


def control_test_run(
    result: dict[str, JsonValue], *, tool_call_id: str
) -> ControlTestRun | None:
    """The run a finished step test records, or None when it was given no control."""
    counts = ControlCounts.model_validate(result)
    evidence = counts.evidence(counts.step_id)
    if evidence is None:
        return None
    return ControlTestRun(tool_call_id=tool_call_id, evidence=evidence)


def _control_test_chunks_from_result(
    resumed: Any,
    task_id: UUID,
    tool_call_id: str | None,
) -> list[BaseChunk]:
    outcome = DurableOutcome.model_validate(resumed)
    if not outcome.succeeded or tool_call_id is None:
        return []
    counts = ControlCounts.model_validate(outcome.result)
    exhibit = control_test_results_event(
        counts.exhibit(tool_call_id, task_id=str(task_id))
    )
    return [
        exhibit,
        *summary_chunks(
            tool_call_id,
            action="Tested a step on the controls",
            result=controls_summary(counts),
        ),
    ]


_NONE_ATTACHED = (
    "No control set is attached to this conversation; the check states that no "
    "controls were available."
)
_ATTACHED_ONLY = (
    "A control test runs only on a control set attached to this conversation."
)
_SAVED_SETS_ONLY = (
    "A control test runs only against a saved control set; list_control_sets "
    "names them. With none, state that no controls were available."
)


async def _saved_controls(
    ctx: RunContext[AgentDeps], control_set_id: str
) -> SavedControls:
    """The attached set a test names, read under the turn's user and site."""
    deps = ctx.deps
    attached = deps.control_sets
    refused = unattached_set(control_set_id, attached)
    if refused is not None:
        raise ModelRetry(
            _NONE_ATTACHED if not attached else f"{refused} {_ATTACHED_ONLY}"
        )
    try:
        saved = await saved_control_set(
            deps.db_session_factory,
            control_set_id,
            site_id=deps.site_id,
            user_id=deps.user_id,
        )
    except UnknownControlSetError as exc:
        msg = f"{exc.detail} {_SAVED_SETS_ONLY}"
        raise ModelRetry(msg) from None
    if not saved.positive_ids and not saved.negative_ids:
        msg = f"Control set {saved.control_set_id} ({saved.name}) holds no gene id."
        raise ModelRetry(msg)
    return saved


def _answered_from_this_message(
    deferred: Callable[..., Awaitable[NoReturn]],
) -> Callable[..., Awaitable[ToolReturn[RepeatedControlTest]]]:
    """Answer a repeat test from the message's record before it defers."""

    @wraps(deferred)
    async def tool(
        ctx: RunContext[AgentDeps],
        wdk_step_id: int,
        control_set_id: str,
    ) -> ToolReturn[RepeatedControlTest]:
        saved = await _saved_controls(ctx, control_set_id)
        held = repeated_control_test(
            ctx.deps.turn_markers,
            wdk_step_id,
            saved.positive_ids,
            saved.negative_ids,
        )
        if held is None:
            return await deferred(
                ctx,
                wdk_step_id=wdk_step_id,
                control_set_id=saved.control_set_id,
                step_name=result_named(ctx.deps.strategy_session, wdk_step_id),
                control_set_name=saved.name,
            )
        markers = ctx.deps.turn_markers
        target = ControlTestTarget(
            wdk_step_id=wdk_step_id, control_set_id=saved.control_set_id
        )
        asked = markers.control_tests_asked_again.count(target)
        markers.control_tests_asked_again.append(target)
        if asked:
            msg = (
                f"{saved.name} was tested on step {wdk_step_id} under this message, "
                f"and that result was already given again once. Every step tested "
                f"under this message: {every_step_tested(markers)}. Report these; "
                f"no test runs again."
            )
            # A repeat past the failure spends the tool's retries, so a loop ends.
            raise CallRefused(msg) if asked == 1 else ModelRetry(msg)
        return with_summary(
            RepeatedControlTest(outcome=held),
            action="Tested a step on the controls",
            result=f"Already tested: {_control_scores(held)}",
            ctx=ctx,
        )

    return tool


class _ControlTestLabelArgs(BaseModel):
    model_config = ConfigDict(extra="ignore")

    step_name: str = ""
    control_set_name: str = ""


def _control_test_label(kwargs: Mapping[str, Any]) -> str | None:
    parsed = _ControlTestLabelArgs.model_validate(kwargs)
    step = parsed.step_name.strip()
    controls = parsed.control_set_name.strip()
    if step and controls:
        return f"Run control tests: {step} ({controls})"
    target = step or controls
    return f"Run control tests: {target}" if target else None


CONTROL_TESTS = declare_durable_tool(
    tool_name="run_control_tests_on_step",
    estimated_duration_seconds=180,
    chunks_from_result=_control_test_chunks_from_result,
    label_from_args=_control_test_label,
)


@_answered_from_this_message
@durable_agent_tool(CONTROL_TESTS)
async def run_control_tests_on_step(
    ctx: RunContext[AgentDeps],
    wdk_step_id: int,
    control_set_id: str,
) -> NoReturn:
    """Test a built WDK strategy step against a saved control set.

    A test runs on an attached control set. The test uploads the set's ids as
    a dataset and writes a copy of the step, a controls step and a temporary
    strategy into the researcher's VEuPathDB account. It deletes the steps and
    the strategy when it ends; the dataset stays, because WDK deletes no
    dataset. A protein (sequence) step is tested with protein ids, and a gene
    id there is filed as not returned. Durable: the worker runs the test and
    the turn ends while it runs. You are called again with a dict of the
    test's counts and the values it tested, as stated. A set this message
    already tested on the step is answered from that test, with no new task.

    For a standalone (not-yet-built) search, use
    ``run_control_tests_on_search`` instead.

    Args:
        ctx: Agent run context.
        wdk_step_id: WDK step ID from a built strategy to test against.
            Read it from get_strategy(summary_only=false): the root step
            carries the WDK step id.
        control_set_id: An attached control set id.
    """
    del ctx, wdk_step_id, control_set_id
    msg = "run_control_tests_on_step runs on the worker via @durable_agent_tool"
    raise NotImplementedError(msg)
