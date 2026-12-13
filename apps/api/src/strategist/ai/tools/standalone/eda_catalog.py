"""Agent tools that find an EDA study and read its shape."""

from __future__ import annotations

from assistant_core.graph.tool_summary import with_summary
from pydantic_ai import RunContext
from pydantic_ai.exceptions import ModelRetry
from pydantic_ai.messages import ToolReturn

from strategist.ai.lead.deps import LeadDeps
from strategist.ai.tools.standalone._eda_models import (
    EdaStudyCardOut,
    EdaStudyDescription,
    EdaStudySearchResult,
)
from strategist.ai.tools.standalone._eda_open import (
    dataset_study,
    record_study_read,
)
from strategist.domain.unread import Unread
from strategist.services.eda.catalog import (
    StudyCard,
    StudySearch,
    search_studies,
)
from strategist.services.eda.description import (
    UnknownEdaEntityError,
    describe_study,
    permission_facts,
)
from strategist.services.eda.private_datasets import own_dataset_cards

# A card says enough to pick the study. The whole description travels in
# describe_eda_study, on the one dataset the model picks.
_FILTER_GUIDANCE = (
    "Call open_eda_analysis first if this study is not open yet; opening it "
    "unlocks set_eda_filters, preview_eda_subset, run_eda_compute, "
    "run_eda_dimensionality_reduction, and create_eda_step (which exports an "
    "ordinary strategy step that can be combined with other searches). "
    "Filter this study with set_eda_filters. Copy an entityId and a "
    "variableId from the lists above; a variableId is only valid on the "
    "entity that declares it. Pick the filter type from the variable's "
    "own type, not from what the value looks like. Check every string "
    "value against the variable's vocabulary yourself: an invented value "
    "returns a count of zero with no error."
)

_DESCRIPTION_GUIDANCE = (
    "Every description here is cut short. Call describe_eda_study on the "
    "datasetId you pick, before opening an analysis: it reads that study in "
    "full - its entities, its variables, and what this account may do with it."
)

_OWN_GUIDANCE = "Studies marked user_submitted are this researcher's own uploads."

_NOT_HERE_GUIDANCE = (
    "A study with notHere is published on another site and cannot be opened "
    "here: open_eda_analysis refuses it. Give the researcher its notHere "
    "sentence, or open a study this site publishes."
)

_ENTITY_GUIDANCE = (
    "Call describe_eda_study again with an entity_id to read that entity's "
    "variables. A study can declare thousands, so they travel one entity at "
    "a time."
)


def _ranking_guidance(found: StudySearch) -> str:
    """What the ranking says about a study the model cannot see in it."""
    if found.ranking == "name":
        return found.guidance
    return (
        f"These are the closest studies in this site's catalog of "
        f"{found.catalog_size}. A study named by author, title or accession "
        f"that is not among them is not on this site, so offer the closest "
        f"one or ask which to use instead of searching again."
    )


def _ranking_summary(found: StudySearch) -> str:
    """The line the recorded turn carries, in the terms of the ranking."""
    if found.ranking == "name":
        return f"{len(found.cards)} studies matched"
    best = max(card.relevance for card in found.cards)
    return (
        f"{len(found.cards)} closest of {found.catalog_size} studies on this "
        f"site (best match {best:.2f})"
    )


async def search_eda_studies(
    ctx: RunContext[LeadDeps],
    query: str,
    limit: int = 5,
) -> ToolReturn[EdaStudySearchResult]:
    """Find an EDA study by what it measures.

    EDA studies are the sample-level datasets behind VEuPathDB's expression,
    phenotype and antibody-array searches. Use this when the user names a
    dataset, an experiment, a condition or a comparison - "the heat shock
    RNA-Seq data", "rodent malaria phenotypes", "febrile against normal" -
    rather than a gene attribute.

    Each result carries a ``datasetId`` (a ``DS_`` or ``EDAUD_`` id) and a
    ``studyId``. Every later EDA tool takes the ``datasetId``; never build one
    from the other. ``canSubset`` false means this account cannot count that
    study, and ``canExportRows`` false means it cannot export its rows into a
    step, so say so instead of trying. ``sites`` names the VEuPathDB sites
    that publish the study's dataset, or VEuPathDB's own site id when no
    genomics site does;
    ``notHere`` says why a study another site publishes cannot be opened here.
    The researcher's own installed uploads come first, marked
    ``user_submitted``, ahead of the site's ranking.

    Args:
        ctx: Agent run context.
        query: What the study should measure, in the user's own words.
        limit: Maximum site studies to return; the researcher's own uploads
            come first and are not counted in it.
    """
    site_id = ctx.deps.runtime.site_id
    found = await search_studies(site_id, query, limit=limit)
    match await own_dataset_cards(site_id, query):
        case Unread(reason=reason):
            own: list[StudyCard] = []
            unread = ["your own datasets were not read"]
            not_read = [f"Your own datasets were not read: {reason}."]
        case cards:
            own, unread, not_read = cards, [], []
    if not found.cards and not own:
        return with_summary(
            EdaStudySearchResult(
                guidance=" ".join(
                    [
                        (
                            f"No EDA study on this site matches {query!r}. EDA "
                            f"covers sample-level expression, phenotype and "
                            f"antibody-array datasets only. A question about gene "
                            f"attributes is answered by the site's searches, not "
                            f"by EDA."
                        ),
                        *not_read,
                    ]
                ),
            ),
            action=f"Looked up studies for {query}",
            result="; ".join(["No study matched", *unread]),
            ctx=ctx,
            status="warn" if unread else "empty",
        )
    result = EdaStudySearchResult(
        studies=[
            EdaStudyCardOut.model_validate(card, from_attributes=True)
            for card in [*own, *found.cards]
        ],
        guidance=" ".join(
            [
                *not_read,
                _ranking_guidance(found),
                _DESCRIPTION_GUIDANCE,
                *([_OWN_GUIDANCE] if own else []),
                *(
                    [_NOT_HERE_GUIDANCE]
                    if any(card.not_here for card in found.cards)
                    else []
                ),
            ]
        ),
    )
    summary = ", ".join(
        [
            *unread,
            *([f"{len(own)} of your own studies"] if own else []),
            *([_ranking_summary(found)] if found.cards else []),
        ]
    )
    return with_summary(
        result,
        action=f"Looked up studies for {query}",
        result=summary,
        ctx=ctx,
        status="warn" if unread else "ok",
    )


async def describe_eda_study(
    ctx: RunContext[LeadDeps],
    dataset_id: str,
    entity_id: str | None = None,
) -> ToolReturn[EdaStudyDescription]:
    """Read an EDA study's entity tree, and one entity's filterable variables.

    Call it first with no ``entity_id`` to get the entity tree: each entity is
    one table of records, a child entity holds several rows per parent row,
    and the counts a subset produces are per entity. Then call it again with
    the ``entity_id`` you want, to get that entity's variables. A study can
    declare thousands of variables, so they never travel all at once.

    Each variable carries the exact ``filterType`` it takes, its vocabulary or
    its declared bounds, and whether one record holds several values. A
    ``geneEntityProblem`` means the study cannot export a gene set into a
    strategy step; the analysis is still worth reading. Opening an analysis
    unlocks filtering, previewing, differential expression, PCA /
    dimensionality reduction, statistics, and step export.

    Args:
        ctx: Agent run context.
        dataset_id: The study dataset id (a DS_ or EDAUD_ id).
        entity_id: The entity whose variables to read.
    """
    entry, study = await dataset_study(ctx.deps.runtime.site_id, dataset_id)
    await record_study_read(ctx, dataset_id, entry)
    try:
        described = describe_study(
            permission_facts(entry),
            study,
            dataset_id=dataset_id,
            entity_id=entity_id,
        )
    except UnknownEdaEntityError as exc:
        raise ModelRetry(exc.guidance) from exc
    # A study can declare thousands of variables, so they travel one entity
    # at a time and the tree call carries none of them.
    variables = [] if entity_id is None else described.variables
    description = EdaStudyDescription.model_validate(
        described, from_attributes=True
    ).model_copy(
        update={
            "variables": variables,
            "guidance": _FILTER_GUIDANCE if entity_id is not None else _ENTITY_GUIDANCE,
        }
    )
    read = f"Read the study {description.display_name}"
    shape = f"{len(description.entities)} entities, {len(variables)} variables"
    if description.gene_entity_id is None:
        return with_summary(
            description,
            action=read,
            result=f"{shape}, no gene id variable",
            ctx=ctx,
            status="warn",
        )
    return with_summary(description, action=read, result=shape, ctx=ctx)
