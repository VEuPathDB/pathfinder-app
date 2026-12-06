from __future__ import annotations

from collections.abc import Sequence
from typing import Final

from assistant_core.graph.tool_summary import count_noun
from assistant_core.platform.pydantic_base import CamelModel
from pydantic import ConfigDict, Field
from veupathdb_mcp.wdk.enrichment import (
    BackgroundSource,
    EnrichmentAnalysisType,
    EnrichmentResult,
    EnrichmentService,
    EnrichmentTerm,
)

TERMS_SHOWN: Final = 10
GENES_SHOWN: Final = 20

ANALYSIS_NAMES: Final[dict[EnrichmentAnalysisType, str]] = {
    "go_process": "GO biological process",
    "go_function": "GO molecular function",
    "go_component": "GO cellular component",
    "pathway": "pathway",
    "word": "word",
}


class AnalysisTerms(CamelModel):
    model_config = ConfigDict(frozen=True)

    analysis_type: EnrichmentAnalysisType
    genes_analyzed: int = 0
    terms_found: int = 0
    terms: list[EnrichmentTerm] = Field(default_factory=list)
    error: str | None = None
    refused: bool = False


class NotRun(CamelModel):
    model_config = ConfigDict(frozen=True)

    reason: str
    refused: bool

    def line(self) -> str:
        return f"{'Refused' if self.refused else 'Failed'}: {self.reason}"


class StepEnrichment(CamelModel):
    model_config = ConfigDict(frozen=True)

    wdk_step_id: int
    step_name: str
    organism: str | None = None
    analyses: list[AnalysisTerms]

    def term_genes(self) -> list[str]:
        return [g for a in self.analyses for t in a.terms for g in t.genes]

    def not_run(self) -> NotRun | None:
        failed = [
            NotRun(reason=a.error, refused=a.refused)
            for a in self.analyses
            if a.error is not None
        ]
        if not failed or len(failed) < len(self.analyses):
            return None
        return next((f for f in failed if not f.refused), failed[0])


def _best(term: EnrichmentTerm) -> tuple[bool, float]:
    return term.p_value is None, term.p_value or 0.0


def shown_terms(result: EnrichmentResult) -> AnalysisTerms:
    best = sorted(result.terms, key=_best)[:TERMS_SHOWN]
    return AnalysisTerms(
        analysis_type=result.analysis_type,
        genes_analyzed=result.total_genes_analyzed,
        terms_found=len(result.terms),
        terms=[t.model_copy(update={"genes": t.genes[:GENES_SHOWN]}) for t in best],
        error=result.error,
        refused=result.refused,
    )


async def enrich_step(
    site_id: str,
    wdk_step_id: int,
    analyses: Sequence[EnrichmentAnalysisType],
    *,
    organism: str | None,
    step_name: str,
) -> StepEnrichment:
    service = EnrichmentService(BackgroundSource(organism=organism))
    results, _refused = await service.run_batch(
        site_id=site_id, analysis_types=list(analyses), step_id=wdk_step_id
    )
    return StepEnrichment(
        wdk_step_id=wdk_step_id,
        step_name=step_name,
        organism=organism,
        analyses=[shown_terms(result) for result in results],
    )


def enrichment_line(enriched: StepEnrichment) -> str:
    return "; ".join(
        f"{ANALYSIS_NAMES[a.analysis_type]}: "
        + ("not run" if a.error else count_noun(a.terms_found, "term"))
        for a in enriched.analyses
    )


__all__ = [
    "ANALYSIS_NAMES",
    "GENES_SHOWN",
    "TERMS_SHOWN",
    "AnalysisTerms",
    "NotRun",
    "StepEnrichment",
    "enrich_step",
    "enrichment_line",
    "shown_terms",
]
