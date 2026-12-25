from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Final, cast

from assistant_core.errors import ModelDeclinedError
from assistant_core.graph.tool_summary import with_summary
from pydantic import BaseModel, ConfigDict, Field
from pydantic_ai import Agent, DeferredToolRequests, ModelRetry, RunContext, ToolOutput
from pydantic_ai.exceptions import AgentRunError
from pydantic_ai.messages import ToolReturn
from pydantic_ai.models import Model
from pydantic_ai.settings import ModelSettings
from veupathdb.domain.strategy import CombineOp

from strategist.ai.lead import turn_contract
from strategist.ai.lead.deps import LeadDeps
from strategist.ai.tools.standalone.stated_typing import resolved_stated
from strategist.domain.strategy.build_outcome import built_counts
from strategist.domain.strategy.draft import DraftWorkspace, reconciliation_flags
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
researcher's messages, oldest first, the strategy the site holds, and any draft checks or \
sample gene products recorded in this turn. A later message \
overrides an earlier one. List only what contradicts something the researcher actually said: \
a criterion they asked for that is missing, a criterion they asked to remove that is still \
there, a search on another organism, stage or condition than the one they named, a value or \
an operator other than the one they stated, or sample gene products and draft flags that show \
the step does not capture what they asked for. A value they did not state is a default the \
assistant chose and reported; it is never a mismatch, whatever it is. A criterion listed as \
one this site has no search for is reported to the researcher; it is never a mismatch. An \
optional or exploratory dimension ("data you may want to consider") that the assistant \
tested in drafts and intentionally omitted from the committed strategy due to empty/over-strict \
results is not a mismatch when explained clearly in the reply. A \
message that asks for an answer, a comparison or a file and not for a change to what the \
strategy finds states no criterion, so the strategy never contradicts it. When nothing contradicts what they said, set matches_the_request to true and \
leave mismatches empty. When the assistant's reply is shown, set reply_states_it on a mismatch \
only if the reply tells the researcher plainly that this part of the request is not in the \
strategy and why. A reply that says or implies the part was done does not state it.
"""


_CHECKED: Final = "Checked the strategy against the request"


class JudgeMismatch(BaseModel):
    model_config = ConfigDict(frozen=True)

    kind: JudgeKind
    detail: str
    asks_the_strategy_to_hold_it: bool = Field(
        description=(
            "True when the researcher's words this rests on ask the strategy to find, "
            "drop or change a criterion. False when they ask for something else, such "
            "as an answer, a comparison or a file."
        )
    )
    reply_states_it: bool = False

    def as_mismatch(self) -> Mismatch:
        return Mismatch(
            kind=self.kind, detail=self.detail, stated_in_reply=self.reply_states_it
        )


class JudgeVerdict(BaseModel):
    matches_the_request: bool
    mismatches: list[JudgeMismatch] = Field(default_factory=list)

    def contradictions(self) -> list[Mismatch]:
        if self.matches_the_request:
            return []
        return [
            m.as_mismatch() for m in self.mismatches if m.asks_the_strategy_to_hold_it
        ]


JUDGE_VERDICT: Final = "give_the_verdict"

_judge: Agent[None, JudgeVerdict] = Agent(
    output_type=ToolOutput(JudgeVerdict, name=JUDGE_VERDICT),
    instructions=JUDGE_INSTRUCTIONS,
    name="strategy_judge",
    capabilities=agent_capabilities([], toolsets=[]),
)


def _draft_notes(drafts: DraftWorkspace, counts: Mapping[str, int | None]) -> list[str]:
    notes: list[str] = []
    for handle in drafts.order:
        entry = drafts.entries.get(handle)
        if entry is None:
            continue
        summary = entry.summary
        flags = list(summary.flags)
        if drafts.committed and summary.total_count is not None:
            flags.extend(
                reconciliation_flags(
                    draft_counts={entry.ast.id: summary.total_count},
                    wdk_counts=counts,
                )
            )
        if not flags and not summary.sample_genes:
            continue
        parts = [f"{handle} ({summary.label}, count={summary.total_count})"]
        if flags:
            parts.append(
                "flags="
                + "; ".join(f"[{f.severity}] {f.kind}: {f.message}" for f in flags)
            )
        if summary.sample_genes:
            samples = ", ".join(
                f"{g.gene_id}: {g.product or g.gene_name or 'unnamed'}"
                for g in summary.sample_genes[:5]
            )
            parts.append(f"samples=[{samples}]")
        notes.append("- " + " | ".join(parts))
    return notes


def _judge_prompt(
    said: Sequence[str],
    unavailable: Sequence[UnavailableCriterion],
    lines: Sequence[str],
    reply: str | None,
    draft_notes: Sequence[str] = (),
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
        "Strategy on the site:\n" + ("\n".join(lines) or "(no step)"),
        *(
            ["Draft checks and sample gene products:\n" + "\n".join(draft_notes)]
            if draft_notes
            else []
        ),
        *([] if reply is None else ["The assistant's reply:\n" + reply]),
    ]
    return "\n\n".join(sections)


def _read_asked(
    ctx: RunContext[LeadDeps], asked_values: Sequence[AskedValue]
) -> list[AskedValue]:
    about = ctx.deps.resolving()
    return [
        asked.model_copy(
            update={
                "value": resolved_stated(
                    about,
                    asked.search_name,
                    {asked.parameter: asked.value},
                    "Nothing was read.",
                )[asked.parameter]
            }
        )
        for asked in asked_values
    ]


async def strategy_check(
    ctx: RunContext[LeadDeps],
    asked_values: Sequence[AskedValue],
    asked_operators: Sequence[CombineOp],
    reply: str | None,
) -> StrategyCheck:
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
        _read_asked(ctx, asked_values),
        asked_operators,
        unavailable,
        organism_refusals=[r for r in refusals if r is not None],
    )
    draft_notes = (
        _draft_notes(ctx.deps.drafts, counts) if ctx.deps.drafts.entries else []
    )
    prompt = _judge_prompt(
        ctx.deps.state.said_messages(),
        unavailable,
        lines,
        reply,
        draft_notes=draft_notes,
    )
    found.extend(await _judged(ctx, prompt))
    markers = ctx.deps.state.turn_markers
    markers.strategy_check_ran = True
    markers.strategy_checked = bool(lines) and not found
    return StrategyCheck(mismatches=found, strategy=lines)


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
        asked_values: Each hard criterion the researcher asked for that the
            committed strategy enforces, by search and parameter (omit
            exploratory options tested in drafts and intentionally left out).
        asked_operators: Each set operation the researcher asked for.
    """
    checked = await strategy_check(ctx, asked_values, asked_operators or [], None)
    found = checked.mismatches
    if not checked.strategy:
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
            result=checked.result(),
            ctx=ctx,
            status="warn",
        )
    return with_summary(checked, action=_CHECKED, result=checked.result(), ctx=ctx)


def _unmet(check: StrategyCheck) -> list[turn_contract.Mismatch]:
    unmet = check.unstated_in_reply()
    if not unmet:
        return []
    details = "\n".join(f"- {m.detail}" for m in unmet)
    return [
        turn_contract.Mismatch(
            kind="unmet_request",
            sentence=(
                "The strategy does not hold what the researcher asked for:\n"
                f"{details}\nBuild what the site can search, or say plainly why it "
                "cannot. Then call check_strategy."
            ),
        )
    ]


async def check_before_the_reply(
    ctx: RunContext[LeadDeps], output: str | DeferredToolRequests
) -> str | DeferredToolRequests:
    if isinstance(output, DeferredToolRequests) or not (
        ctx.deps.state.turn_markers.owes_a_check
    ):
        return output
    mismatches = turn_contract.correct_once(
        ctx, _unmet(await strategy_check(ctx, [], [], output))
    )
    if mismatches:
        raise ModelRetry(turn_contract.correction_for(mismatches))
    return output


def _not_reviewed(reason: str) -> Mismatch:
    return Mismatch(
        kind="not_reviewed",
        detail=f"The review of the strategy against the request did not run: {reason}",
    )


async def _judged(ctx: RunContext[LeadDeps], prompt: str) -> list[Mismatch]:
    prior = cast("ModelSettings | None", ctx.model_settings)
    prior_max = prior.get("max_tokens") if prior is not None else None
    judge_settings: ModelSettings = {
        "max_tokens": 2048 if prior_max is None else min(prior_max, 2048)
    }
    if prior is not None and "timeout" in prior:
        judge_settings["timeout"] = prior["timeout"]
    match ctx.model:
        case Model() as model:
            try:
                result = await _judge.run(
                    prompt,
                    model=model,
                    model_settings=judge_settings,
                    usage=ctx.usage,
                )
            except AgentRunError as exc:
                return [_not_reviewed(exc.message)]
            except ModelDeclinedError:
                return [_not_reviewed("the model declined to review it.")]
        case other:
            msg = f"The strategy judge needs a request-response model, not {other.model_id}."
            raise TypeError(msg)
    return result.output.contradictions()
