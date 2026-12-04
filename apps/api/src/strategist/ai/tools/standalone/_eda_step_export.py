from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from assistant_core.graph.tool_summary import with_summary
from pydantic import Field
from pydantic_ai import RunContext
from pydantic_ai.messages import ToolReturn
from pydantic_ai.ui.vercel_ai.response_types import DataChunk
from veupathdb.domain.strategy import StrategyStepNode
from veupathdb.errors import ValidationError
from veupathdb_mcp import ToolErrorPayload

from strategist.ai.lead.sub_agent_tools import LeadDeps
from strategist.ai.tools.standalone._eda_step_cut import Rescaled
from strategist.ai.tools.standalone._eda_step_write import ExportJoin
from strategist.ai.tools.standalone._validation_helpers import get_graph
from strategist.ai.tools.standalone.strategy_refusals import wdk_refused_the_edit
from strategist.ai.tools.standalone.stream_parts import (
    graph_snapshot_chunk,
    strategy_link_chunk,
)
from strategist.domain.eda_parts import EdaComparison, EdaEffectDirection
from strategist.domain.eda_thread import ConversationAnalysisView, EdaExport
from strategist.domain.strategy.operational_spec import OperationalSpec
from strategist.domain.strategy.session import StrategyGraph, StrategySession
from strategist.domain.strategy.spec_edit_guard import spec_stated_values
from strategist.domain.strategy.step_words import StampedKind, StepWords, step_words
from strategist.services.eda.compute import VolcanoThresholds
from strategist.services.eda.direction import selection_sentence
from strategist.services.eda.steps import EdaStepPlan
from strategist.services.strategies.commit import CommitResult
from strategist.services.strategies.context import StrategyMutationContext
from strategist.services.strategies.graph_outcome import outcome_for_graph
from strategist.services.strategies.sync import SyncResult
from strategist.services.strategies.sync_state import ensure_sync_state


class EdaStepCreated(EdaExport):
    """What the researcher's strategy now holds, and what to say about it."""

    wdk_strategy_id: int | None = None
    wdk_url: str | None = None
    guidance: str = ""
    # Every step that left with the one this export took the place of.
    dropped_step_ids: list[str] = Field(default_factory=list)
    # The combine that joined this export to a step the strategy held.
    join: ExportJoin | None = None
    # The genes a compute export kept, named by the group they are higher in.
    selection: str | None = None


@dataclass(frozen=True)
class ExportCut:
    binding: ConversationAnalysisView
    plan: EdaStepPlan
    thresholds: VolcanoThresholds | None
    rescaled: Rescaled | None
    comparison: EdaComparison | None

    @property
    def direction(self) -> EdaEffectDirection:
        return (
            "upAndDown" if self.thresholds is None else self.thresholds.effect_direction
        )


def export_context(
    ctx: RunContext[LeadDeps],
    spec: OperationalSpec | None,
    stamped: Mapping[str, StampedKind],
) -> StrategyMutationContext:
    """The context a write runs under, measured against ``spec``.

    The export knows which plugin reads its document, so the kind is stored
    with the step it writes.
    """
    runtime = ctx.deps.runtime
    words = StepWords() if spec is None else step_words(spec)
    return StrategyMutationContext(
        site_id=runtime.site_id,
        strategy_session=runtime.strategy_session,
        conversation_id=ctx.deps.state.conversation_id,
        db_session_factory=runtime.db_session_factory,
        stated_criteria=(
            frozenset() if spec is None else frozenset(c.id for c in spec.criteria)
        ),
        stated_structure=None if spec is None else spec.structure,
        step_words=words.model_copy(update={"analysis_kinds": dict(stamped)}),
        stated_values={} if spec is None else spec_stated_values(spec),
        user_prompt=ctx.deps.state.request_the_thread_answers,
    )


def the_graph(session: StrategySession) -> StrategyGraph:
    graph = get_graph(session, None)
    if graph is None:
        title = "No active strategy"
        detail = "The conversation holds no strategy to add the step to."
        raise ValidationError(title=title, detail=detail)
    return graph


def _record_the_build(ctx: RunContext[LeadDeps], commit: CommitResult) -> None:
    """Take the exported step as this turn's build.

    A commit that did not sync left the step off VEuPathDB: it is a draft on
    the thread with no size, so the turn records no build and the ledger keeps
    the last one that reached the site.
    """
    sync = commit.sync_result
    if sync is None:
        return
    session = ctx.deps.runtime.strategy_session
    ctx.deps.state.record_build(
        outcome_for_graph(
            graph=session.get_graph(None),
            sync_state=ensure_sync_state(session),
            failed_step_ids=commit.failed_step_ids,
        ),
    )


def _landed(step_id: str, replace_step_id: str | None, join: ExportJoin | None) -> str:
    """The one line this export is summarized by."""
    if replace_step_id is not None:
        return f"Step {step_id} replaced {replace_step_id}"
    if join is not None:
        side = f", {step_id} first" if join.export_first else ""
        joined = f"{join.joined_step_id} ({join.operator.value})"
        return f"Step {step_id} combined with {joined}{side}"
    return f"Step {step_id} added to the strategy"


def _export_metadata(
    session: StrategySession, graph: StrategyGraph, sync: SyncResult | None
) -> list[DataChunk]:
    """The graph snapshot, and the link to the strategy once the site holds it."""
    metadata: list[DataChunk] = [graph_snapshot_chunk(session, graph)]
    if sync is not None and sync.wdk_url is not None:
        metadata.append(
            strategy_link_chunk(
                strategy_id=graph.id, url=sync.wdk_url, title=graph.name
            )
        )
    return metadata


def _guidance(wdk_strategy_id: int | None, *, is_compute_backed: bool) -> str:
    kind = "the volcano's retained genes" if is_compute_backed else "the subset"
    strategy = (
        f"It is VEuPathDB strategy {wdk_strategy_id}."
        if wdk_strategy_id is not None
        else "VEuPathDB has not accepted it yet."
    )
    return (
        f"The step holds {kind} and behaves like any other step from now on: "
        f"combine it, transform it or save it. {strategy}"
    )


def export_landed(
    ctx: RunContext[LeadDeps],
    cut: ExportCut,
    *,
    node: StrategyStepNode,
    graph: StrategyGraph,
    result: CommitResult,
    replace_step_id: str | None,
    join: ExportJoin | None,
) -> ToolReturn[EdaStepCreated | ToolErrorPayload]:
    plan, thresholds = cut.plan, cut.thresholds
    sync = result.sync_result
    metadata = _export_metadata(ctx.deps.runtime.strategy_session, graph, sync)
    wdk_strategy_id = sync.wdk_strategy_id if sync is not None else None
    created = EdaStepCreated(
        search_name=node.search_name,
        step_id=node.id,
        dataset_id=cut.binding.dataset_id,
        analysis_id=cut.binding.analysis_id,
        is_compute_backed=plan.is_compute_backed,
        effect_size_threshold=plan.binding.effect_size_threshold,
        significance_threshold=(
            None if thresholds is None else thresholds.significance_threshold
        ),
        effect_direction=cut.direction if plan.is_compute_backed else None,
        wdk_strategy_id=wdk_strategy_id,
        wdk_url=sync.wdk_url if sync is not None else None,
        guidance=" ".join(
            [
                _guidance(wdk_strategy_id, is_compute_backed=plan.is_compute_backed),
                *([] if cut.rescaled is None else [cut.rescaled.sentence]),
            ]
        ),
        replaced_step_id=replace_step_id,
        dropped_step_ids=list(result.dropped_step_ids),
        join=join,
        selection=(
            None
            if cut.comparison is None
            else selection_sentence(
                cut.comparison,
                cut.direction,
                count=None if sync is None else sync.counts.get(node.id),
            )
        ),
    )
    ctx.deps.state.turn_markers.eda_export = created
    ctx.deps.state.turn_markers.edited = True
    _record_the_build(ctx, result)
    refusal = wdk_refused_the_edit(result)
    if refusal is not None:
        return with_summary(
            refusal,
            f"VEuPathDB refused the step for {node.id}",
            ctx=ctx,
            status="warn",
            extra=metadata,
        )
    landed = _landed(node.id, replace_step_id, join)
    return with_summary(created, landed, ctx=ctx, extra=metadata)
