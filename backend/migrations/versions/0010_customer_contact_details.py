"""Add optional editable customer contact details; preserve every existing record."""
from alembic import op
import sqlalchemy as sa

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None

def upgrade():
    existing = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("customers")}
    for name, length in (("email", 254), ("phone", 64), ("last_contact_at", 40)):
        if name not in existing:
            op.add_column("customers", sa.Column(name, sa.String(length), nullable=True))

def downgrade():
    with op.batch_alter_table("customers") as batch:
        batch.drop_column("last_contact_at")
        batch.drop_column("phone")
        batch.drop_column("email")
