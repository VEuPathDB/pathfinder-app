from __future__ import annotations

import pytest
from veupathdb.domain.strategy import CombineOp

from strategist.domain.strategy.operations import (
    AddCombineOp,
    AddTransformOp,
    CombineStep,
    WireInputOp,
)
from strategist.domain.strategy.operations.apply import ApplyError, apply_operation

from ._builders import combine, graph_with, leaf, transform

_REFUSAL = (
    "step 'c' already feeds step 'back', and a step feeds one step. "
    "Copy it with duplicateStep, which copies every step under it."
)


def test_a_combine_over_a_step_that_feeds_another_is_refused() -> None:
    graph = graph_with([transform("back", combine("c", leaf("a"), leaf("b")))])

    with pytest.raises(ApplyError) as refused:
        apply_operation(
            graph,
            AddCombineOp(
                step=CombineStep(id="j", operator=CombineOp.INTERSECT),
                left_id="c",
                right_id="back",
            ),
        )

    assert str(refused.value) == _REFUSAL
    assert set(graph.steps) == {"back", "c", "a", "b"}


def test_a_new_root_transform_over_a_step_that_feeds_another_is_refused() -> None:
    graph = graph_with([transform("back", combine("c", leaf("a"), leaf("b")))])

    with pytest.raises(ApplyError) as refused:
        apply_operation(
            graph,
            AddTransformOp(
                step=transform("t", leaf("x")), input_id="c", mode="new-root"
            ),
        )

    assert str(refused.value) == _REFUSAL
    assert set(graph.steps) == {"back", "c", "a", "b"}


def test_a_wire_from_a_step_that_feeds_another_is_refused() -> None:
    graph = graph_with(
        [
            transform("back", combine("c", leaf("a"), leaf("b"))),
            transform("u", leaf("d")),
        ]
    )

    with pytest.raises(ApplyError) as refused:
        apply_operation(
            graph, WireInputOp(target_step_id="u", slot="primary", source_step_id="c")
        )

    assert str(refused.value) == _REFUSAL
    assert graph.steps["u"].primary_input_id == "d"


def test_a_wire_back_into_the_step_it_feeds_applies() -> None:
    graph = graph_with([combine("c", leaf("a"), leaf("b"))])

    apply_operation(
        graph, WireInputOp(target_step_id="c", slot="primary", source_step_id="a")
    )

    assert (graph.steps["c"].primary_input_id, graph.steps["c"].secondary_input_id) == (
        "a",
        "b",
    )
