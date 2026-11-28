"""The result an ortholog requirement states decides the orthology shape: the
orthologs are one transform, and the source genes kept are the round trip."""

from __future__ import annotations

import pytest

from strategist.domain.strategy.constraints import Constraint
from strategist.domain.strategy.operational_spec import (
    OperationalSpec,
    SpecStructure,
    StructureNode,
)
from strategist.domain.strategy.orthology_request import (
    OrthologyRequest,
    orthology_shape_refusal,
)

from ._orthology import (
    SOURCE,
    TARGET,
    leg,
    ortholog_requirement,
    round_trip_spec,
    seed_criteria,
    seed_node,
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


def _one_way() -> OperationalSpec:
    return OperationalSpec(
        goal="carry these to their syntenic orthologs in Plasmodium vivax P01",
        criteria=[*seed_criteria(), leg("c_to", TARGET, "yes")],
        structure=SpecStructure(
            root=StructureNode(
                kind="transform", criterion_id="c_to", inputs=[seed_node()]
            )
        ),
    )


_CARRY = OrthologyRequest(shape="transform", target=TARGET)
_KEEP = OrthologyRequest(shape="round_trip", target=TARGET)


def test_a_round_trip_for_a_carry_is_refused_with_the_transform_shape() -> None:
    assert orthology_shape_refusal(_CARRY, round_trip_spec(), held=frozenset()) == (
        f"The message carries the genes to {TARGET}, which asks for one transform "
        f"whose result is the genes of {TARGET}. c_back maps them back to "
        f"{SOURCE}, a round trip that keeps the source genes. State "
        '{"kind": "transform", "criterionId": "<the transform>", "inputs": '
        "[<the source subtree>]} with the organism the message names, and no "
        "transform back."
    )


def test_a_one_way_transform_for_a_kept_gene_is_refused_with_the_round_trip() -> None:
    assert orthology_shape_refusal(_KEEP, _one_way(), held=frozenset()) == (
        f"The message keeps the genes that have an ortholog in {TARGET}, which "
        f"asks for the round trip that keeps the source genes. c_to returns the "
        f"genes of {TARGET} where the source holds genes of {SOURCE}. State "
        '{"kind": "combine", "operator": "INTERSECT", "inputs": [<the source '
        "subtree>, <the transform back>]}, where the transform back to "
        f"{SOURCE} takes the transform to {TARGET} as its input, and the "
        f'transform to {TARGET} takes {{"kind": "copy", "inputs": [<the source '
        "subtree>]}."
    )


def test_the_shape_the_words_ask_for_is_kept() -> None:
    assert [
        orthology_shape_refusal(_CARRY, _one_way(), held=frozenset()),
        orthology_shape_refusal(_KEEP, round_trip_spec(), held=frozenset()),
    ] == [None, None]


def test_a_held_round_trip_stands_beside_a_carry() -> None:
    held = frozenset({"c_signal", "c_tm", "c_to", "c_back"})

    assert [orthology_shape_refusal(_CARRY, round_trip_spec(), held=held)] == [None]


def test_a_held_one_way_transform_stands_beside_a_kept_gene() -> None:
    held = frozenset({"c_signal", "c_tm", "c_to"})

    assert [orthology_shape_refusal(_KEEP, _one_way(), held=held)] == [None]


def test_a_carry_with_no_organism_names_another_organism() -> None:
    refusal = orthology_shape_refusal(
        OrthologyRequest(shape="transform"), round_trip_spec(), held=frozenset()
    )

    assert refusal == (
        "The message carries the genes to another organism, which asks for one "
        "transform whose result is the genes of that organism. c_back maps them "
        f"back to {SOURCE}, a round trip that keeps the source genes. State "
        '{"kind": "transform", "criterionId": "<the transform>", "inputs": '
        "[<the source subtree>]} with the organism the message names, and no "
        "transform back."
    )
