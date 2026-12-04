"""The result an ortholog requirement states decides the orthology shape: the
orthologs are one transform, and the source genes kept are the round trip."""

from __future__ import annotations

import pytest

from strategist.domain.strategy.constraints import Constraint
from strategist.domain.strategy.orthology_request import (
    OrthologyRequest,
)

from ._orthology import (
    TARGET,
    ortholog_requirement,
)

_ME49 = "Toxoplasma gondii ME49"


def test_a_requirement_for_the_orthologs_is_one_transform_to_its_organism() -> None:
    assert OrthologyRequest.of(
        [ortholog_requirement(_ME49, result="orthologs")]
    ) == OrthologyRequest(shape="transform", target=_ME49)


def test_a_requirement_that_keeps_the_source_genes_is_the_round_trip() -> None:
    assert OrthologyRequest.of(
        [ortholog_requirement(_ME49, result="source_genes")]
    ) == OrthologyRequest(shape="round_trip", target=_ME49)


def test_a_requirement_over_two_organisms_names_no_target() -> None:
    assert OrthologyRequest.of(
        [ortholog_requirement(_ME49, TARGET, result="orthologs")]
    ) == OrthologyRequest(shape="transform", target="")


@pytest.mark.parametrize(
    "requirements",
    [
        [],
        [ortholog_requirement(_ME49, result=None)],
        [
            ortholog_requirement(_ME49, result="orthologs"),
            ortholog_requirement(TARGET, result="source_genes"),
        ],
    ],
)
def test_no_single_stated_result_asks_no_shape(requirements: list[Constraint]) -> None:
    assert [OrthologyRequest.of(requirements)] == [None]
