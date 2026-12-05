from collections.abc import Sequence

import sqlalchemy
from alembic import op

revision: str = "2026_12_05_0003"
down_revision: str | Sequence[str] | None = "2026_12_05_0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_column("conversation_shares", "include_account_reads")


def downgrade() -> None:
    op.add_column(
        "conversation_shares",
        sqlalchemy.Column(
            "include_account_reads",
            sqlalchemy.Boolean(),
            nullable=False,
            server_default=sqlalchemy.text("false"),
        ),
    )
