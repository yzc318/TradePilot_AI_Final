from alembic import op
import sqlalchemy as sa

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

_OUTCOME_CK = "note_outcome IN ('DO_NOT_CONTACT', 'CONFIRMED_LEAVE', 'ALLOWS_CONTACT', 'REQUIRES_RESCHEDULE', 'UNCLEAR')"
_FEEDBACK_TYPE_CK = "feedback_type IN ('CONTACT_RESULT', 'TIMING_ACCURACY', 'DATA_ISSUE')"
_RATING_CK = "rating IN ('HELPFUL', 'NOT_HELPFUL', 'NEUTRAL')"


def upgrade() -> None:
    op.add_column(
        "holiday_calendars",
        sa.Column("data_source", sa.String(length=64), nullable=False, server_default="manual"),
    )

    op.create_table(
        "customer_memories",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("customer_id", sa.String(length=64), nullable=False),
        sa.Column("note_text", sa.Text(), nullable=False),
        sa.Column("note_scope", sa.String(length=64), nullable=False),
        sa.Column("note_outcome", sa.String(length=32), nullable=False),
        sa.Column("source_type", sa.String(length=32), nullable=False),
        sa.Column("verified", sa.Boolean(), nullable=False),
        sa.Column("note_updated_at", sa.String(length=100), nullable=False),
        sa.Column("created_at", sa.String(length=100), nullable=False),
        sa.Column("updated_at", sa.String(length=100), nullable=False),
        sa.CheckConstraint(_OUTCOME_CK, name=op.f("ck_customer_memories_note_outcome")),
        sa.ForeignKeyConstraint(
            ["customer_id"], ["customers.id"],
            name=op.f("fk_customer_memories_customer_id_customers"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_customer_memories")),
    )
    op.create_index("ix_customer_memories_customer_id", "customer_memories", ["customer_id"], unique=False)
    op.create_index("ix_customer_memories_outcome", "customer_memories", ["note_outcome"], unique=False)

    op.create_table(
        "feedback_records",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("check_id", sa.String(length=64), nullable=True),
        sa.Column("customer_id", sa.String(length=64), nullable=True),
        sa.Column("feedback_type", sa.String(length=32), nullable=False),
        sa.Column("rating", sa.String(length=32), nullable=False),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column("occurred_at", sa.String(length=100), nullable=True),
        sa.Column("created_at", sa.String(length=100), nullable=False),
        sa.CheckConstraint(_FEEDBACK_TYPE_CK, name=op.f("ck_feedback_records_feedback_type")),
        sa.CheckConstraint(_RATING_CK, name=op.f("ck_feedback_records_rating")),
        sa.ForeignKeyConstraint(
            ["check_id"], ["judgment_history.id"],
            name=op.f("fk_feedback_records_check_id_judgment_history"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_feedback_records")),
    )
    op.create_index("ix_feedback_records_check_id", "feedback_records", ["check_id"], unique=False)
    op.create_index("ix_feedback_records_customer_id", "feedback_records", ["customer_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_feedback_records_customer_id", table_name="feedback_records")
    op.drop_index("ix_feedback_records_check_id", table_name="feedback_records")
    op.drop_table("feedback_records")

    op.drop_index("ix_customer_memories_outcome", table_name="customer_memories")
    op.drop_index("ix_customer_memories_customer_id", table_name="customer_memories")
    op.drop_table("customer_memories")

    with op.batch_alter_table("holiday_calendars") as batch:
        batch.drop_column("data_source")
