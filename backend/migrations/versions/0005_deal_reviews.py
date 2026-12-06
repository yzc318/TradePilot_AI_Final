from alembic import op
import sqlalchemy as sa

revision = "0005_deal_reviews"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "deal_reviews",
        sa.Column("id", sa.String(64), nullable=False),
        sa.Column("product", sa.String(80), nullable=False),
        sa.Column("market", sa.String(80), nullable=False),
        sa.Column("match_key", sa.String(255), nullable=False),
        sa.Column("specification", sa.String(120), nullable=False),
        sa.Column("unit", sa.String(20), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("trade_term", sa.String(3), nullable=False),
        sa.Column("closed_on", sa.Date(), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("unit_price_scaled", sa.Integer(), nullable=False),
        sa.Column("approach", sa.Text(), nullable=False),
        sa.Column("outcome", sa.Text(), nullable=False),
        sa.Column("is_demo", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_deal_reviews")),
    )
    op.create_index("ix_deal_reviews_lookup", "deal_reviews", ["is_demo", "match_key", "closed_on"])


def downgrade() -> None:
    op.drop_index("ix_deal_reviews_lookup", table_name="deal_reviews")
    op.drop_table("deal_reviews")
