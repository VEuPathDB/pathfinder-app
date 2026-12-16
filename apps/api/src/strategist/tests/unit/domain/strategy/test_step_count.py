"""Tests for the SSOT strategy step counter (searches + transforms, no combines)."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

from assistant_core.persistence.models import Conversation
from veupathdb.domain.strategy import (
    COMBINE_SEARCH_NAME,
    CombineOp,
    StepKind,
    StrategyAst,
    StrategyStep,
    StrategyStepNode,
)

from strategist.domain.strategy.step_count import (
    is_meaningful_step,
    step_objects_count,
    strategy_step_count,
    tree_step_count,
)
from strategist.persistence.models import ConversationStrategyView
from strategist.services.conversations.responses import build_conversation_summary


def _leaf(step_id: str) -> StrategyStepNode:
    return StrategyStepNode(id=step_id, search_name="GenesByText")


def test_tree_step_count_counts_leaves_and_transforms_only() -> None:
    leaf_a = _leaf("a")
    leaf_b = _leaf("b")
    leaf_c = _leaf("c")
    transform = StrategyStepNode(
        id="t1", search_name="GenesByOrthologs", primary_input=leaf_b
    )
    inner = StrategyStepNode(
        id="c1",
        search_name=COMBINE_SEARCH_NAME,
        operator=CombineOp.UNION,
        primary_input=leaf_a,
        secondary_input=transform,
    )
    root = StrategyStepNode(
        id="c2",
        search_name=COMBINE_SEARCH_NAME,
        operator=CombineOp.INTERSECT,
        primary_input=inner,
        secondary_input=leaf_c,
    )

    assert is_meaningful_step(leaf_a) is True
    assert is_meaningful_step(transform) is True
    assert is_meaningful_step(root) is False
    assert tree_step_count(root) == 4


def test_strategy_step_count_includes_detached_roots_without_combines() -> None:
    ast = StrategyAst(
        record_type="transcript",
        root=StrategyStepNode(
            id="c1",
            search_name=COMBINE_SEARCH_NAME,
            operator=CombineOp.INTERSECT,
            primary_input=_leaf("a"),
            secondary_input=_leaf("b"),
        ),
        detached_roots=[_leaf("d")],
    )

    assert strategy_step_count(ast) == 3


def test_step_objects_count_skips_combine_steps() -> None:
    steps = [
        StrategyStep(id="a", kind=StepKind.SEARCH, search_name="GenesByText"),
        StrategyStep(
            id="t",
            kind=StepKind.TRANSFORM,
            search_name="GenesByOrthologs",
            primary_input_id="a",
        ),
        StrategyStep(
            id="c",
            kind=StepKind.COMBINE,
            operator=CombineOp.INTERSECT,
            primary_input_id="a",
            secondary_input_id="t",
        ),
    ]

    assert step_objects_count(steps) == 2


def test_conversation_summary_recomputes_step_count_from_ast() -> None:
    ast = StrategyAst(
        record_type="transcript",
        root=StrategyStepNode(
            id="c1",
            search_name=COMBINE_SEARCH_NAME,
            operator=CombineOp.INTERSECT,
            primary_input=_leaf("a"),
            secondary_input=_leaf("b"),
        ),
    )
    now = datetime.now(UTC)
    conv = Conversation(
        id=uuid4(),
        user_id=uuid4(),
        site_id="plasmodb",
        assistant_id="strategist",
        name="Test",
        created_at=now,
        updated_at=now,
    )
    view = ConversationStrategyView(
        strategy_ast=ast.model_dump(by_alias=True, exclude_none=True, mode="json"),
        step_count=99,
    )

    summary = build_conversation_summary(conv, view)
    assert summary.step_count == 2
