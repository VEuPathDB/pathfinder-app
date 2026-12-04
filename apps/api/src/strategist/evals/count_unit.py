"""Whether a reply counts a strategy's steps in the noun the site counts them in."""

from __future__ import annotations

from collections.abc import Iterable

from veupathdb.domain.strategy import StrategyAst

from strategist.ai.lead.reply_claims import counts_in_the_wrong_unit
from strategist.evals.case import ExpectedOutcome
from strategist.evals.phrases import shown
from strategist.evals.scoring import ObservedOutcome, sourced_counts


def counts_in_genes(reply_text: str, ast: StrategyAst) -> bool:
    """Whether the reply names no count of the strategy's steps in the record
    type, where the site counts that record type in another noun."""
    return states_counts_in_genes(
        reply_text, ast.record_type, (ast.step_counts or {}).values()
    )


def states_counts_in_genes(text: str, record_type: str, held: Iterable[int]) -> bool:
    return not counts_in_the_wrong_unit(text, record_type, held)


def with_read_unit(
    expected: ExpectedOutcome, observed: ObservedOutcome
) -> ObservedOutcome:
    return observed.model_copy(
        update={"counts_in_genes": answered_in_genes(expected, observed)}
    )


def answered_in_genes(
    expected: ExpectedOutcome, observed: ObservedOutcome
) -> bool | None:
    source = expected.count_source
    if observed.built_strategy or source is None:
        return observed.counts_in_genes
    sourced = sourced_counts(expected=expected, observed=observed)
    if not sourced:
        return None
    text = shown(observed.facts_text, observed.reply_text)
    return states_counts_in_genes(text, source.record_type, sourced)


__all__ = ["answered_in_genes", "counts_in_genes", "with_read_unit"]
