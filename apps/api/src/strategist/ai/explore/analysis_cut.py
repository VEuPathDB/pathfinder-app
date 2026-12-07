from __future__ import annotations

from pydantic_ai import ModelRetry, RunContext

from strategist.ai.lead.deps import LeadDeps
from strategist.ai.tools.standalone.analysis_offer import offered_step
from strategist.domain.gene_homes import TRANSCRIPT_RECORD_CLASS
from strategist.domain.refusal import Check, Problems, RefusalKey
from strategist.platform.refusals import problems_of_retry
from strategist.services.eda.analysis_kinds import AnalysisSearchError
from strategist.services.eda.gene_subset import NoGeneSubsetError
from strategist.services.experiment.reading_count import (
    MintedCut,
    ProposedReading,
    ProposedReadingDraft,
)
from strategist.services.experiment.variant_comparison import (
    VariantInput,
    VariantSpec,
)


async def minted_cut(
    ctx: RunContext[LeadDeps], proposal: ProposedReading
) -> MintedCut | Problems | None:
    asked = proposal.analysis_cut
    if asked is None:
        return None
    key = RefusalKey(
        check=Check.PROPOSAL_SEARCH, criterion=proposal.title, search=asked.label
    )
    try:
        step = await offered_step(ctx.deps.state.conversation_id, asked.volcano)
    except NoGeneSubsetError as refused:
        return Problems.one(key, refused.retry)
    except ModelRetry as refused:
        return problems_of_retry(refused, key)
    return MintedCut(
        search=VariantSpec(
            label=asked.label,
            search_name=step.node.search_name,
            parameters=dict(step.node.parameters),
            record_type=TRANSCRIPT_RECORD_CLASS,
        ),
        cut=step.cut,
        shown=step.shown,
    )


def named_with_analysis_cut(
    draft: ProposedReadingDraft, search: VariantInput, refused: AnalysisSearchError
) -> Problems:
    key = RefusalKey(
        check=Check.UNBUILT_EDA_CRITERION, criterion=draft.title, search=search.label
    )
    return Problems.one(
        key,
        f"{refused.facts(search.search_name)} Leave it out of searches and name "
        "the analysis's genes with analysis_cut: its volcano with the comparison's "
        "cut, or no volcano for the subset's genes.",
    )


def cut_alone_over_a_strategy(
    ctx: RunContext[LeadDeps], proposal: ProposedReading
) -> Problems:
    graph = ctx.deps.strategy_session.get_graph(None)
    held = graph is not None and graph.primary_root_id() is not None
    if not held or not proposal.cut_alone or proposal.onto_strategy is not None:
        return Problems()
    return Problems.one(
        RefusalKey(check=Check.PROPOSAL_SHAPE, criterion=proposal.title),
        "The conversation holds a strategy, and the analysis's step joins a "
        "strategy but does not take its place. Join the cut to the strategy with "
        "onto_strategy.",
    )


__all__ = ["cut_alone_over_a_strategy", "minted_cut", "named_with_analysis_cut"]
