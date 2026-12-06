"""Merge the independent knowledge and deal-review migrations without rebuilding either table."""
revision = "0006"
down_revision = ("0005", "0005_deal_reviews")
branch_labels = None
depends_on = None

def upgrade():
    pass

def downgrade():
    pass
