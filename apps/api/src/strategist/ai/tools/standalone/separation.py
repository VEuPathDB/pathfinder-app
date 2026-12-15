"""The separation run: a durable, approval-gated search for the strategy that
tells known positive genes from known negatives, every score a WDK count."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Annotated, Any
from uuid import UUID

from assistant_core.graph.tool_summary import summary_chunks
from assistant_core.tasks.declaration import declare_durable_tool
from assistant_core.tasks.decorator import DurableOutcome
from pydantic import BaseModel, ConfigDict, Field
from pydantic_ai import ModelRetry, RunContext, Tool
from pydantic_ai.tools import ToolPrepareFunc
from pydantic_ai.ui.vercel_ai.response_types import BaseChunk
from veupathdb_mcp.separation import (
    MAX_CONTROLS,
    CandidateProposal,
    too_few_controls,
)

from strategist.ai.graph.stream_events import separation_result_event
from strategist.ai.lead.card_reply import CardReply
from strategist.ai.lead.deps import LeadDeps
from strategist.domain.separation import (
    SEPARATION_BUDGET,
    SEPARATION_BUDGET_MAX,
    SEPARATION_BUDGET_MIN,
    SeparationMode,
    SeparationReport,
)
from strategist.platform.durable_worker import durable_agent_tool

MAX_LITERATURE = 8


def separation_chunks(
    report: SeparationReport, tool_call_id: str | None
) -> list[BaseChunk]:
    """The card of one finished run and its one-line summary."""
    return [
        separation_result_event(report),
        *summary_chunks(
            tool_call_id, action="Separated the controls", result=report.summary
        ),
    ]


def _separation_chunks_from_result(
    resumed: Any,
    task_id: UUID,
    tool_call_id: str | None,
) -> list[BaseChunk]:
    del task_id
    outcome = DurableOutcome.model_validate(resumed)
    if not outcome.succeeded:
        return []
    return separation_chunks(
        SeparationReport.model_validate(outcome.result), tool_call_id
    )


ADOPT_TOOL = "adopt_separating_strategy"


class _SeparationLabelArgs(BaseModel):
    model_config = ConfigDict(extra="ignore")

    positive_controls: list[str] = Field(default_factory=list)
    negative_controls: list[str] = Field(default_factory=list)
    mode: str = ""


def _separation_label(kwargs: Mapping[str, Any]) -> str | None:
    parsed = _SeparationLabelArgs.model_validate(kwargs)
    pos = len(parsed.positive_controls)
    neg = len(parsed.negative_controls)
    if not pos and not neg:
        return None
    mode = f" ({parsed.mode.strip()})" if parsed.mode.strip() else ""
    return f"Separate controls: {pos} positives vs {neg} negatives{mode}"


SEPARATION = declare_durable_tool(
    tool_name="separate_controls",
    estimated_duration_seconds=300,
    chunks_from_result=_separation_chunks_from_result,
    label_from_args=_separation_label,
)


@durable_agent_tool(SEPARATION)
async def separate_controls(
    ctx: RunContext[LeadDeps],
    *,
    reply: CardReply,
    positive_controls: Annotated[
        list[str], Field(min_length=2, max_length=MAX_CONTROLS)
    ],
    negative_controls: Annotated[
        list[str], Field(min_length=1, max_length=MAX_CONTROLS)
    ],
    mode: SeparationMode,
    literature: Annotated[
        tuple[CandidateProposal, ...], Field(max_length=MAX_LITERATURE)
    ] = (),
    budget: Annotated[
        int, Field(ge=SEPARATION_BUDGET_MIN, le=SEPARATION_BUDGET_MAX)
    ] = SEPARATION_BUDGET,
) -> dict[str, Any]:
    """Find the strategy that tells known positive genes from known negatives.

    The worker measures candidate searches with real WDK steps against both
    lists: the conversation's own searches, the ``literature`` queries, the site's GO
    and pathway enrichment of the positives, their product phrases and the
    catalog's gene searches. It assembles the AND/OR/MINUS the counts support
    and reads that tree back from the site. The model estimates nothing.

    ``mode`` "exact" asks for every positive and no negative; "similar" asks
    for every positive in a result that returns the positives above chance.

    Call this directly: the researcher approves the run on its card, so do
    not also ask in prose. ``reply`` streams above the card and names the two
    lists, the mode, the budget and that the run takes about five minutes.
    Durable: the run happens on the worker, the turn ends, and you are called
    again with the report. When it carries an ``offer``, write the reply from
    its counts and adopt it with that task id.

    Args:
        reply: Your reply, which the researcher reads above the card.
        positive_controls: Gene ids the strategy should return.
        negative_controls: Gene ids it should not return.
        mode: "exact" or "similar".
        literature: Catalog query words drawn from a paper this turn read,
            each with the url, DOI or PMID it came from.
        budget: An estimate of the WDK requests the run may make; one
            measured search costs about ten.
    """
    del ctx, reply, positive_controls, negative_controls, mode, literature, budget
    msg = "separate_controls runs on the worker via @durable_agent_tool"
    raise NotImplementedError(msg)


async def separation_can_run(
    ctx: RunContext[LeadDeps],
    *,
    reply: CardReply,
    positive_controls: list[str],
    negative_controls: list[str],
    mode: SeparationMode,
    literature: tuple[CandidateProposal, ...] = (),
    budget: int = SEPARATION_BUDGET,
) -> None:
    del reply, mode, literature, budget
    short = too_few_controls(positive_controls, negative_controls)
    if short is None:
        return
    ctx.deps.turn_markers.too_few_controls = short
    msg = (
        f"{short.sentence} Nothing was started and no card was shown. The facts "
        "beside the reply show these counts. Ask the researcher for more controls, "
        "and do not call separate_controls again with these lists."
    )
    raise ModelRetry(msg)


def separation_tool(
    *, prepare: ToolPrepareFunc[LeadDeps] | None = None
) -> Tool[LeadDeps]:
    return Tool(
        separate_controls,
        sequential=True,
        requires_approval=True,
        max_retries=3,
        args_validator=separation_can_run,
        prepare=prepare,
    )
