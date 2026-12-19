"""Normalize exported differential-expression analyses for VEuPathDB notebooks."""

from __future__ import annotations

from veupathdb.eda import (
    EdaAnalysisDescriptor,
    EdaAnalysisDetail,
    EdaComputation,
    EdaDifferentialExpressionConfig,
    EdaDimensionalityReductionConfig,
    EdaDimensionalityReductionDescriptor,
    EdaOtherVisualizationDescriptor,
    EdaVisualization,
    EdaVolcanoConfiguration,
    EdaVolcanoDescriptor,
)

from strategist.services.eda.compute import VolcanoThresholds, analysis_computation

DE_COMPUTATION_ID = "de_1"
VOLCANO_VISUALIZATION_ID = "volcano_1"
PCA_COMPUTATION_ID = "pca_1"
PCA_VISUALIZATION_ID = "pca_1"


def _volcano(
    computation: EdaComputation, thresholds: VolcanoThresholds
) -> EdaVisualization:
    """The computation's first volcano at this cut, or a new one.

    Normalized to ``volcano_1`` so VEuPathDB's differential expression notebook
    binds it directly. Keeps stored plot settings beside the thresholds.
    """
    cut = thresholds.model_dump()
    for visualization in computation.visualizations:
        match visualization.descriptor:
            case EdaVolcanoDescriptor() as volcano:
                configuration = volcano.configuration.model_copy(update=cut)
                return visualization.model_copy(
                    update={
                        "visualization_id": VOLCANO_VISUALIZATION_ID,
                        "descriptor": volcano.model_copy(
                            update={"configuration": configuration}
                        ),
                    }
                )
            case _:
                continue
    return EdaVisualization(
        visualization_id=VOLCANO_VISUALIZATION_ID,
        descriptor=EdaVolcanoDescriptor(
            configuration=EdaVolcanoConfiguration.model_validate(cut)
        ),
    )


def _pca_scatterplot() -> EdaVisualization:
    return EdaVisualization(
        visualization_id=PCA_VISUALIZATION_ID,
        descriptor=EdaOtherVisualizationDescriptor(
            type="scatterplot", configuration={"valueSpecConfig": "Raw"}
        ),
    )


def _pca_shell(config: EdaDifferentialExpressionConfig) -> EdaComputation:
    return EdaComputation(
        computation_id=PCA_COMPUTATION_ID,
        descriptor=EdaDimensionalityReductionDescriptor(
            configuration=EdaDimensionalityReductionConfig(
                identifier_variable=config.identifier_variable,
                value_variable=config.value_variable,
                data_format="rawCounts",
            )
        ),
        visualizations=[_pca_scatterplot()],
    )


def _normalized_pca(
    others: list[EdaComputation], config: EdaDifferentialExpressionConfig
) -> tuple[EdaComputation, list[EdaComputation]]:
    index = next(
        (
            i
            for i, comp in enumerate(others)
            if isinstance(comp.descriptor, EdaDimensionalityReductionDescriptor)
        ),
        None,
    )
    if index is None:
        return _pca_shell(config), others
    remaining = list(others)
    found = remaining.pop(index)
    vizs = list(found.visualizations)
    scatter_index = next(
        (i for i, v in enumerate(vizs) if v.descriptor.type == "scatterplot"),
        None,
    )
    if scatter_index is None:
        vizs.insert(0, _pca_scatterplot())
    else:
        vizs[scatter_index] = vizs[scatter_index].model_copy(
            update={"visualization_id": PCA_VISUALIZATION_ID}
        )
    normalized = found.model_copy(
        update={"computation_id": PCA_COMPUTATION_ID, "visualizations": vizs}
    )
    return normalized, remaining


def compute_export_descriptor(
    analysis: EdaAnalysisDetail, thresholds: VolcanoThresholds
) -> EdaAnalysisDescriptor:
    """The comparison first as ``de_1``/``volcano_1``, then ``pca_1``, then the rest.

    The bridge plugin takes the first computation holding a volcano with both
    thresholds, and VEuPathDB's differential expression notebook expects fixed
    ``de_1``, ``volcano_1``, and ``pca_1`` ids so it opens without crashing.
    """
    compared = analysis_computation(analysis)
    held = compared.computation
    exported = held.model_copy(
        update={
            "computation_id": DE_COMPUTATION_ID,
            "visualizations": [_volcano(held, thresholds)],
        }
    )
    others = list(analysis.descriptor.computations)
    del others[others.index(held)]
    pca, remaining = _normalized_pca(others, compared.descriptor.configuration)
    return analysis.descriptor.model_copy(
        update={"computations": [exported, pca, *remaining]}
    )
