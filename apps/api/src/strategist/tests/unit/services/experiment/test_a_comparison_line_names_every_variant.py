from __future__ import annotations

from strategist.services.experiment.variant_comparison import (
    VariantComparison,
    VariantResult,
)


def _variant(label: str, genes: int, error: str | None = None) -> VariantResult:
    return VariantResult(
        label=label,
        search_name="GenesWithSignalPeptide",
        gene_count=genes,
        unique_count=None,
        sample_unique_genes=[],
        error=error,
    )


def test_the_line_counts_each_variant() -> None:
    compared = VariantComparison(
        variants=[_variant("SignalP-5.0", 649), _variant("SignalP-6.0", 479)],
        overlaps=[],
    )

    assert compared.line() == "2 variants: SignalP-5.0 649 genes, SignalP-6.0 479 genes"


def test_a_variant_that_did_not_run_is_named_as_such() -> None:
    compared = VariantComparison(
        variants=[_variant("SignalP-5.0", 1), _variant("SignalP-6.0", 0, "500")],
        overlaps=[],
    )

    assert compared.line() == "2 variants: SignalP-5.0 1 gene, SignalP-6.0 did not run"
