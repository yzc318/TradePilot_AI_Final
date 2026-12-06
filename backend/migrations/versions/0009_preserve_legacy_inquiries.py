"""Preserve the earlier RC6.1 inquiry schema if encountered.

Both Day12 packages used migration id 0007 for different schemas. The new
application requires check_id and analysis; old snapshots cannot be promoted
to verified rule judgments. Preserve every original row in a separate table.
"""
from alembic import op
import sqlalchemy as sa

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None

def upgrade():
    bind=op.get_bind()
    inspector=sa.inspect(bind)
    cols={col["name"] for col in inspector.get_columns("inquiries")}
    new={"id","customer_id","check_id","customer_name","original_text","request_digest","analysis","created_at"}
    old={"id","customer_id","raw_text","structured","reply_draft","timing_snapshot","status","created_at"}
    if new<=cols:
        return
    if not old<=cols or "inquiries_rc61_archive" in inspector.get_table_names():
        raise RuntimeError("Unrecognized inquiry schema. Back up database and seek migration assistance.")
    # Drop conflicting index names before the rename, not any record.
    for index in inspector.get_indexes("inquiries"):
        op.drop_index(index["name"],table_name="inquiries")
    op.rename_table("inquiries","inquiries_rc61_archive")
    op.create_table(
        "inquiries",
        sa.Column("id",sa.String(64),primary_key=True),
        sa.Column("customer_id",sa.String(64),sa.ForeignKey("customers.id",ondelete="SET NULL")),
        sa.Column("check_id",sa.String(64),sa.ForeignKey("judgment_history.id"),nullable=False,unique=True),
        sa.Column("customer_name",sa.String(100),nullable=False),
        sa.Column("original_text",sa.Text(),nullable=False),
        sa.Column("request_digest",sa.String(64),nullable=False),
        sa.Column("analysis",sa.JSON(),nullable=False),
        sa.Column("created_at",sa.String(100),nullable=False),
    )
    op.create_index("ix_inquiries_created_at","inquiries",["created_at","id"])
    op.create_index("ix_inquiries_customer_created","inquiries",["customer_id","created_at","id"])
    op.create_index("ix_inquiries_rc61_archive_created","inquiries_rc61_archive",["created_at"])

def downgrade():
    # The archive is intentionally retained. Downgrade to Day13/14's schema only.
    pass
