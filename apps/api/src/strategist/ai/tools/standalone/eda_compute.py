"""The durable differential-expression compute."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Annotated, Any
from uuid import UUID

from assistant_core.graph.tool_summary import summary_chunks
from assistant_core.platform.pydantic_base import CamelModel
from assistant_core.tasks.declaration import declare_durable_tool
from assistant_core.tasks.decorator import DurableOutcome
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, ValidationInfo
from pydantic_ai import RunContext
from pydantic_ai.ui.vercel_ai.response_types import BaseChunk

from strategist.ai.lead.deps import LeadDeps
from strategist.domain.eda_parts import EdaComparison
from strategist.platform.durable_worker import durable_agent_tool

_ESTIMATED_SECONDS = 120
_MAX_INLINE_GROUP_LABELS = 2


class EdaVariableSpecIn(CamelModel):
    """One (entity, variable) pair, as the model writes it."""

    entity_id: str
    variable_id: str


class _ComputeOutcome(CamelModel):
    """The counts a finished differential expression reports."""

    model_config = ConfigDict(extra="ignore")

    genes_tested: int
    retained_up: int
    retained_down: int
    comparison: EdaComparison


def _sides(counts: _ComputeOutcome) -> str:
    """Each side's count, named by the group it is higher in."""
    return (
        f"{counts.retained_up:,} higher in {', '.join(counts.comparison.group_b)} "
        f"and {counts.retained_down:,} higher in "
        f"{', '.join(counts.comparison.group_a)}"
    )


def _compute_chunks_from_result(
    resumed: Any,
    task_id: UUID,
    tool_call_id: str | None,
) -> list[BaseChunk]:
    del task_id
    outcome = DurableOutcome.model_validate(resumed)
    if not outcome.succeeded:
        return []
    counts = _ComputeOutcome.model_validate(outcome.result)
    retained = counts.retained_up + counts.retained_down
    return summary_chunks(
        tool_call_id,
        action="Compared the two groups of samples",
        result=f"{counts.genes_tested:,} genes tested, {_sides(counts)}",
        status="ok" if retained else "empty",
    )


class _ComputeLabelArgs(BaseModel):
    model_config = ConfigDict(extra="ignore")

    group_a_labels: list[str] = Field(default_factory=list)
    group_b_labels: list[str] = Field(default_factory=list)
    caption: str = ""


def _group_side(labels: list[str]) -> str:
    clean = [label.strip() for label in labels if label.strip()]
    if not clean:
        return ""
    if len(clean) <= _MAX_INLINE_GROUP_LABELS:
        return ", ".join(clean)
    return f"{clean[0]} (+{len(clean) - 1} more)"


def _compute_label(kwargs: Mapping[str, Any]) -> str | None:
    parsed = _ComputeLabelArgs.model_validate(kwargs)
    side_a = _group_side(parsed.group_a_labels)
    side_b = _group_side(parsed.group_b_labels)
    if side_a and side_b:
        return f"Differential expression: {side_a} vs {side_b}"
    caption = parsed.caption.strip()
    return f"Differential expression: {caption}" if caption else None


EDA_COMPUTE = declare_durable_tool(
    tool_name="run_study_comparison",
    estimated_duration_seconds=_ESTIMATED_SECONDS,
    chunks_from_result=_compute_chunks_from_result,
    label_from_args=_compute_label,
    max_concurrent_per_thread=3,
)


class _GroupA(BaseModel):
    model_config = ConfigDict(extra="ignore")

    group_a_labels: list[str] = Field(default_factory=list)


def _none_in_group_a(labels: list[str], info: ValidationInfo) -> list[str]:
    group_a = _GroupA.model_validate(info.data).group_a_labels
    shared = [label for label in group_a if label in labels]
    if shared:
        msg = (
            f"Labels named in both groups: {', '.join(shared)}. A sample cannot "
            f"be its own control, so put each label in one group only."
        )
        raise ValueError(msg)
    return labels


GroupBLabels = Annotated[list[str], AfterValidator(_none_in_group_a)]


@durable_agent_tool(EDA_COMPUTE)
async def run_study_comparison(
    ctx: RunContext[LeadDeps],
    *,
    comparator_variable: EdaVariableSpecIn,
    group_a_labels: list[str],
    group_b_labels: GroupBLabels,
    value_variable_id: str | None = None,
    caption: str = "",
) -> dict[str, Any]:
    """Run background differential expression between two sample groups (up to 3 concurrent).

    The gene identifier, measurement column (when unique), and method (DESeq for
    raw counts, limma for normalized expression) are derived from the study. Pass
    ``value_variable_id`` only when the study has multiple expression measurements
    (for example sense and antisense). For factors with >3 groups, start with PCA
    or 1-3 focal contrasts instead of all pairwise comparisons.

    Group A is the reference and group B is the comparison; positive effect size
    means higher in group B. Labels must come from the comparator vocabulary with
    no overlap. Report counts by group label.

    Args:
        ctx: Agent run context.
        comparator_variable: Sample variable on an ancestor entity separating groups.
        group_a_labels: Reference group vocabulary values.
        group_b_labels: Comparison group vocabulary values.
        value_variable_id: Explicit expression measurement id when ambiguous.
        caption: One sentence describing what the comparison shows.
    """
    del ctx, comparator_variable, group_a_labels, group_b_labels
    del value_variable_id, caption
    msg = "run_study_comparison runs on the worker via @durable_agent_tool"
    raise NotImplementedError(msg)
