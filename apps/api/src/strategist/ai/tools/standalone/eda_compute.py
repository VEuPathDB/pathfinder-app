"""The durable differential-expression compute."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Annotated, Any, Literal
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
    identifier_variable: EdaVariableSpecIn,
    value_variable: EdaVariableSpecIn,
    comparator_variable: EdaVariableSpecIn,
    group_a_labels: list[str],
    group_b_labels: GroupBLabels,
    method: Literal["DESeq", "limma"] = "DESeq",
    caption: str = "",
) -> dict[str, Any]:
    """Run differential expression on the open study analysis, on the worker.

    This compares two groups of samples and reports, per gene, an effect size
    and a p-value. It runs in the background (up to 3 concurrently per conversation;
    each job takes roughly 30-90s on the compute cluster): the turn ends
    cleanly, the researcher sees progress, and you are called again with the
    result when the batch finishes.

    Planning restraint for multi-group studies: when a factor has more than
    3 groups, do NOT launch all pairwise ``N choose 2`` contrasts in one turn.
    Start with PCA or 1-3 biologically motivated focal or pooled contrasts,
    and confirm before running a large pairwise matrix.

    Use it when the question is a comparison - "up in febrile samples",
    "different between the mutant and the wild type", "responds to heat shock".

    Choosing the arguments from the study's entity description:

    - ``identifier_variable`` is the gene column, and it is the reserved
      variable ``VEUPATHDB_GENE_ID``.
    - ``value_variable`` is the measurement column on the SAME entity. It is
      one of the reserved ids ``SEQUENCE_READ_COUNT``,
      ``SEQUENCE_READ_COUNT_SENSE``, ``SEQUENCE_READ_COUNT_ANTISENSE``,
      ``NORMALIZED_EXPRESSION`` or ``NORMALIZED_INTENSITY``.
    - ``comparator_variable`` is the sample-level variable that separates the
      two groups, and it lives on an ANCESTOR entity of the expression data.
    - ``group_a_labels`` is the reference group and ``group_b_labels`` is the
      comparison group. Every label must be a value in the comparator
      variable's vocabulary, and no label may be in both groups. A positive
      effect size means the gene is higher in group B than in group A.
    - ``method`` is ``DESeq`` for raw counts and ``limma`` for normalized array
      data. ``DESeq2`` is not a value.

    The result carries the job's identity, the number of genes tested, and how
    many pass the default thresholds of effect size 1 and p-value 0.05, split
    into the genes higher in each group. ``comparison`` holds both groups'
    labels and ``signRule`` states the sign in them. Tell the researcher those
    numbers by group label, never as "up" or "down".

    Always write ``caption``. It is the one sentence printed under the plot,
    so it says what the comparison SHOWS in the researcher's terms - "Genes
    that differ between febrile and normal samples" - never an internal name
    and never a repeat of the numbers, which the figure already carries.

    Args:
        ctx: Agent run context.
        identifier_variable: The gene column.
        value_variable: The measurement column, on the same entity.
        comparator_variable: The sample variable separating the groups.
        group_a_labels: The reference group's vocabulary values.
        group_b_labels: The comparison group's vocabulary values.
        method: DESeq for counts, limma for normalized arrays.
        caption: One sentence describing what the comparison shows.
    """
    del (
        ctx,
        identifier_variable,
        value_variable,
        comparator_variable,
        group_a_labels,
        group_b_labels,
        method,
        caption,
    )
    msg = "run_study_comparison runs on the worker via @durable_agent_tool"
    raise NotImplementedError(msg)
