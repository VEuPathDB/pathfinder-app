from collections.abc import Sequence

import sqlalchemy
from alembic import op
from sqlalchemy.dialects.postgresql import UUID as PGUUID

revision: str = "2026_12_15_0001"
down_revision: str | Sequence[str] | None = "2026_12_05_0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "eda_viz_artifacts",
        sqlalchemy.Column("id", PGUUID(as_uuid=True), primary_key=True, nullable=False),
        sqlalchemy.Column(
            "conversation_id",
            PGUUID(as_uuid=True),
            sqlalchemy.ForeignKey("conversations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sqlalchemy.Column("payload", sqlalchemy.LargeBinary(), nullable=False),
        sqlalchemy.Column(
            "created_at",
            sqlalchemy.DateTime(timezone=True),
            server_default=sqlalchemy.func.now(),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_eda_viz_artifacts_conversation_id",
        "eda_viz_artifacts",
        ["conversation_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_eda_viz_artifacts_conversation_id",
        table_name="eda_viz_artifacts",
    )
    op.drop_table("eda_viz_artifacts")
