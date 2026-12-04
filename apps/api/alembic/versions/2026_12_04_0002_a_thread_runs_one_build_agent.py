from collections.abc import Sequence

import sqlalchemy
from alembic import op

revision: str = "2026_12_04_0002"
down_revision: str | Sequence[str] | None = "2026_12_04_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_column("conversation_modes", "build_agent")


def downgrade() -> None:
    op.add_column(
        "conversation_modes",
        sqlalchemy.Column(
            "build_agent",
            sqlalchemy.String(16),
            nullable=False,
            server_default="single",
        ),
    )
