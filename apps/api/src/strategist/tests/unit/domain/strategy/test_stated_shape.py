"""The leaf-set invariant every strategy write holds."""

from __future__ import annotations

from veupathdb.domain.strategy import (
    COMBINE_SEARCH_NAME,
    CombineOp,
    StrategyStepNode,
    walk,
)

from strategist.domain.strategy.operations import (
    AddLeafOp,
    WireInputOp,
)
from strategist.domain.strategy.operations.types import (
    AttachIntoSlot,
    AttachNewRoot,
    GraphOperation,
)
from strategist.domain.strategy.slot_writes import (
    SlotWrite,
    evicted_by,
    overwritten_slot,
    placeholder_names,
)

from ._builders import (
    combine,
    graph_with,
    leaf,
    transform,
)


def test_a_placeholder_name_is_found_and_the_combine_sentinel_is_not() -> None:
    tree = combine("c", leaf("a", search_name="__input_step__"), leaf("b"))

    assert placeholder_names(n.search_name for n in walk(tree)) == ("__input_step__",)


def test_a_tree_of_real_searches_carries_no_placeholder() -> None:
    tree = combine("c", leaf("a"), transform("t", leaf("b")))

    assert placeholder_names(n.search_name for n in walk(tree)) == ()


def test_a_display_name_of_the_sentinel_form_is_not_a_placeholder() -> None:
    """A criterion's text becomes the display name, so only the search counts."""
    named = StrategyStepNode(
        id="a", search_name="GenesByText", display_name="__input_step__"
    )

    assert (
        placeholder_names(n.search_name for n in walk(combine("c", named, leaf("b"))))
        == ()
    )


def test_a_new_leaf_into_an_occupied_slot_names_the_step_it_overwrites() -> None:
    graph = graph_with([combine("c", leaf("a"), leaf("b"))])

    write = overwritten_slot(
        graph,
        AddLeafOp(
            step=leaf("new"),
            attach=AttachIntoSlot(target_step_id="c", slot="secondary"),
        ),
    )

    assert write == SlotWrite(
        target_step_id="c", slot="secondary", occupant_step_id="b"
    )


def test_a_root_add_and_a_free_slot_overwrite_no_step() -> None:
    graph = graph_with(
        [
            combine("c", leaf("a"), leaf("b")),
            StrategyStepNode(
                id="d",
                search_name=COMBINE_SEARCH_NAME,
                primary_input=leaf("e"),
                operator=CombineOp.INTERSECT,
            ),
        ]
    )
    ops: list[GraphOperation] = [
        AddLeafOp(step=leaf("new"), attach=AttachNewRoot()),
        AddLeafOp(
            step=leaf("new2"),
            attach=AttachIntoSlot(target_step_id="d", slot="secondary"),
        ),
        WireInputOp(target_step_id="d", slot="secondary", source_step_id="a"),
        AddLeafOp(
            step=leaf("new3"),
            attach=AttachIntoSlot(target_step_id="c", slot="primary"),
        ),
    ]

    writes = [overwritten_slot(graph, op) for op in ops]

    assert writes == [
        None,
        None,
        None,
        SlotWrite(target_step_id="c", slot="primary", occupant_step_id="a"),
    ]


def test_only_a_step_off_the_tree_and_undeleted_is_evicted() -> None:
    graph = graph_with(
        [combine("c", combine("n", leaf("a"), leaf("x")), leaf("b")), leaf("gone")]
    )
    kept = SlotWrite(target_step_id="c", slot="primary", occupant_step_id="a")
    off_tree = SlotWrite(target_step_id="c", slot="primary", occupant_step_id="gone")
    deleted = SlotWrite(target_step_id="c", slot="primary", occupant_step_id="removed")

    found = [
        evicted_by(graph, [write], was_reachable={"a", "b", "gone", "removed"})
        for write in (kept, off_tree, deleted)
    ]

    assert found == [None, off_tree, None]
