from __future__ import annotations

from collections.abc import Sequence

from pydantic import BaseModel, Field
from pydantic_ai import Agent, RunContext
from pydantic_ai.models import Model
from veupathdb.domain.strategy import CombineOp

from strategist.ai.graph.state import PipelineState
from strategist.ai.lead.sub_agent_tools import LeadDeps
from strategist.domain.strategy.build_outcome import built_counts
from strategist.domain.strategy.strategy_check import (
    AskedValue,
    Mismatch,
    StrategyCheck,
    UnavailableCriterion,
    code_checks,
    strategy_lines,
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


class JudgeVerdict(BaseModel):
    matches_the_request: bool
    mismatches: list[Mismatch] = Field(default_factory=list)


_judge: Agent[None, JudgeVerdict] = Agent(
    output_type=JudgeVerdict, instructions=JUDGE_INSTRUCTIONS, name="strategy_judge"
)


def _researcher_messages(state: PipelineState) -> list[str]:
    said = [exchange.said for exchange in state.domain.exchanges]
    return list(dict.fromkeys(text for text in [*said, state.user_prompt] if text))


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
) -> StrategyCheck:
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
    session = ctx.deps.strategy_session
    graph = session.get_graph(None)
    sync = session.sync_state
    counts = built_counts(graph, sync).by_step
    unavailable = ctx.deps.unavailable_criteria
    lines = strategy_lines(graph, counts)
    found = code_checks(
        graph,
        counts,
        asked_values,
        asked_operators or [],
        unavailable,
        organism_params={} if sync is None else sync.organism_params,
    )
    if lines:
        prompt = _judge_prompt(_researcher_messages(ctx.deps.state), unavailable, lines)
        verdict = await _judged(ctx, prompt)
        if not verdict.matches_the_request:
            found.extend(verdict.mismatches)
    return StrategyCheck(mismatches=found, strategy=lines)


async def _judged(ctx: RunContext[LeadDeps], prompt: str) -> JudgeVerdict:
    match ctx.model:
        case Model() as model:
            result = await _judge.run(prompt, model=model, usage=ctx.usage)
            return result.output
        case other:
            msg = f"The strategy judge needs a request-response model, not {other.model_id}."
            raise TypeError(msg)
