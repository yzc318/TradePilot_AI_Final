"""Store immutable quote calculations and their supporting data."""
from alembic import op
import sqlalchemy as sa

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "quotes",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("request_digest", sa.String(64), nullable=False),
        sa.Column("created_at", sa.String(100), nullable=False),
        sa.Column("result_snapshot", sa.JSON(), nullable=False),
    )
    op.create_index("ix_quotes_created_at", "quotes", ["created_at", "id"])


def downgrade():
    op.drop_table("quotes")
