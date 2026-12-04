from __future__ import annotations

import pytest
from veupathdb.domain.strategy import (
    CombineOp,
)

from strategist.domain.strategy.combine_order import flat_join
from strategist.domain.strategy.operational_spec import (
    Criterion,
    OperationalSpec,
    SpecStructure,
)
from strategist.domain.strategy.spec_tree import build_step_tree
from strategist.tests.unit.domain.strategy._builders import (
    spec_joined,
    spec_leaf,
)


def test_a_group_on_the_secondary_side_moves_to_the_primary_side() -> None:
    assert flat_join(
        "ortho", "group", CombineOp.INTERSECT, left_nests=False, right_nests=True
    ) == (
        "group",
        "ortho",
        CombineOp.INTERSECT,
    )


def test_a_minus_over_a_group_on_the_secondary_side_mirrors() -> None:
    assert flat_join(
        "ortho", "group", CombineOp.MINUS, left_nests=False, right_nests=True
    ) == (
        "group",
        "ortho",
        CombineOp.RMINUS,
    )


@pytest.mark.parametrize(
    ("left_nests", "right_nests", "operator"),
    [
        (True, True, CombineOp.MINUS),
        (False, False, CombineOp.MINUS),
        (False, True, CombineOp.COLOCATE),
    ],
)
def test_a_join_already_flat_or_unmirrorable_keeps_its_order(
    *, left_nests: bool, right_nests: bool, operator: CombineOp
) -> None:
    assert flat_join(
        "a", "b", operator, left_nests=left_nests, right_nests=right_nests
    ) == ("a", "b", operator)


def test_a_minted_tree_puts_its_group_on_the_primary_side() -> None:
    spec = OperationalSpec(
        goal="g",
        criteria=[
            Criterion(id=cid, text=cid, search_name="GenesByText")
            for cid in ("ortho", "pknoh", "pber")
        ],
        structure=SpecStructure(
            root=spec_joined(
                CombineOp.MINUS,
                spec_leaf("ortho"),
                spec_joined(CombineOp.UNION, spec_leaf("pknoh"), spec_leaf("pber")),
            )
        ),
    )

    root = build_step_tree(spec)

    assert root.operator is CombineOp.RMINUS
    assert root.primary_input is not None
    assert root.primary_input.operator is CombineOp.UNION
    assert root.secondary_input is not None
    assert root.secondary_input.id == "ortho"
