from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from veupathdb.domain.strategy import StrategyStepNode

from strategist.ai.tools.standalone._eda_step_cut import (
    opened_analysis,
    planned_export,
)
from strategist.ai.tools.standalone._eda_step_guard import volcano_thresholds
from strategist.domain.eda_parts import VolcanoCut
from strategist.domain.strategy.operational_spec import AnalysisCut


@dataclass(frozen=True)
class OfferedStep:
    node: StrategyStepNode
    shown: str
    cut: AnalysisCut


async def offered_step(
    conversation_id: UUID, volcano: VolcanoCut | None
) -> OfferedStep:
    binding, analysis = await opened_analysis(conversation_id)
    thresholds = volcano_thresholds(analysis, volcano)
    plan = await planned_export(binding, analysis, thresholds=thresholds)
    node = plan.node
    return OfferedStep(
        node=node,
        shown=node.display_name or plan.binding.words,
        cut=AnalysisCut(
            volcano=volcano,
            analysis_id=binding.analysis_id,
            step_digest=plan.gene_digest,
        ),
    )


__all__ = ["OfferedStep", "offered_step"]
