"""The parameter sweep: a durable, approval-gated search of a built step's settings."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping
from functools import wraps
from typing import Annotated, Any, Final
from uuid import UUID

from assistant_core.graph.tool_summary import summary_chunks
from assistant_core.platform.pydantic_base import CamelModel
from assistant_core.tasks.declaration import declare_durable_tool
from assistant_core.tasks.decorator import DurableOutcome
from pydantic import BaseModel, ConfigDict, Field
from pydantic_ai import RunContext
from pydantic_ai.exceptions import ModelRetry
from pydantic_ai.ui.vercel_ai.response_types import BaseChunk, DataChunk
from veupathdb.domain.parameters import ParamValue

from strategist.ai.graph.turn_records import ControlTestRun
from strategist.ai.lead.card_reply import CardReply
from strategist.ai.lead.deps import LeadDeps
from strategist.ai.tools.standalone._result_step import result_named
from strategist.ai.tools.standalone._step_read import held_wdk_step, read_as
from strategist.ai.tools.standalone.saved_control_sets import (
    unattached_set,
)
from strategist.domain.evidence import (
    ControlSetEvidence,
    ControlTestEvidence,
    NamedControlSet,
)
from strategist.domain.unread import Unread
from strategist.platform.durable_worker import durable_agent_tool
from strategist.services.evidence.optimization import tunable_parameters_of_search
from strategist.services.experiment.scored_comparison import (
    RANK_BY,
    Objective,
    ScoredComparison,
    ScoredVariant,
)
from strategist.services.parameter_optimization.config import (
    SWEEP_BUDGET,
    SWEEP_BUDGET_MAX,
    SWEEP_BUDGET_MIN,
    SweepResult,
    SweepVariantResult,
)


class _SweepTrials(CamelModel):
    """The trials a finished sweep reports, each with the controls it filed."""

    model_config = ConfigDict(extra="ignore")

    variants: list[SweepVariantResult] = Field(default_factory=list)
    control_set: NamedControlSet


def sweep_control_runs(
    result: dict[str, Any], *, tool_call_id: str
) -> list[ControlTestRun]:
    """One control result per setting the sweep scored."""
    runs: list[ControlTestRun] = []
    trials = _SweepTrials.model_validate(result)
    for trial in trials.variants:
        positive, negative = trial.positive, trial.negative
        if positive is None and negative is None:
            continue
        runs.append(
            ControlTestRun(
                tool_call_id=f"{tool_call_id}:{trial.variant_id}",
                origin="sweep",
                evidence=ControlTestEvidence(
                    tested_label=f"setting {trial.variant_id}",
                    control_set=trials.control_set,
                    positive=None
                    if positive is None
                    else ControlSetEvidence(
                        returned=positive.recovered_ids,
                        not_returned=positive.missed_ids,
                    ),
                    negative=None
                    if negative is None
                    else ControlSetEvidence(
                        returned=negative.admitted_ids,
                        not_returned=negative.excluded_ids,
                    ),
                ),
            )
        )
    return runs


def _varied(variants: list[SweepVariantResult]) -> list[str]:
    """The parameters whose value differs between the settings."""
    names = sorted({name for variant in variants for name in variant.params})
    return [
        name
        for name in names
        if _differ([v.params[name] for v in variants if name in v.params])
    ]


def _differ(values: list[ParamValue]) -> bool:
    return any(value != values[0] for value in values[1:])


def _order(metric: Objective) -> Callable[[ScoredVariant], tuple[int, float]]:
    def key(variant: ScoredVariant) -> tuple[int, float]:
        match RANK_BY[metric](variant):
            case float() as score:
                return (0, -score)
            case _:
                return (1 if variant.error is None else 2, 0.0)

    return key


def sweep_comparison(sweep: SweepResult) -> ScoredComparison:
    """The settings a sweep scored, best first, each named by what it varied."""
    varied = _varied(sweep.variants)
    labels = {
        v.variant_id: ", ".join(v.params[name].to_wire() for name in varied)
        or v.variant_id
        for v in sweep.variants
    }
    ranking = sweep.ranking()
    best = sweep.best
    return ScoredComparison(
        variants=sorted(
            (v.scored(labels[v.variant_id], sweep.search_name) for v in sweep.variants),
            key=_order(ranking.metric),
        ),
        winner_label=None if best is None else labels[best.variant_id],
        objective=ranking.metric,
    )


def _sweep_chunks_from_result(
    resumed: Any,
    task_id: UUID,
    tool_call_id: str | None,
) -> list[BaseChunk]:
    del task_id
    outcome = DurableOutcome.model_validate(resumed)
    if not outcome.succeeded:
        return []
    sweep = SweepResult.model_validate(outcome.result)
    table = DataChunk(
        type="data-scored-comparison",
        data=sweep_comparison(sweep).model_dump(by_alias=True, mode="json"),
    )
    return [
        table,
        *summary_chunks(
            tool_call_id,
            action="Tuned the search on the controls",
            result=sweep_summary(sweep),
        ),
    ]


def sweep_summary(sweep: SweepResult) -> str:
    tried = f"{len(sweep.variants)} settings tried"
    ranking = sweep.ranking()
    why = ranking.why(sweep.objective)
    if ranking.score is None:
        return f"{tried}, none scored{why}"
    return f"{tried}, best {ranking.metric} {ranking.score:.3f}{why}"


NO_SET_ATTACHED: Final = (
    "A control set is saved or attached in Build: Build saves the researcher's "
    "ids as a control set, or attaches a saved set the researcher names."
)


class _SweepLabelArgs(BaseModel):
    model_config = ConfigDict(extra="ignore")

    step_name: str = ""
    parameters: list[str] | None = None


def _sweep_label(kwargs: Mapping[str, Any]) -> str | None:
    parsed = _SweepLabelArgs.model_validate(kwargs)
    step = parsed.step_name.strip()
    params = [p.strip() for p in (parsed.parameters or []) if p.strip()]
    detail = ", ".join(params)
    if step and detail:
        return f"Optimize parameters: {step} ({detail})"
    target = step or detail
    return f"Optimize parameters: {target}" if target else None


PARAMETER_SWEEP = declare_durable_tool(
    tool_name="optimize_search_parameters",
    estimated_duration_seconds=900,
    chunks_from_result=_sweep_chunks_from_result,
    label_from_args=_sweep_label,
)


def _with_sweep_names(
    deferred: Callable[..., Awaitable[dict[str, Any]]],
) -> Callable[..., Awaitable[dict[str, Any]]]:
    @wraps(deferred)
    async def tool(
        ctx: RunContext[LeadDeps],
        *,
        reply: CardReply,
        wdk_step_id: int,
        control_set_id: str,
        parameters: list[str] | None = None,
        budget: Annotated[
            int, Field(ge=SWEEP_BUDGET_MIN, le=SWEEP_BUDGET_MAX)
        ] = SWEEP_BUDGET,
    ) -> dict[str, Any]:
        step_name = result_named(ctx.deps.runtime.strategy_session, wdk_step_id)
        control_set_name = next(
            (
                c.name
                for c in ctx.deps.state.domain.control_sets
                if c.id == control_set_id
            ),
            "",
        )
        return await deferred(
            ctx,
            reply=reply,
            wdk_step_id=wdk_step_id,
            control_set_id=control_set_id,
            parameters=parameters,
            budget=budget,
            step_name=step_name,
            control_set_name=control_set_name,
        )

    return tool


async def sweep_can_run(
    ctx: RunContext[LeadDeps],
    *,
    reply: str,
    wdk_step_id: int,
    control_set_id: str,
    parameters: list[str] | None = None,
    budget: int = SWEEP_BUDGET,
) -> None:
    """Refuse a sweep call the worker would refuse, before its card is drawn."""
    del reply, budget
    session = ctx.deps.runtime.strategy_session
    try:
        held_wdk_step(session, wdk_step_id)
    except ModelRetry as exc:
        msg = f"{exc} Nothing was started and no card was shown."
        raise ModelRetry(msg) from exc
    refused = unattached_set(control_set_id, ctx.deps.state.domain.control_sets)
    if refused is not None:
        msg = f"{refused} {NO_SET_ATTACHED} Nothing was started and no card was shown."
        raise ModelRetry(msg)
    if not parameters:
        return
    record_class, search_name = await read_as(session, wdk_step_id)
    if search_name is None:
        return
    match await tunable_parameters_of_search(
        ctx.deps.runtime.site_id, record_class, search_name
    ):
        case Unread(reason=reason):
            msg = (
                f"The parameters {search_name} can vary were not read ({reason}). "
                "Nothing was started and no card was shown."
            )
            raise ModelRetry(msg)
        case read:
            tunable = read
    unknown = [name for name in parameters if name not in tunable]
    if tunable and unknown:
        msg = (
            f"{search_name} cannot vary {', '.join(unknown)}. Name the parameters "
            f"as the search names them: {', '.join(tunable)}. Nothing was started "
            "and no card was shown."
        )
        raise ModelRetry(msg)


@_with_sweep_names
@durable_agent_tool(PARAMETER_SWEEP)
async def optimize_search_parameters(
    ctx: RunContext[LeadDeps],
    *,
    reply: CardReply,
    wdk_step_id: int,
    control_set_id: str,
    parameters: list[str] | None = None,
    budget: Annotated[
        int, Field(ge=SWEEP_BUDGET_MIN, le=SWEEP_BUDGET_MAX)
    ] = SWEEP_BUDGET,
) -> dict[str, Any]:
    """Sweep tunable settings of one built step and score each against an attached control set.

    Durable and approval-gated (~15 min): call directly without also asking in
    prose. ``reply`` streams above the card naming parameters, budget, and runtime.
    Returns ``variants``, ``best``, ``objective``, and ``downloads``.

    Args:
        reply: Short reply shown above the approval card.
        wdk_step_id: Built step ID from ``get_strategy(live=True)``.
        control_set_id: Attached control set ID (read whole on the worker).
        parameters: Search parameter names (never labels); omit for all tunable.
        budget: Max trials (each trial is one WDK call).
    """
    del ctx, reply, wdk_step_id, control_set_id, parameters, budget
    msg = "optimize_search_parameters runs on the worker via @durable_agent_tool"
    raise NotImplementedError(msg)
