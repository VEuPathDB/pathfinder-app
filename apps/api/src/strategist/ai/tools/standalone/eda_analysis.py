"""Agent tools that open a study analysis, subset it, and count what is left."""

from __future__ import annotations

from collections.abc import Sequence

from assistant_core.graph.tool_summary import with_summary
from pydantic_ai import RunContext
from pydantic_ai.exceptions import ModelRetry
from pydantic_ai.messages import ToolReturn
from veupathdb.domain import find_gene_entity

from strategist.ai.lead.deps import LeadDeps
from strategist.ai.tools.standalone._eda_bins import cut_histogram
from strategist.ai.tools.standalone._eda_guidance import (
    APPLIED_GUIDANCE,
    SHEET_GUIDANCE,
    entity_count_clause,
    gene_count_sentence,
    no_gene_subset_sentence,
    opened_guidance,
    preview_guidance,
)
from strategist.ai.tools.standalone._eda_models import (
    EdaAnalysisOpened,
    EdaFiltersResult,
    EdaSubsetPreviewResult,
)
from strategist.ai.tools.standalone._eda_open import (
    dataset_study,
    open_analysis,
    record_study_read,
)
from strategist.ai.tools.standalone._eda_sheet import open_sheet
from strategist.ai.tools.standalone.eda_stream_parts import (
    analysis_state_chunks_if_changed,
    eda_subset_preview_chunk,
)
from strategist.services.eda import EdaFilter, EdaStudyDetail
from strategist.services.eda.authoring import (
    SubsetPreview,
    SubsetRejectedError,
    UnknownEntityError,
    preview_subset,
)
from strategist.services.eda.binding import (
    apply_filters,
    bind_analysis,
    read_analysis,
)
from strategist.services.eda.catalog import (
    study_description,
)
from strategist.services.eda.description import (
    EdaPermissionFacts,
    permission_facts,
    variable_at,
)
from strategist.services.eda.gene_subset import gene_count, gene_subset
from strategist.services.eda.study_site import StudyOnAnotherSiteError


async def _study(
    site_id: str,
    dataset_id: str,
) -> tuple[EdaPermissionFacts, EdaStudyDetail]:
    entry, study = await dataset_study(site_id, dataset_id)
    return permission_facts(entry), study


async def open_study_analysis(
    ctx: RunContext[LeadDeps],
    dataset_id: str,
    purpose: str,
) -> ToolReturn[EdaAnalysisOpened]:
    """Open a study analysis on a study, so filters and comparisons have
    somewhere to live.

    This creates a real analysis document in the researcher's VEuPathDB
    workspace, binds it to this conversation, and unlocks the study tools for
    subset filtering, previewing, differential expression, PCA, and step
    export (which exports an ordinary strategy step that can be combined with
    other searches). The researcher sees the same analysis in the Study tab and
    on the VEuPathDB site.

    One conversation holds one open analysis at a time. Opening a second one
    replaces the binding, so open the study you actually mean after verifying
    its variables.

    ``purpose`` becomes the analysis's display name in the researcher's
    workspace, so write what the subset is for in their words - "P. berghei
    rows with successful genetic modification", not "analysis 1". The
    workspace label holds 50 characters, and a longer one is cut to fit.

    Args:
        ctx: Agent run context.
        dataset_id: A ``DS_`` or ``EDAUD_`` dataset id, never a ``STUDY_`` id.
        purpose: What this analysis is for, in the researcher's words.
    """
    site_id = ctx.deps.runtime.site_id
    entry, study = await dataset_study(site_id, dataset_id)
    gene = find_gene_entity(study, subject="strategy step")
    try:
        state = await bind_analysis(
            site_id,
            dataset_id=dataset_id,
            conversation_id=ctx.deps.state.conversation_id,
            display_name=purpose,
        )
    except StudyOnAnotherSiteError as exc:
        msg = (
            f"{exc.detail} Nothing was opened. Give the researcher this "
            f"sentence, or open a study whose sites include {site_id}."
        )
        raise ModelRetry(msg) from exc
    await record_study_read(ctx, dataset_id, entry)
    ctx.deps.state.domain.close_eda_sheet_of_another_study(dataset_id)
    opened = EdaAnalysisOpened(
        analysis_id=state.analysis_id,
        dataset_id=dataset_id,
        study_id=state.study_id,
        display_name=state.display_name,
        study_display_name=state.study_display_name,
        gene_entity_id=gene.entity_id,
        can_export_rows=state.can_export_rows,
        guidance=opened_guidance(
            gene_problem=gene.error, can_export=state.can_export_rows
        ),
    )
    return with_summary(
        opened,
        action=f"Opened the study {state.study_display_name or state.display_name}",
        ctx=ctx,
        extra=analysis_state_chunks_if_changed(state, domain=ctx.deps.state.domain),
    )


async def read_study_filter_sheet(
    ctx: RunContext[LeadDeps],
) -> ToolReturn[EdaFiltersResult]:
    """Open the filter sheet for the open study analysis.

    Lists every filterable variable with its entity id, variable id, exact
    filter type, vocabulary or range, and an example filter object. The sheet
    stays pinned under "Open study filter sheet" until filters are applied or
    the study is closed. Call this once before writing study filters.
    """
    site_id = ctx.deps.runtime.site_id
    bound = await open_analysis(ctx)
    entry, study = await _study(site_id, bound.dataset_id)
    description = await study_description(site_id, entry.study_id)
    variables = open_sheet(ctx.deps.state.domain, study, bound.dataset_id, description)
    return with_summary(
        EdaFiltersResult(
            analysis_id=bound.analysis_id,
            dataset_id=bound.dataset_id,
            sheet_pinned=True,
            guidance=SHEET_GUIDANCE,
        ),
        action="Read the filters of the study",
        result=f"{variables} filters to choose from",
        ctx=ctx,
    )


async def set_study_filters(
    ctx: RunContext[LeadDeps],
    *,
    filters: list[EdaFilter],
) -> ToolReturn[EdaFiltersResult]:
    """Replace the whole subset of the open study analysis.

    Open the filter sheet first to see valid entities, filter types,
    vocabularies, and ranges. ``filters`` replaces the entire subset (empty list
    clears it to the whole study).

    Rules: copy ``entityId`` and ``variableId`` together from one sheet entry;
    use the entry's exact ``filterType``; pick string values from its
    ``vocabulary``; append ``T00:00:00`` to date bounds; top-level entries are
    ANDed (put OR values in one ``stringSet``, or use ``multiFilter`` with
    ``operation="union"``); keep ``min <= max`` and ``left != right``.

    Args:
        ctx: Agent run context.
        filters: The complete replacement filter array.
    """
    site_id = ctx.deps.runtime.site_id
    bound = await open_analysis(ctx)
    try:
        state = await apply_filters(
            site_id,
            conversation_id=ctx.deps.state.conversation_id,
            analysis_id=bound.analysis_id,
            dataset_id=bound.dataset_id,
            filters=filters,
        )
    except SubsetRejectedError as exc:
        msg = (
            f"{' '.join(exc.messages)} The valid values are listed above; do not "
            f"request the sheet again."
        )
        raise ModelRetry(msg) from exc
    ctx.deps.state.domain.close_eda_sheet()
    return with_summary(
        EdaFiltersResult(
            applied=True,
            analysis_id=bound.analysis_id,
            dataset_id=bound.dataset_id,
            num_filters=state.num_filters,
            filter_summaries=state.filter_summaries,
            guidance=APPLIED_GUIDANCE,
        ),
        action="Set the study filters",
        result=f"{state.num_filters} filters: {'; '.join(state.filter_summaries)}",
        ctx=ctx,
        extra=analysis_state_chunks_if_changed(state, domain=ctx.deps.state.domain),
    )


async def _gene_sentence(
    site_id: str,
    *,
    study: EdaStudyDetail,
    preview: SubsetPreview,
    filters: Sequence[EdaFilter],
) -> str:
    """What the count of ``entity_id`` means for the genes a step exports.

    A count of the gene entity itself counts rows, so it states genes too.
    """
    subset = gene_subset(study, filters)
    if subset.gene_entity_id is None:
        return ""
    if not subset.filters_genes:
        return no_gene_subset_sentence(preview, subset=subset)
    genes = await gene_count(
        site_id, study=study, entity_id=subset.gene_entity_id, filters=filters
    )
    return gene_count_sentence(genes, subset=subset)


async def preview_study_subset(
    ctx: RunContext[LeadDeps],
    *,
    entity_id: str,
    distribution_variable_id: str | None = None,
    caption: str = "",
) -> ToolReturn[EdaSubsetPreviewResult]:
    """Count what the open analysis's filters select, on one entity.

    Call this after updating filters, before you tell the researcher a
    number and before exporting a step. It returns the filtered count and the
    unfiltered count for that entity, so the effect of the subset is visible.

    ``entity_id`` decides WHAT is counted, and it is independent of which
    entities the filters name: a filter on a child entity restricts the parent
    to parents that still have a surviving child, and a filter on a parent
    restricts the child to children under a surviving parent.

    Name ``distribution_variable_id`` to also get that variable's histogram
    under the subset. That is what shows the researcher the shape of what is
    left.

    A count of zero is a real answer, not an error. Say which filter emptied
    the subset and offer one concrete way to widen it.

    Write ``caption`` whenever you ask for a histogram. It is the one sentence
    printed under the plot, so it says what the plot SHOWS in the
    researcher's terms - "Distribution of per-gene sense counts across the 12
    febrile and normal samples" - never an internal name and never a repeat of
    the numbers, which the figure already carries.

    Args:
        ctx: Agent run context.
        entity_id: The entity whose records are counted.
        distribution_variable_id: A variable on that entity to histogram.
        caption: One sentence describing what the distribution shows.
    """
    site_id = ctx.deps.runtime.site_id
    bound = await open_analysis(ctx)
    analysis = await read_analysis(site_id, analysis_id=bound.analysis_id)
    filters = analysis.descriptor.subset.descriptor
    try:
        preview = await preview_subset(
            site_id,
            dataset_id=bound.dataset_id,
            entity_id=entity_id,
            filters=filters,
            distribution_variable_id=distribution_variable_id,
        )
    except UnknownEntityError as exc:
        msg = f"{exc.message} Call preview_study_subset again with one of them."
        raise ModelRetry(msg) from exc
    _entry, study = await _study(site_id, bound.dataset_id)
    variable = variable_at(study, entity_id, distribution_variable_id)
    statistics = (
        None if preview.distribution is None else preview.distribution.statistics
    )
    gene_sentence = await _gene_sentence(
        site_id,
        study=study,
        preview=preview,
        filters=filters,
    )
    counted = preview_guidance(
        preview_count=preview.count,
        unfiltered_count=preview.unfiltered_count,
        entity_display_name=preview.entity_display_name,
        has_filters=bool(filters),
        is_multi_valued=variable is not None and variable.is_multi_valued,
        num_missing_cases=0 if statistics is None else statistics.num_missing_cases,
    )
    cut = cut_histogram(
        preview.distribution,
        data_shape=None if variable is None else variable.data_shape,
    )
    result = EdaSubsetPreviewResult(
        entity_id=preview.entity_id,
        entity_display_name=preview.entity_display_name,
        count=preview.count,
        unfiltered_count=preview.unfiltered_count,
        variable_id=distribution_variable_id,
        variable_display_name="" if variable is None else variable.display_name,
        is_multi_valued=variable is not None and variable.is_multi_valued,
        labels=cut.labels,
        values=cut.values,
        bin_total=cut.total,
        bins_note=cut.note,
        num_var_values=0 if statistics is None else statistics.num_var_values,
        num_missing_cases=0 if statistics is None else statistics.num_missing_cases,
        distribution_note=preview.distribution_note,
        guidance=" ".join(part for part in (counted, gene_sentence) if part),
    )
    chunk = eda_subset_preview_chunk(
        dataset_id=bound.dataset_id,
        analysis_id=bound.analysis_id,
        preview=preview,
        variable_id=distribution_variable_id,
        variable_display_name=result.variable_display_name,
        is_multi_valued=result.is_multi_valued,
        caption=caption,
    )
    return with_summary(
        result,
        action="Counted the subset",
        result=entity_count_clause(preview),
        ctx=ctx,
        status="ok" if preview.count else "empty",
        extra=[chunk],
    )
