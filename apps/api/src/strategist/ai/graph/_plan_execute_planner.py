"""Planner and sparse reviewer for opt-in Plan & execute turns."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal
from uuid import uuid4

from assistant_core.graph.emit import emit_chunk
from assistant_core.models.capture import maybe_wrap_model
from assistant_core.models.settings import build_model_settings
from pydantic import BaseModel, Field
from pydantic_ai import Agent
from pydantic_ai.ui.vercel_ai.response_types import DataChunk

from strategist.ai.capabilities.metering import SpendMeter
from strategist.ai.capabilities.telemetry import TurnDiagnostics
from strategist.ai.graph._explore_run import ExploreRun
from strategist.ai.graph.state import PipelineState
from strategist.ai.lead.deps import LeadDeps
from strategist.domain.execution_plan import EXECUTION_PLAN_PART, ExecutionPlan
from strategist.platform.model_keys import is_mock_deployment, keyed_model
from strategist.platform.refusals import agent_capabilities
from strategist.platform.tiers import PhaseTierConfig

_MIN_STEPS = 2
_MAX_STEPS = 7

PLANNER_INSTRUCTIONS = """\
You draft a clear, concise step-by-step plan for a biomedical research request on VEuPathDB.
Return a short goal sentence and 3 to 6 imperative step titles in plain English (for example: \
"Find kinase searches on PlasmoDB", "Combine expression and GO filters", "Check counts and \
explain results").
Keep titles concise, under 70 characters, with no internal identifiers or jargon.
"""

REVIEW_INSTRUCTIONS = """\
You review a blocked or incomplete execution of a research plan.
Given the goal, current step statuses, and execution issues, decide whether to:
- "finish": stop and answer the researcher transparently with what succeeded and what failed; or
- "replan": provide 1 to 4 revised remaining step titles and brief guidance for one final attempt.
Only choose "replan" when a concrete alternative step can resolve the issue.
"""


class PlanDraft(BaseModel):
    """Structured initial plan produced by the balanced planner model."""

    goal: str = Field(min_length=1, max_length=200)
    steps: list[str] = Field(min_length=_MIN_STEPS, max_length=_MAX_STEPS)


class ReviewVerdict(BaseModel):
    """Sparse review verdict after a blocker or failed step."""

    action: Literal["finish", "replan"]
    revised_steps: list[str] = Field(default_factory=list, max_length=4)
    guidance: str = ""


_planner_agent: Agent[None, PlanDraft] = Agent(
    output_type=PlanDraft,
    instructions=PLANNER_INSTRUCTIONS,
    name="plan_execute_planner",
    capabilities=agent_capabilities([], toolsets=[]),
)

_reviewer_agent: Agent[None, ReviewVerdict] = Agent(
    output_type=ReviewVerdict,
    instructions=REVIEW_INSTRUCTIONS,
    name="plan_execute_reviewer",
    capabilities=agent_capabilities([], toolsets=[]),
)


def emit_execution_plan(writer: Any, plan: ExecutionPlan) -> None:
    """Emit the full ``data-execution-plan`` part so live and replayed checklists match."""
    chunk = DataChunk(
        type=EXECUTION_PLAN_PART,
        id=plan.id,
        data=plan.model_dump(by_alias=True, exclude_none=True, mode="json"),
    )
    emit_chunk(writer, chunk)


def _planner_prompt(state: PipelineState, deps: LeadDeps) -> str:
    graph = deps.strategy_session.get_graph(None)
    step_count = len(graph.steps) if graph is not None else 0
    lines = [
        f"Site: {deps.site_id}",
        f"Current strategy steps: {step_count}",
        f"Request: {state.user_prompt or state.request_the_thread_answers}",
    ]
    if deps.retrieved_memories:
        titles = ", ".join(m.name for m in deps.retrieved_memories[:4])
        lines.append(f"Recalled memories: {titles}")
    return "\n".join(lines)


def _mock_plan(state: PipelineState) -> PlanDraft:
    request = (
        state.user_prompt or state.request_the_thread_answers or "Complete the request"
    )
    goal = request[:160].strip()
    return PlanDraft(
        goal=goal,
        steps=[
            "Inspect relevant site searches and records",
            "Build and check the matching steps",
            "Summarize the findings clearly",
        ],
    )


async def draft_execution_plan(
    state: PipelineState,
    deps: LeadDeps,
    *,
    planner: PhaseTierConfig,
    executor: PhaseTierConfig,
    meter: SpendMeter,
    diagnostics: TurnDiagnostics,
) -> ExecutionPlan:
    """Run the balanced planner once and build the live ``ExecutionPlan``."""
    if is_mock_deployment():
        draft = _mock_plan(state)
        return ExecutionPlan.from_titles(
            plan_id=f"plan-{uuid4().hex}",
            goal=draft.goal,
            titles=draft.steps,
            planner_model="mock:planner",
            executor_model="mock:explore",
        )
    model = maybe_wrap_model(keyed_model(planner.model_id), "planner")
    settings = build_model_settings(planner.model_id, thinking=planner.reasoning_effort)
    result = await _planner_agent.run(
        _planner_prompt(state, deps),
        model=model,
        model_settings=settings,
        capabilities=[meter.on(planner.model_id), diagnostics],
    )
    draft = result.output
    return ExecutionPlan.from_titles(
        plan_id=f"plan-{uuid4().hex}",
        goal=draft.goal,
        titles=draft.steps,
        planner_model=planner.model_id,
        executor_model=executor.model_id,
    )


@dataclass(frozen=True)
class ReviewContext:
    plan: ExecutionPlan
    run: ExploreRun
    planner: PhaseTierConfig
    meter: SpendMeter
    diagnostics: TurnDiagnostics


def needs_sparse_review(plan: ExecutionPlan, run: ExploreRun) -> bool:
    """Review only on execution stop, failed plan step, or tool refusals."""
    if run.parked is not None:
        return False
    return run.stop is not None or plan.has_failed_steps() or bool(run.capture.refusals)


async def review_execution_plan(ctx: ReviewContext) -> ReviewVerdict:
    """Consult the balanced planner sparsely to either finish or revise steps once."""
    if is_mock_deployment():
        return ReviewVerdict(action="finish")
    issue = (
        ctx.run.stop.reply
        if ctx.run.stop is not None
        else "Some steps failed or met refusals during execution."
    )
    prompt = (
        f"{ctx.plan.checklist_text()}\n"
        f"Outcome issue: {issue}\n"
        f"Tool refusals recorded: {ctx.run.capture.refusals}"
    )
    model = maybe_wrap_model(keyed_model(ctx.planner.model_id), "planner")
    settings = build_model_settings(
        ctx.planner.model_id, thinking=ctx.planner.reasoning_effort
    )
    result = await _reviewer_agent.run(
        prompt,
        model=model,
        model_settings=settings,
        capabilities=[ctx.meter.on(ctx.planner.model_id), ctx.diagnostics],
    )
    return result.output


def format_plan_instructions(plan: ExecutionPlan) -> str:
    """Dynamic instructions reminding the executor to update the live checklist efficiently."""
    return (
        "## Execution plan\n"
        "Step ``s1`` is already ``in_progress`` -- begin executing its tools immediately. "
        "Always call ``update_plan_step`` in the same parallel tool-call batch as your "
        "research, strategy, or Python tools, and pass ``next_step_id`` to complete the "
        "current step and start the next one in a single call. Never spend a separate turn "
        "calling only ``update_plan_step``.\n"
        f"{plan.checklist_text()}"
    )


__all__ = [
    "PlanDraft",
    "ReviewContext",
    "ReviewVerdict",
    "draft_execution_plan",
    "emit_execution_plan",
    "format_plan_instructions",
    "needs_sparse_review",
    "review_execution_plan",
]
