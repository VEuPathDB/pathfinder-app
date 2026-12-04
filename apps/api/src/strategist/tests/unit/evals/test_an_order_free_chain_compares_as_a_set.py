from __future__ import annotations

from strategist.evals.canonical_structure import canonical_structure


def test_a_reordered_intersect_chain_compares_equal() -> None:
    built = "((GenesByExportPrediction INTERSECT GenesByTransmembraneDomains) INTERSECT GenesWithSignalPeptide)"
    expected = "((GenesByTransmembraneDomains INTERSECT GenesWithSignalPeptide) INTERSECT GenesByExportPrediction)"

    assert canonical_structure(built) == canonical_structure(expected)


def test_a_chain_of_two_operators_keeps_its_grouping() -> None:
    first = "((A INTERSECT B) UNION C)"
    second = "((A UNION C) INTERSECT B)"

    assert canonical_structure(first) != canonical_structure(second)


def test_a_minus_keeps_its_order() -> None:
    assert canonical_structure("(A MINUS B)") != canonical_structure("(B MINUS A)")


def test_a_right_minus_compares_equal_to_the_minus_it_mirrors() -> None:
    built = "((GenesByEdaSubset UNION GenesByCrispr) RMINUS GenesByOrthologPattern)"
    expected = "(GenesByOrthologPattern MINUS (GenesByCrispr UNION GenesByEdaSubset))"

    assert canonical_structure(built) == canonical_structure(expected)


def test_a_right_only_compares_equal_to_the_left_only_it_mirrors() -> None:
    assert canonical_structure("(B RONLY A)") == canonical_structure("(A LONLY B)")
