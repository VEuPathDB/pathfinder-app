"""Reading a thread beside the strategy projection that belongs to it."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from assistant_core.persistence.models import Conversation
from sqlalchemy import Row, Select, select
from veupathdb.domain.strategy import StrategyAst

from strategist.domain.strategy.revision import (
    parse_strategy_ast,
    strategy_revision_of_raw,
)
from strategist.persistence.models import (
    ABSENT_STRATEGY,
    ConversationStrategy,
    ConversationStrategyView,
)

type ConversationWithStrategy = tuple[Conversation, ConversationStrategyView]
type StrategyRow = Row[tuple[Conversation, ConversationStrategy | None]]


def strategy_summary_values(raw_ast: dict[str, Any] | None) -> dict[str, Any]:
    """Derive denormalized listing columns from a persisted strategy AST payload."""
    if not raw_ast:
        return {
            "strategy_revision": None,
            "description": None,
            "root_wdk_step_id": None,
        }
    rev = strategy_revision_of_raw(raw_ast) or None
    description: str | None = None
    root_wdk_step_id: int | None = None
    parsed = parse_strategy_ast(raw_ast)
    if isinstance(parsed, StrategyAst):
        description = parsed.description
        if parsed.wdk_step_ids is not None:
            root_wdk_step_id = parsed.wdk_step_ids.get(parsed.root.id)
    return {
        "strategy_revision": rev,
        "description": description,
        "root_wdk_step_id": root_wdk_step_id,
    }


def strategy_summary_view_of(
    row: ConversationStrategy | None,
) -> ConversationStrategyView:
    """Read summary columns of a projection whose ``strategy_ast`` was deferred."""
    if row is None:
        return ABSENT_STRATEGY
    return ConversationStrategyView(
        record_type=row.record_type,
        wdk_strategy_id=row.wdk_strategy_id,
        wdk_strategy_created_here=row.wdk_strategy_created_here,
        is_saved=row.is_saved,
        step_count=row.step_count,
        strategy_ast={},
        estimated_size=row.estimated_size,
        gene_set_id=row.gene_set_id,
        gene_set_auto_imported=row.gene_set_auto_imported,
        imported_saved_strategy_ids=row.imported_saved_strategy_ids,
        replaced_wdk_step_ids=row.replaced_wdk_step_ids,
        generated_name_seed=row.generated_name_seed,
        strategy_revision=row.strategy_revision,
        description=row.description,
        root_wdk_step_id=row.root_wdk_step_id,
    )


def strategy_view_of(row: ConversationStrategy | None) -> ConversationStrategyView:
    """Read a strategy projection; a thread with no row reads as never built."""
    if row is None:
        return ABSENT_STRATEGY
    return ConversationStrategyView.model_validate(row)


def paired(rows: Sequence[StrategyRow]) -> list[ConversationWithStrategy]:
    return [
        (conversation, strategy_view_of(strategy)) for conversation, strategy in rows
    ]


def with_strategy() -> Select[tuple[Conversation, ConversationStrategy | None]]:
    """Select each thread beside its strategy projection, in one query.

    The outer join makes the strategy column nullable, which the select type
    of the two entities does not express.
    """
    joined: Select[tuple[Conversation, ConversationStrategy | None]] = select(
        Conversation,
        ConversationStrategy,
    )
    return joined.outerjoin(
        ConversationStrategy,
        ConversationStrategy.conversation_id == Conversation.id,
    )
