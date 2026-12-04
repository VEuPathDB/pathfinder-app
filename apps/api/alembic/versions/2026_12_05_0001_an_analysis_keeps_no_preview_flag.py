from collections.abc import Sequence

import sqlalchemy
from alembic import op

revision: str = "2026_12_05_0001"
down_revision: str | Sequence[str] | None = "2026_11_24_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_column("conversation_analyses", "subset_previewed")


def downgrade() -> None:
    op.add_column(
        "conversation_analyses",
        sqlalchemy.Column(
            "subset_previewed",
            sqlalchemy.Boolean(),
            nullable=False,
            server_default=sqlalchemy.text("false"),
        ),
    )
