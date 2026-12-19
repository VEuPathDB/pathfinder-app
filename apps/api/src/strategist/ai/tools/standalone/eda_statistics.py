"""The durable dimensionality-reduction (PCA) tool for the open study analysis."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any
from uuid import UUID

from assistant_core.graph.tool_summary import summary_chunks
from assistant_core.platform.pydantic_base import CamelModel
from assistant_core.tasks.declaration import declare_durable_tool
from assistant_core.tasks.decorator import DurableOutcome
from pydantic import BaseModel, ConfigDict
from pydantic_ai import RunContext
from pydantic_ai.ui.vercel_ai.response_types import BaseChunk

from strategist.ai.lead.deps import LeadDeps
from strategist.ai.tools.standalone.eda_compute import EdaVariableSpecIn
from strategist.domain.statistic_facts import StatisticFact
from strategist.platform.durable_worker import durable_agent_tool

_ESTIMATED_SECONDS = 120

STATISTIC_GUIDANCE = (
    "The card shows the plot and variance labels. Describe which groups separate "
    "in your own words without inventing numbers."
)


class EdaStatisticResult(CamelModel):
    """A dimensionality-reduction statistic computed by the worker."""

    model_config = ConfigDict(extra="ignore")

    statistic: StatisticFact
    guidance: str = STATISTIC_GUIDANCE


def pca_statistic(result: Any) -> StatisticFact:
    """The reduction a finished job reports, as the turn's facts hold it."""
    return EdaStatisticResult.model_validate(result).statistic


def _pca_chunks_from_result(
    resumed: Any,
    task_id: UUID,
    tool_call_id: str | None,
) -> list[BaseChunk]:
    del task_id
    outcome = DurableOutcome.model_validate(resumed)
    if not outcome.succeeded:
        return []
    fact = pca_statistic(outcome.result)
    return summary_chunks(
        tool_call_id,
        action="Ran a PCA of the samples",
        result=(
            f"{fact.value('samples')}, {fact.value('groups')}; PC1 explains "
            f"{fact.value('PC1')} of the variance and PC2 {fact.value('PC2')}"
        ),
    )


class _PcaLabelArgs(BaseModel):
    model_config = ConfigDict(extra="ignore")

    caption: str = ""


def _pca_label(kwargs: Mapping[str, Any]) -> str | None:
    caption = _PcaLabelArgs.model_validate(kwargs).caption.strip()
    return f"PCA: {caption}" if caption else None


EDA_PCA = declare_durable_tool(
    tool_name="run_study_pca",
    estimated_duration_seconds=_ESTIMATED_SECONDS,
    chunks_from_result=_pca_chunks_from_result,
    label_from_args=_pca_label,
)


@durable_agent_tool(EDA_PCA)
async def run_study_pca(
    ctx: RunContext[LeadDeps],
    *,
    color_by_variable: EdaVariableSpecIn | None = None,
    value_variable_id: str | None = None,
    caption: str = "",
) -> dict[str, Any]:
    """Run a background PCA of the open analysis's samples.

    The gene identifier, measurement column (when unique), and data format are
    derived from the study. Pass ``value_variable_id`` only if the study has
    multiple expression measurements (for example sense and antisense). Pass
    ``color_by_variable`` on an ancestor sample entity to color groups.

    Args:
        ctx: Agent run context.
        color_by_variable: Sample variable that colors the groups.
        value_variable_id: Explicit expression measurement id when ambiguous.
        caption: One sentence describing what the plot shows.
    """
    del ctx, color_by_variable, value_variable_id, caption
    msg = "run_study_pca runs on the worker via @durable_agent_tool"
    raise NotImplementedError(msg)


__all__ = [
    "EDA_PCA",
    "EdaStatisticResult",
    "pca_statistic",
    "run_study_pca",
]
