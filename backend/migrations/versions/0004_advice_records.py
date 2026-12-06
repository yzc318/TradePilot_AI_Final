from alembic import op
import sqlalchemy as sa

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "advice_records",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("check_id", sa.String(length=64), nullable=False),
        sa.Column("customer_id", sa.String(length=64), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("opening_message", sa.Text(), nullable=True),
        sa.Column("structured_explanation", sa.JSON(), nullable=False),
        sa.Column("fact_refs", sa.JSON(), nullable=False),
        sa.Column("blocked_actions", sa.JSON(), nullable=False),
        sa.Column("snapshot", sa.JSON(), nullable=False),
        sa.Column("generation_source", sa.String(length=32), nullable=False),
        sa.Column("read_only", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.String(length=100), nullable=False),
        sa.ForeignKeyConstraint(
            ["check_id"], ["judgment_history.id"],
            name=op.f("fk_advice_records_check_id_judgment_history"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_advice_records")),
        sa.UniqueConstraint("check_id", name=op.f("uq_advice_records_check_id")),
    )
    op.create_index("ix_advice_records_customer_id", "advice_records", ["customer_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_advice_records_customer_id", table_name="advice_records")
    op.drop_table("advice_records")
