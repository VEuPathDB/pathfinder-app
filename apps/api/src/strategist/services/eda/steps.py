"""The open analysis, turned into a step in the researcher's strategy."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, replace

from veupathdb.domain.parameters import ParameterCanonicalizer, StringValue, wire_map
from veupathdb.domain.strategy import StrategyStepNode
from veupathdb.eda import EdaAnalysisDetail, EdaNewAnalysis
from veupathdb.wdk import WDKSearch
from veupathdb_mcp.catalog import (
    COMPUTE_QUERY,
    SUBSET_QUERY,
    adapt_param_specs_from_search,
)

from strategist.domain.strategy.analysis_binding import AnalysisBinding, AnalysisKind
from strategist.domain.strategy.step_words import StampedKind
from strategist.services.eda.compute import VolcanoThresholds, analysis_comparison
from strategist.services.eda.dataset_searches import dataset_export_search
from strategist.services.eda.direction import direction_sentence
from strategist.services.eda.export import (
    ExportReading,
    GeneBasis,
    analysis_binding,
    eda_step_request,
    gene_basis,
)
from strategist.services.strategies.user_dataset_searches import (
    user_dataset_export_search,
)


def eda_search_name(*, is_compute_backed: bool) -> str:
    """The generic EDA-backed search for each of the two exports."""
    return COMPUTE_QUERY if is_compute_backed else SUBSET_QUERY


@dataclass(frozen=True, slots=True)
class EdaStepPlan:
    """The step one export produces, which of the two exports it is, and what
    it selects."""

    node: StrategyStepNode
    is_compute_backed: bool
    binding: AnalysisBinding
    basis: GeneBasis

    @property
    def gene_digest(self) -> str:
        decided = [self.node.search_name, self.basis.model_dump(mode="json")]
        written = json.dumps(decided, sort_keys=True).encode()
        return hashlib.sha256(written).hexdigest()

    @property
    def stamped(self) -> StampedKind:
        """The plugin that reads the step's document: the export decides it."""
        return StampedKind(
            search_name=self.node.search_name,
            kind=AnalysisKind.COMPUTE
            if self.is_compute_backed
            else AnalysisKind.SUBSET,
        )


def eda_step_node(
    analysis: EdaAnalysisDetail,
    *,
    dataset_id: str,
    thresholds: VolcanoThresholds | None,
    reading: ExportReading,
) -> EdaStepPlan:
    """The step this analysis exports. Thresholds select the compute export.

    Each export runs the generic search of its kind. A compute export is named
    by the genes its direction keeps.
    """
    is_compute_backed = thresholds is not None
    request = eda_step_request(
        analysis,
        dataset_id=dataset_id,
        effect_size_threshold=(
            None if thresholds is None else thresholds.effect_size_threshold
        ),
        significance_threshold=(
            None if thresholds is None else thresholds.significance_threshold
        ),
        effect_direction=(
            "upAndDown" if thresholds is None else thresholds.effect_direction
        ),
        use_adjusted_p_value=(
            False if thresholds is None else thresholds.use_adjusted_p_value
        ),
    )
    node = StrategyStepNode(
        search_name=eda_search_name(is_compute_backed=is_compute_backed),
        parameters={
            name: StringValue(value=value)
            for name, value in request.wdk_parameters().items()
        },
        display_name=(
            analysis.display_name or None
            if thresholds is None
            else direction_sentence(
                analysis_comparison(analysis), thresholds.effect_direction
            )
        ),
    )
    spec = EdaNewAnalysis.model_validate_json(request.eda_analysis_spec)
    binding = analysis_binding(
        dataset_id,
        spec,
        node.parameters,
        reads_a_volcano=is_compute_backed,
        reading=reading,
    )
    return EdaStepPlan(
        node=node,
        is_compute_backed=is_compute_backed,
        binding=binding,
        basis=gene_basis(analysis, dataset_id=dataset_id, thresholds=thresholds),
    )


async def _own_search(site_id: str, plan: EdaStepPlan) -> WDKSearch | None:
    dataset_id = plan.binding.dataset_id
    uploaded = await user_dataset_export_search(
        site_id, dataset_id, reads_a_volcano=plan.is_compute_backed
    )
    if uploaded is not None:
        return uploaded
    return await dataset_export_search(
        site_id, dataset_id, is_compute_backed=plan.is_compute_backed
    )


async def on_the_sites_own_search(site_id: str, plan: EdaStepPlan) -> EdaStepPlan:
    """The plan on the site's own search of the study, when the site has one.

    An upload runs the user-dataset search of its type, and a curated study
    runs the subset or compute search the site presets to that study. Each
    takes the same two parameters, each read as the kind that search declares,
    and answers the same genes; the site opens it where the researcher edits
    the analysis.
    """
    search = await _own_search(site_id, plan)
    if search is None:
        return plan
    parameters = ParameterCanonicalizer(adapt_param_specs_from_search(search)).held(
        wire_map(plan.node.parameters)
    )
    node = plan.node.model_copy(
        update={"search_name": search.url_segment, "parameters": parameters}
    )
    binding = plan.binding.model_copy(update={"step_parameters": dict(parameters)})
    return replace(plan, node=node, binding=binding)
