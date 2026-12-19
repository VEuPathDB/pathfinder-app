from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from strategist.platform.refusals import ProblemsRefusal
from strategist.services.eda.analysis_kinds import (
    AnalysisDocumentError,
    AnalysisSearchError,
)

_PLACED = (
    " Place the analysis's genes in the strategy with export_study_subset or "
    "export_de_genes, or recut an export the strategy holds with placement replace."
)


_KEPT = (
    " The strategy holds a step on this search that an export wrote: keep that "
    "step as it is, and change the steps around it with update_leaf_params or "
    "delete_step instead of restating it."
)


def placed_by_create_study_step(refused: AnalysisSearchError) -> ProblemsRefusal:
    return ProblemsRefusal(refused.problems(_PLACED))


def document_refused(refused: AnalysisDocumentError) -> ProblemsRefusal:
    return ProblemsRefusal(
        refused.placed.problems(_PLACED).plus(refused.kept.problems(_KEPT))
    )


@contextmanager
def analysis_searches_placed() -> Iterator[None]:
    try:
        yield
    except AnalysisSearchError as refused:
        raise placed_by_create_study_step(refused) from refused


__all__ = [
    "analysis_searches_placed",
    "document_refused",
    "placed_by_create_study_step",
]
