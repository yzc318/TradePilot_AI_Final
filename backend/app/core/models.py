from __future__ import annotations

import uuid
from datetime import date, datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    String,
    Text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

COUNTRY_CODES = ("DE", "US", "JP")
_COUNTRY_CK = "country_code IN ('DE', 'US', 'JP')"
_KIND_CK = "kind IN ('official', 'bridge')"
_OUTCOME_CK = "note_outcome IN ('DO_NOT_CONTACT', 'CONFIRMED_LEAVE', 'ALLOWS_CONTACT', 'REQUIRES_RESCHEDULE', 'UNCLEAR')"
_FEEDBACK_TYPE_CK = "feedback_type IN ('CONTACT_RESULT', 'TIMING_ACCURACY', 'DATA_ISSUE')"
_RATING_CK = "rating IN ('HELPFUL', 'NOT_HELPFUL', 'NEUTRAL')"


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _new_id() -> str:
    return str(uuid.uuid4())


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(column_0_label)s",
            "uq": "uq_%(table_name)s_%(column_0_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
            "pk": "pk_%(table_name)s",
        }
    )


class DealReview(Base):
    __tablename__ = "deal_reviews"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_new_id)
    product: Mapped[str] = mapped_column(String(80))
    market: Mapped[str] = mapped_column(String(80))
    match_key: Mapped[str] = mapped_column(String(255))
    specification: Mapped[str] = mapped_column(String(120))
    unit: Mapped[str] = mapped_column(String(20))
    currency: Mapped[str] = mapped_column(String(3))
    trade_term: Mapped[str] = mapped_column(String(3))
    closed_on: Mapped[date] = mapped_column(Date)
    quantity: Mapped[int] = mapped_column(Integer)
    unit_price_scaled: Mapped[int] = mapped_column(Integer)
    approach: Mapped[str] = mapped_column(Text)
    outcome: Mapped[str] = mapped_column(Text)
    is_demo: Mapped[bool] = mapped_column(Boolean)

    __table_args__ = (
        Index("ix_deal_reviews_lookup", "is_demo", "match_key", "closed_on"),
    )


class Customer(Base):
    __tablename__ = "customers"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_new_id)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    company: Mapped[str] = mapped_column(String(200), nullable=False)
    country: Mapped[str] = mapped_column(String(100), nullable=False)
    country_code: Mapped[str] = mapped_column(String(2), nullable=False)
    region_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    city_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    city: Mapped[str | None] = mapped_column(String(100), nullable=True)
    timezone: Mapped[str] = mapped_column(String(100), nullable=False)
    customer_notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    email: Mapped[str | None] = mapped_column(String(254), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(64), nullable=True)
    last_contact_at: Mapped[str | None] = mapped_column(String(40), nullable=True)
    note_scope: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    working_hours: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    weekend_days: Mapped[list | None] = mapped_column(JSON, nullable=True)
    note_updated_at: Mapped[str | None] = mapped_column(String(100), nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    data_source: Mapped[str] = mapped_column(String(64), nullable=False, default="user_input")
    created_at: Mapped[str] = mapped_column(String(100), nullable=False, default=_utc_now)
    updated_at: Mapped[str] = mapped_column(
        String(100), nullable=False, default=_utc_now, onupdate=_utc_now
    )

    __table_args__ = (
        CheckConstraint(_COUNTRY_CK, name="country_code"),
        Index("ix_customers_country_code", "country_code"),
        Index("ix_customers_region_code", "region_code"),
    )


class RegionConfig(Base):
    __tablename__ = "region_configs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_new_id)
    region_code: Mapped[str] = mapped_column(String(64), nullable=False)
    country_code: Mapped[str] = mapped_column(String(2), nullable=False)
    timezone: Mapped[str] = mapped_column(String(100), nullable=False)
    working_hours: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    weekend_days: Mapped[list | None] = mapped_column(JSON, nullable=True)
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    data_version: Mapped[str | None] = mapped_column(String(100), nullable=True)
    coverage: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    valid_from: Mapped[str | None] = mapped_column(String(100), nullable=True)
    valid_to: Mapped[str | None] = mapped_column(String(100), nullable=True)
    verified_at: Mapped[str | None] = mapped_column(String(100), nullable=True)
    created_at: Mapped[str] = mapped_column(String(100), nullable=False, default=_utc_now)
    updated_at: Mapped[str] = mapped_column(
        String(100), nullable=False, default=_utc_now, onupdate=_utc_now
    )

    __table_args__ = (
        CheckConstraint(_COUNTRY_CK, name="country_code"),
        Index("ix_region_configs_country_code", "country_code"),
        Index("ix_region_configs_source_url", "source_url"),
    )


class HolidayCalendar(Base):
    __tablename__ = "holiday_calendars"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_new_id)
    country_code: Mapped[str] = mapped_column(String(2), nullable=False)
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    region_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    admin_level: Mapped[str | None] = mapped_column(String(64), nullable=True)
    coverage: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    verified_at: Mapped[str | None] = mapped_column(String(100), nullable=True)
    valid_from: Mapped[str | None] = mapped_column(String(100), nullable=True)
    valid_to: Mapped[str | None] = mapped_column(String(100), nullable=True)
    version: Mapped[str] = mapped_column(String(100), nullable=False, default="1")
    data_source: Mapped[str] = mapped_column(String(64), nullable=False, default="manual")
    correction_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    corrected_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    corrected_at: Mapped[str | None] = mapped_column(String(100), nullable=True)
    previous_version_id: Mapped[str | None] = mapped_column(
        ForeignKey("holiday_calendars.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[str] = mapped_column(String(100), nullable=False, default=_utc_now)
    updated_at: Mapped[str] = mapped_column(
        String(100), nullable=False, default=_utc_now, onupdate=_utc_now
    )

    __table_args__ = (
        CheckConstraint(_COUNTRY_CK, name="country_code"),
        Index("ix_holiday_calendars_country_year", "country_code", "year"),
        Index("ix_holiday_calendars_region_code", "region_code"),
        Index("ix_holiday_calendars_source_url", "source_url"),
    )


class HolidayRecord(Base):
    __tablename__ = "holiday_records"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_new_id)
    calendar_id: Mapped[str] = mapped_column(
        ForeignKey("holiday_calendars.id", ondelete="CASCADE"), nullable=False
    )
    holiday_date: Mapped[date] = mapped_column(Date, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    is_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[str] = mapped_column(String(100), nullable=False, default=_utc_now)
    updated_at: Mapped[str] = mapped_column(
        String(100), nullable=False, default=_utc_now, onupdate=_utc_now
    )

    __table_args__ = (
        CheckConstraint(_KIND_CK, name="kind"),
        Index("ix_holiday_records_calendar_id", "calendar_id"),
        Index("ix_holiday_records_kind", "kind"),
    )


class JudgmentHistory(Base):
    __tablename__ = "judgment_history"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_new_id)
    customer_id: Mapped[str | None] = mapped_column(
        ForeignKey("customers.id", ondelete="SET NULL"), nullable=True
    )
    customer_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    input_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    result_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    rule_version: Mapped[str | None] = mapped_column(String(100), nullable=True)
    source_versions: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    evaluated_at: Mapped[str] = mapped_column(String(100), nullable=False, default=_utc_now)

    __table_args__ = (
        Index("ix_judgment_history_customer_id", "customer_id"),
        Index("ix_judgment_history_evaluated_at", "evaluated_at"),
    )


class QuoteRecord(Base):
    __tablename__ = "quotes"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    request_digest: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[str] = mapped_column(String(100))
    result_snapshot: Mapped[dict] = mapped_column(JSON)

    __table_args__ = (Index("ix_quotes_created_at", "created_at", "id"),)


class Inquiry(Base):
    __tablename__ = "inquiries"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    customer_id: Mapped[str | None] = mapped_column(ForeignKey("customers.id", ondelete="SET NULL"))
    check_id: Mapped[str] = mapped_column(ForeignKey("judgment_history.id"), unique=True)
    customer_name: Mapped[str] = mapped_column(String(100))
    original_text: Mapped[str] = mapped_column(Text)
    request_digest: Mapped[str] = mapped_column(String(64))
    analysis: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[str] = mapped_column(String(100))

    __table_args__ = (
        Index("ix_inquiries_created_at", "created_at", "id"),
        Index("ix_inquiries_customer_created", "customer_id", "created_at", "id"),
    )


class CustomerMemory(Base):
    __tablename__ = "customer_memories"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_new_id)
    customer_id: Mapped[str] = mapped_column(
        ForeignKey("customers.id", ondelete="CASCADE"), nullable=False
    )
    note_text: Mapped[str] = mapped_column(Text, nullable=False)
    note_scope: Mapped[str] = mapped_column(String(64), nullable=False, default="ALL")
    note_outcome: Mapped[str] = mapped_column(String(32), nullable=False)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False, default="CUSTOMER_EXPLICIT")
    verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    note_updated_at: Mapped[str] = mapped_column(String(100), nullable=False, default=_utc_now)
    created_at: Mapped[str] = mapped_column(String(100), nullable=False, default=_utc_now)
    updated_at: Mapped[str] = mapped_column(
        String(100), nullable=False, default=_utc_now, onupdate=_utc_now
    )

    __table_args__ = (
        CheckConstraint(_OUTCOME_CK, name="note_outcome"),
        Index("ix_customer_memories_customer_id", "customer_id"),
        Index("ix_customer_memories_outcome", "note_outcome"),
    )


class AdviceRecord(Base):
    __tablename__ = "advice_records"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_new_id)
    check_id: Mapped[str] = mapped_column(
        ForeignKey("judgment_history.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    customer_id: Mapped[str] = mapped_column(String(64), nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    opening_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    structured_explanation: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    fact_refs: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    blocked_actions: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    snapshot: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    generation_source: Mapped[str] = mapped_column(String(32), nullable=False, default="TEMPLATE")
    read_only: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[str] = mapped_column(String(100), nullable=False, default=_utc_now)

    __table_args__ = (
        Index("ix_advice_records_customer_id", "customer_id"),
    )


class FeedbackRecord(Base):
    __tablename__ = "feedback_records"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_new_id)
    check_id: Mapped[str | None] = mapped_column(
        ForeignKey("judgment_history.id", ondelete="SET NULL"), nullable=True
    )
    customer_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    feedback_type: Mapped[str] = mapped_column(String(32), nullable=False)
    rating: Mapped[str] = mapped_column(String(32), nullable=False)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    occurred_at: Mapped[str | None] = mapped_column(String(100), nullable=True)
    created_at: Mapped[str] = mapped_column(String(100), nullable=False, default=_utc_now)

    __table_args__ = (
        CheckConstraint(_FEEDBACK_TYPE_CK, name="feedback_type"),
        CheckConstraint(_RATING_CK, name="rating"),
        Index("ix_feedback_records_check_id", "check_id"),
        Index("ix_feedback_records_customer_id", "customer_id"),
    )


class KnowledgeDocument(Base):
    __tablename__ = "knowledge_documents"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_new_id)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    source_name: Mapped[str] = mapped_column(String(200), nullable=False)
    source_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    tags: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[str] = mapped_column(String(100), nullable=False, default=_utc_now)
    updated_at: Mapped[str] = mapped_column(String(100), nullable=False, default=_utc_now)

    __table_args__ = (
        Index("ix_knowledge_documents_category", "category"),
        Index("ix_knowledge_documents_updated_at", "updated_at"),
    )
