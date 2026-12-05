from collections.abc import Sequence

import sqlalchemy
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "2026_12_05_0002"
down_revision: str | Sequence[str] | None = "2026_12_05_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "strategy_revisions",
        sqlalchemy.Column("root_genes", JSONB(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("strategy_revisions", "root_genes")
