from alembic import op
import sqlalchemy as sa

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

_COUNTRY_CK = "country_code IN ('DE', 'US', 'JP')"
_KIND_CK = "kind IN ('official', 'bridge')"


def upgrade() -> None:
    op.create_table(
        "customers",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("company", sa.String(length=200), nullable=False),
        sa.Column("country", sa.String(length=100), nullable=False),
        sa.Column("country_code", sa.String(length=2), nullable=False),
        sa.Column("region_code", sa.String(length=64), nullable=True),
        sa.Column("city_code", sa.String(length=64), nullable=True),
        sa.Column("timezone", sa.String(length=100), nullable=False),
        sa.Column("customer_notes", sa.Text(), nullable=False),
        sa.Column("note_scope", sa.JSON(), nullable=False),
        sa.Column("working_hours", sa.JSON(), nullable=True),
        sa.Column("weekend_days", sa.JSON(), nullable=True),
        sa.Column("note_updated_at", sa.String(length=100), nullable=True),
        sa.Column("is_demo", sa.Boolean(), nullable=False),
        sa.Column("data_source", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.String(length=100), nullable=False),
        sa.Column("updated_at", sa.String(length=100), nullable=False),
        sa.CheckConstraint(_COUNTRY_CK, name=op.f("ck_customers_country_code")),
        sa.PrimaryKeyConstraint("id", name="pk_customers"),
    )
    op.create_index("ix_customers_country_code", "customers", ["country_code"], unique=False)
    op.create_index("ix_customers_region_code", "customers", ["region_code"], unique=False)

    op.create_table(
        "region_configs",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("region_code", sa.String(length=64), nullable=False),
        sa.Column("country_code", sa.String(length=2), nullable=False),
        sa.Column("timezone", sa.String(length=100), nullable=False),
        sa.Column("working_hours", sa.JSON(), nullable=True),
        sa.Column("weekend_days", sa.JSON(), nullable=True),
        sa.Column("source_url", sa.Text(), nullable=True),
        sa.Column("data_version", sa.String(length=100), nullable=True),
        sa.Column("coverage", sa.JSON(), nullable=True),
        sa.Column("valid_from", sa.String(length=100), nullable=True),
        sa.Column("valid_to", sa.String(length=100), nullable=True),
        sa.Column("verified_at", sa.String(length=100), nullable=True),
        sa.Column("created_at", sa.String(length=100), nullable=False),
        sa.Column("updated_at", sa.String(length=100), nullable=False),
        sa.CheckConstraint(_COUNTRY_CK, name=op.f("ck_region_configs_country_code")),
        sa.PrimaryKeyConstraint("id", name="pk_region_configs"),
    )
    op.create_index("ix_region_configs_country_code", "region_configs", ["country_code"], unique=False)
    op.create_index("ix_region_configs_source_url", "region_configs", ["source_url"], unique=False)

    op.create_table(
        "holiday_calendars",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("country_code", sa.String(length=2), nullable=False),
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column("region_code", sa.String(length=64), nullable=True),
        sa.Column("admin_level", sa.String(length=64), nullable=True),
        sa.Column("coverage", sa.JSON(), nullable=True),
        sa.Column("source_url", sa.Text(), nullable=True),
        sa.Column("verified_at", sa.String(length=100), nullable=True),
        sa.Column("valid_from", sa.String(length=100), nullable=True),
        sa.Column("valid_to", sa.String(length=100), nullable=True),
        sa.Column("version", sa.String(length=100), nullable=False),
        sa.Column("correction_reason", sa.Text(), nullable=True),
        sa.Column("corrected_by", sa.String(length=100), nullable=True),
        sa.Column("corrected_at", sa.String(length=100), nullable=True),
        sa.Column("previous_version_id", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.String(length=100), nullable=False),
        sa.Column("updated_at", sa.String(length=100), nullable=False),
        sa.CheckConstraint(_COUNTRY_CK, name=op.f("ck_holiday_calendars_country_code")),
        sa.ForeignKeyConstraint(
            ["previous_version_id"],
            ["holiday_calendars.id"],
            name="fk_holiday_calendars_previous_version_id_holiday_calendars",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_holiday_calendars"),
    )
    op.create_index(
        "ix_holiday_calendars_country_year",
        "holiday_calendars",
        ["country_code", "year"],
        unique=False,
    )
    op.create_index("ix_holiday_calendars_region_code", "holiday_calendars", ["region_code"], unique=False)
    op.create_index("ix_holiday_calendars_source_url", "holiday_calendars", ["source_url"], unique=False)

    op.create_table(
        "holiday_records",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("calendar_id", sa.String(length=64), nullable=False),
        sa.Column("holiday_date", sa.Date(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("is_verified", sa.Boolean(), nullable=False),
        sa.Column("source_url", sa.Text(), nullable=True),
        sa.Column("created_at", sa.String(length=100), nullable=False),
        sa.Column("updated_at", sa.String(length=100), nullable=False),
        sa.CheckConstraint(_KIND_CK, name=op.f("ck_holiday_records_kind")),
        sa.ForeignKeyConstraint(
            ["calendar_id"],
            ["holiday_calendars.id"],
            name="fk_holiday_records_calendar_id_holiday_calendars",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_holiday_records"),
    )
    op.create_index("ix_holiday_records_calendar_id", "holiday_records", ["calendar_id"], unique=False)
    op.create_index("ix_holiday_records_kind", "holiday_records", ["kind"], unique=False)

    op.create_table(
        "judgment_history",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("customer_id", sa.String(length=64), nullable=True),
        sa.Column("customer_snapshot", sa.JSON(), nullable=False),
        sa.Column("input_snapshot", sa.JSON(), nullable=False),
        sa.Column("result_snapshot", sa.JSON(), nullable=False),
        sa.Column("rule_version", sa.String(length=100), nullable=True),
        sa.Column("source_versions", sa.JSON(), nullable=False),
        sa.Column("evaluated_at", sa.String(length=100), nullable=False),
        sa.ForeignKeyConstraint(
            ["customer_id"],
            ["customers.id"],
            name="fk_judgment_history_customer_id_customers",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_judgment_history"),
    )
    op.create_index("ix_judgment_history_customer_id", "judgment_history", ["customer_id"], unique=False)
    op.create_index("ix_judgment_history_evaluated_at", "judgment_history", ["evaluated_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_judgment_history_evaluated_at", table_name="judgment_history")
    op.drop_index("ix_judgment_history_customer_id", table_name="judgment_history")
    op.drop_table("judgment_history")

    op.drop_index("ix_holiday_records_kind", table_name="holiday_records")
    op.drop_index("ix_holiday_records_calendar_id", table_name="holiday_records")
    op.drop_table("holiday_records")

    op.drop_index("ix_holiday_calendars_source_url", table_name="holiday_calendars")
    op.drop_index("ix_holiday_calendars_region_code", table_name="holiday_calendars")
    op.drop_index("ix_holiday_calendars_country_year", table_name="holiday_calendars")
    op.drop_table("holiday_calendars")

    op.drop_index("ix_region_configs_source_url", table_name="region_configs")
    op.drop_index("ix_region_configs_country_code", table_name="region_configs")
    op.drop_table("region_configs")

    op.drop_index("ix_customers_region_code", table_name="customers")
    op.drop_index("ix_customers_country_code", table_name="customers")
    op.drop_table("customers")
