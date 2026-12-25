"""Add hot-path query indexes and conversation_strategies summary columns."""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from veupathdb.domain.strategy import StrategyAst

from strategist.domain.strategy.revision import (
    parse_strategy_ast,
    strategy_revision_of_raw,
)

revision: str = "2026_12_25_0001"
down_revision: str | None = "2026_12_15_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "conversation_strategies",
        sa.Column("strategy_revision", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "conversation_strategies",
        sa.Column("description", sa.Text(), nullable=True),
    )
    op.add_column(
        "conversation_strategies",
        sa.Column("root_wdk_step_id", sa.Integer(), nullable=True),
    )

    conn = op.get_bind()
    rows = conn.execute(
        sa.text("SELECT conversation_id, strategy_ast FROM conversation_strategies")
    ).fetchall()
    update_stmt = sa.text(
        """
        UPDATE conversation_strategies
        SET strategy_revision = :rev,
            description = :desc,
            root_wdk_step_id = :root_wdk_step_id
        WHERE conversation_id = :conversation_id
        """
    )
    for conversation_id, raw_ast in rows:
        if not raw_ast:
            continue
        rev = strategy_revision_of_raw(raw_ast) or None
        desc: str | None = None
        root_wdk: int | None = None
        parsed = parse_strategy_ast(raw_ast)
        if isinstance(parsed, StrategyAst):
            desc = parsed.description
            if parsed.wdk_step_ids is not None:
                root_wdk = parsed.wdk_step_ids.get(parsed.root.id)
        conn.execute(
            update_stmt,
            {
                "conversation_id": conversation_id,
                "rev": rev,
                "desc": desc,
                "root_wdk_step_id": root_wdk,
            },
        )

    op.create_index(
        "ix_strategy_revisions_conv_id",
        "strategy_revisions",
        ["conversation_id", "id"],
        if_not_exists=True,
    )
    op.create_index(
        "ix_strategy_revisions_conv_msg_id",
        "strategy_revisions",
        ["conversation_id", "message_id", "id"],
        postgresql_where=sa.text("message_id IS NOT NULL"),
        if_not_exists=True,
    )
    op.create_index(
        "ix_audit_runs_status_updated",
        "audit_runs",
        ["status", "updated_at"],
        if_not_exists=True,
    )
    op.create_index(
        "ix_audit_evidence_status_finding",
        "audit_evidence",
        ["status", "finding_id"],
        if_not_exists=True,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_audit_evidence_status_finding",
        table_name="audit_evidence",
        if_exists=True,
    )
    op.drop_index(
        "ix_audit_runs_status_updated",
        table_name="audit_runs",
        if_exists=True,
    )
    op.drop_index(
        "ix_strategy_revisions_conv_msg_id",
        table_name="strategy_revisions",
        if_exists=True,
    )
    op.drop_index(
        "ix_strategy_revisions_conv_id",
        table_name="strategy_revisions",
        if_exists=True,
    )
    op.drop_column("conversation_strategies", "root_wdk_step_id")
    op.drop_column("conversation_strategies", "description")
    op.drop_column("conversation_strategies", "strategy_revision")
