from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping
from functools import wraps
from typing import Any
from uuid import UUID

from assistant_core.graph.tool_summary import summary_chunks
from assistant_core.tasks.declaration import declare_durable_tool
from assistant_core.tasks.decorator import DurableOutcome
from pydantic import BaseModel, ConfigDict, Field
from pydantic_ai import RunContext
from pydantic_ai.ui.vercel_ai.response_types import BaseChunk
from veupathdb_mcp.wdk.enrichment import (
    ALL_ENRICHMENT_ANALYSIS_TYPES,
    EnrichmentAnalysisType,
)

from strategist.ai.lead.deps import LeadDeps
from strategist.ai.tools.standalone._result_step import (
    held_result_step,
    result_named,
)
from strategist.platform.durable_worker import durable_agent_tool
from strategist.services.enrichment import StepEnrichment, enrichment_line


def enrichment_chunks_from_result(
    resumed: Any, task_id: UUID, tool_call_id: str | None
) -> list[BaseChunk]:
    del task_id
    outcome = DurableOutcome.model_validate(resumed)
    if not outcome.succeeded:
        return []
    enriched = StepEnrichment.model_validate(outcome.result)
    action = f"Ran the site's enrichment on {enriched.step_name}"
    not_run = enriched.not_run()
    if not_run is not None:
        return summary_chunks(
            tool_call_id, action=action, result=not_run.line(), status="warn"
        )
    found = sum(a.terms_found for a in enriched.analyses)
    return summary_chunks(
        tool_call_id,
        action=action,
        result=enrichment_line(enriched),
        status="ok" if found else "empty",
    )


_ENRICHMENT_LABELS: dict[str, str] = {
    "go_process": "GO process",
    "go_function": "GO function",
    "go_component": "GO component",
    "pathway": "Pathway",
    "word": "Word",
}


class _EnrichmentLabelArgs(BaseModel):
    model_config = ConfigDict(extra="ignore")

    step_name: str = ""
    analyses: list[str] = Field(default_factory=list)
    organism: str | None = None


def _enrichment_label(kwargs: Mapping[str, Any]) -> str | None:
    parsed = _EnrichmentLabelArgs.model_validate(kwargs)
    names = [_ENRICHMENT_LABELS.get(kind, kind) for kind in parsed.analyses if kind]
    subset = 0 < len(names) < len(ALL_ENRICHMENT_ANALYSIS_TYPES)
    prefix = f"Enrichment ({', '.join(names)})" if subset else "Enrichment"
    step = parsed.step_name.strip()
    org = (parsed.organism or "").strip()
    target = f"{step} ({org})" if step and org else step or org
    if target:
        return f"{prefix}: {target}"
    return prefix if subset else None


ENRICHMENT = declare_durable_tool(
    tool_name="run_enrichment",
    estimated_duration_seconds=180,
    chunks_from_result=enrichment_chunks_from_result,
    label_from_args=_enrichment_label,
)


def _on_the_result(
    deferred: Callable[..., Awaitable[dict[str, Any]]],
) -> Callable[..., Awaitable[dict[str, Any]]]:
    @wraps(deferred)
    async def tool(
        ctx: RunContext[LeadDeps],
        wdk_step_id: int | None = None,
        analyses: list[EnrichmentAnalysisType] | None = None,
        organism: str | None = None,
    ) -> dict[str, Any]:
        step = held_result_step(ctx, wdk_step_id)
        return await deferred(
            ctx,
            wdk_step_id=step,
            analyses=list(analyses or ALL_ENRICHMENT_ANALYSIS_TYPES),
            organism=organism,
            step_name=result_named(ctx.deps.strategy_session, step),
        )

    return tool


@_on_the_result
@durable_agent_tool(ENRICHMENT)
async def run_enrichment(
    ctx: RunContext[LeadDeps],
    wdk_step_id: int | None = None,
    analyses: list[EnrichmentAnalysisType] | None = None,
    organism: str | None = None,
) -> dict[str, Any]:
    """Run the site's GO, pathway and word enrichment on a result.

    These are the analyses the site offers beside a result's table: each tests
    which GO terms, metabolic pathways or product description words occur in
    the result's genes more often than in their organism's genome. Use it to
    say what a result's genes do. It changes no step; the site keeps each
    analysis on the step, as one the researcher runs there, and a later call
    reads a finished one again instead of adding it twice. Durable: the site
    runs the analyses, which can take minutes, and the turn ends while they
    run. You are called again with each analysis's best terms by p-value, at
    most ten, with the result genes and background genes that carry each term,
    its fold enrichment, odds ratio, p-value and its Benjamini (fdr) and
    Bonferroni adjusted p-values; ``termsFound`` counts every term under the
    site's p-value cutoff, and ``genesAnalyzed`` counts the genes it tested.
    An analysis runs on one organism's genes: a result of several organisms
    is refused and names them, unless ``organism`` names one, and then only
    that organism's genes are tested.

    Args:
        wdk_step_id: A built step of this conversation's strategy. Leave it out
            for the strategy's result.
        analyses: The analyses to run, from go_process, go_function,
            go_component, pathway and word. Leave it out for all five.
        organism: The organism whose genes are tested, only one the researcher
            names. Leave it out for a result of one organism.
    """
    del ctx, wdk_step_id, analyses, organism
    msg = "run_enrichment runs on the worker via @durable_agent_tool"
    raise NotImplementedError(msg)


__all__ = [
    "ENRICHMENT",
    "enrichment_chunks_from_result",
    "run_enrichment",
]
