"""Create the build-keyed wdk_answer_cache table."""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "2026_12_26_0001"
down_revision: str | None = "2026_12_25_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "wdk_answer_cache",
        sa.Column("site_id", sa.String(length=64), nullable=False),
        sa.Column("build_number", sa.String(length=64), nullable=False),
        sa.Column("cache_key", sa.String(length=64), nullable=False),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("payload_gz", sa.LargeBinary(), nullable=False),
        sa.Column("byte_size", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "last_accessed_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("site_id", "build_number", "cache_key"),
    )
    op.create_index(
        "ix_wdk_answer_cache_site_build_accessed",
        "wdk_answer_cache",
        ["site_id", "build_number", "last_accessed_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_wdk_answer_cache_site_build_accessed",
        table_name="wdk_answer_cache",
    )
    op.drop_table("wdk_answer_cache")
