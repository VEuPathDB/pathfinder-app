from __future__ import annotations

from collections.abc import Sequence
from typing import Final, cast

from assistant_core.errors import ModelDeclinedError
from assistant_core.graph.tool_summary import with_summary
from pydantic import BaseModel, ConfigDict, Field
from pydantic_ai import Agent, RunContext
from pydantic_ai.exceptions import AgentRunError
from pydantic_ai.messages import ToolReturn
from pydantic_ai.models import Model
from pydantic_ai.settings import ModelSettings
from veupathdb.domain.strategy import CombineOp

from strategist.ai.lead.deps import LeadDeps
from strategist.domain.strategy.build_outcome import built_counts
from strategist.domain.strategy.strategy_check import (
    AskedValue,
    JudgeKind,
    Mismatch,
    StrategyCheck,
    UnavailableCriterion,
    code_checks,
    root_trees,
    strategy_lines,
)
from strategist.platform.refusals import agent_capabilities
from strategist.services.strategies.organism_params import (
    tree_cross_organism_refusal,
)

JUDGE_INSTRUCTIONS = """\
You check a VEuPathDB search strategy against what a researcher asked for. You see only the \
researcher's messages, oldest first, and the strategy the site holds. A later message \
overrides an earlier one. List only what contradicts something the researcher actually said: \
a criterion they asked for that is missing, a criterion they asked to remove that is still \
there, a search on another organism, stage or condition than the one they named, a value or \
an operator other than the one they stated. A value they did not state is a default the \
assistant chose and reported; it is never a mismatch, whatever it is. A criterion listed as \
one this site has no search for is reported to the researcher; it is never a mismatch. When \
nothing contradicts what they said, set matches_the_request to true and leave mismatches \
empty.
"""


_CHECKED: Final = "Checked the strategy against the request"


class JudgeMismatch(BaseModel):
    model_config = ConfigDict(frozen=True)

    kind: JudgeKind
    detail: str

    def as_mismatch(self) -> Mismatch:
        return Mismatch(kind=self.kind, detail=self.detail)


class JudgeVerdict(BaseModel):
    matches_the_request: bool
    mismatches: list[JudgeMismatch] = Field(default_factory=list)


_judge: Agent[None, JudgeVerdict] = Agent(
    output_type=JudgeVerdict,
    instructions=JUDGE_INSTRUCTIONS,
    name="strategy_judge",
    capabilities=agent_capabilities([], toolsets=[]),
)


def _judge_prompt(
    said: Sequence[str],
    unavailable: Sequence[UnavailableCriterion],
    lines: Sequence[str],
) -> str:
    lacking = list(dict.fromkeys(c.criterion for c in unavailable))
    sections = [
        "Researcher's messages, oldest first:\n" + "\n".join(f"- {s}" for s in said),
        *(
            [
                "Criteria this site has no search for, which the reply reports:\n"
                + "\n".join(f"- {c}" for c in lacking)
            ]
            if lacking
            else []
        ),
        "Strategy on the site:\n" + "\n".join(lines),
    ]
    return "\n\n".join(sections)


async def check_strategy(
    ctx: RunContext[LeadDeps],
    asked_values: list[AskedValue],
    asked_operators: list[CombineOp] | None = None,
) -> ToolReturn[StrategyCheck]:
    """Check the strategy the site holds against what the researcher asked. Read-only.

    Code compares the values and operators you pass with the site's steps, checks
    every step ran and has a count, and lists each criterion a catalog lookup found
    no search for, which the reply must state. A separate reviewer then reads only
    the researcher's messages and the strategy, and lists what contradicts them.

    Args:
        asked_values: Each value the researcher asked for that still holds, by the
            search and parameter that state it.
        asked_operators: Each set operation the researcher asked for.
    """
    graph = ctx.deps.strategy_session.get_graph(None)
    counts = built_counts(graph, ctx.deps.strategy_session.sync_state).by_step
    unavailable = ctx.deps.turn_markers.unavailable_criteria.listed()
    refusals = (
        []
        if graph is None
        else [
            await tree_cross_organism_refusal(ctx.deps.site_id, root)
            for root in root_trees(graph)
        ]
    )
    lines = strategy_lines(graph, counts)
    found = code_checks(
        graph,
        counts,
        asked_values,
        asked_operators or [],
        unavailable,
        organism_refusals=[r for r in refusals if r is not None],
    )
    if lines:
        prompt = _judge_prompt(ctx.deps.state.said_messages(), unavailable, lines)
        found.extend(await _judged(ctx, prompt))
    ctx.deps.state.turn_markers.strategy_checked = bool(lines) and not found
    checked = StrategyCheck(mismatches=found, strategy=lines)
    if not lines:
        return with_summary(
            checked,
            action=_CHECKED,
            result="No strategy to check",
            ctx=ctx,
            status="empty",
        )
    if found:
        return with_summary(
            checked,
            action=_CHECKED,
            result=(
                f"{len(found)} {'mismatch' if len(found) == 1 else 'mismatches'} "
                "with the request"
            ),
            ctx=ctx,
            status="warn",
        )
    return with_summary(checked, action=_CHECKED, result="Matches the request", ctx=ctx)


def _not_reviewed(reason: str) -> Mismatch:
    return Mismatch(
        kind="not_reviewed",
        detail=f"The review of the strategy against the request did not run: {reason}",
    )


async def _judged(ctx: RunContext[LeadDeps], prompt: str) -> list[Mismatch]:
    match ctx.model:
        case Model() as model:
            try:
                result = await _judge.run(
                    prompt,
                    model=model,
                    model_settings=cast("ModelSettings | None", ctx.model_settings),
                    usage=ctx.usage,
                )
            except AgentRunError as exc:
                return [_not_reviewed(exc.message)]
            except ModelDeclinedError:
                return [_not_reviewed("the model declined to review it.")]
        case other:
            msg = f"The strategy judge needs a request-response model, not {other.model_id}."
            raise TypeError(msg)
    verdict = result.output
    if verdict.matches_the_request:
        return []
    return [m.as_mismatch() for m in verdict.mismatches]
