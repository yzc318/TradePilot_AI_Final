"""Persist inquiries and link each to its immutable timing judgment."""
from alembic import op
import sqlalchemy as sa

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "inquiries",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("customer_id", sa.String(64), sa.ForeignKey("customers.id", ondelete="SET NULL")),
        sa.Column("check_id", sa.String(64), sa.ForeignKey("judgment_history.id"), nullable=False, unique=True),
        sa.Column("customer_name", sa.String(100), nullable=False),
        sa.Column("original_text", sa.Text(), nullable=False),
        sa.Column("request_digest", sa.String(64), nullable=False),
        sa.Column("analysis", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.String(100), nullable=False),
    )
    op.create_index("ix_inquiries_created_at", "inquiries", ["created_at", "id"])
    op.create_index("ix_inquiries_customer_created", "inquiries", ["customer_id", "created_at", "id"])


def downgrade():
    op.drop_table("inquiries")
