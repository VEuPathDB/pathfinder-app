from __future__ import annotations

from veupathdb.domain.strategy import CombineOp

from strategist.domain.separation_sketch import sketch_row
from strategist.domain.strategy.operational_spec import StructureNode


def _leaf(criterion: str) -> StructureNode:
    return StructureNode(kind="leaf", criterion_id=criterion)


def test_an_offered_combine_reads_as_what_it_keeps() -> None:
    root = StructureNode(
        kind="combine",
        operator=CombineOp.MINUS,
        inputs=[
            StructureNode(
                kind="combine",
                operator=CombineOp.INTERSECT,
                inputs=[_leaf("c1"), _leaf("c2")],
            ),
            _leaf("c3"),
        ],
    )

    dumped = root.model_dump(by_alias=True)

    assert (
        dumped["words"],
        dumped["inputs"][0]["words"],
        dumped["inputs"][1]["words"],
    ) == (
        "In the first, not the second",
        "In both",
        None,
    )


def test_a_sketched_tree_reads_in_words_and_keeps_the_rest_of_its_row() -> None:
    row = sketch_row(
        {
            "mode": "exact",
            "leaves": 2,
            "tree": {
                "kind": "combine",
                "operator": "UNION",
                "inputs": [
                    {"kind": "leaf", "candidateId": "a"},
                    {"kind": "leaf", "candidateId": "b"},
                ],
            },
        }
    )

    assert row == {
        "mode": "exact",
        "leaves": 2,
        "tree": {
            "kind": "combine",
            "words": "In either",
            "inputs": [
                {"kind": "leaf", "candidateId": "a", "words": None},
                {"kind": "leaf", "candidateId": "b", "words": None},
            ],
        },
    }


def test_a_row_with_no_tree_is_left_as_it_came() -> None:
    assert sketch_row({"bySource": {"catalog": 3}}) == {"bySource": {"catalog": 3}}
