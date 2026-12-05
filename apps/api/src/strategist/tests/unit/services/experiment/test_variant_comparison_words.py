from __future__ import annotations

from strategist.services.experiment.variant_comparison import (
    PairwiseOverlap,
    VariantComparison,
    VariantResult,
)


def test_an_overlap_states_its_share_in_two_decimals() -> None:
    read = PairwiseOverlap(a="5", b="6", shared=474, jaccard=0.6395)
    partial = PairwiseOverlap(
        a="5", b="6", shared=1200, shared_at_least=True, jaccard=None
    )

    assert [o.model_dump(by_alias=True)["text"] for o in (read, partial)] == [
        "474 shared, Jaccard 0.64",
        "at least 1,200 shared",
    ]


def _variant(label: str, genes: int) -> VariantResult:
    return VariantResult(
        label=label,
        search_name="GenesWithSignalPeptide",
        gene_count=genes,
        unique_count=0,
        sample_unique_genes=[],
    )


def test_the_caption_counts_the_variants_and_the_largest_in_words() -> None:
    one = VariantComparison(variants=[_variant("5", 1)], overlaps=[])
    two = VariantComparison(
        variants=[_variant("5", 649), _variant("6", 479)], overlaps=[]
    )

    assert [c.model_dump(by_alias=True)["caption"] for c in (one, two)] == [
        "1 variant, 1 gene in the largest",
        "2 variants, 649 genes in the largest",
    ]
