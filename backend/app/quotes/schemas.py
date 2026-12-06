from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from app.deal_reviews import Category, Specification
from app.knowledge.schemas import KnowledgeSearchItem
from app.timing.schemas import Identifier, TimeCheckResult

Unit = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20)]
Currency = Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True, pattern=r"^[A-Za-z]{3}$")]
TradeTerm = Literal["EXW", "FCA", "FOB", "CFR", "CIF", "CPT", "CIP", "DAP", "DPU", "DDP", "FAS"]
Money = Annotated[Decimal, Field(gt=0, max_digits=12, decimal_places=4)]
Basis = Literal["HISTORY", "DEMO_COST", "INSUFFICIENT"]


class ContactPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    customer_id: Identifier
    beijing_datetime: Annotated[str, StringConstraints(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}$")]

    @field_validator("beijing_datetime")
    @classmethod
    def valid_datetime(cls, value: str) -> str:
        try:
            datetime.fromisoformat(value)
        except ValueError as exc:
            raise ValueError("计划联系日期或时间不合法") from exc
        return value


class QuoteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    submission_id: UUID | None = None
    product: Category
    specification: Specification
    market: Category
    quantity: int = Field(gt=0, le=1_000_000_000)
    unit: Unit
    currency: Currency
    trade_term: TradeTerm
    target_price: Money | None = None
    delivery_date: date | None = None
    notes: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1500)] = ""
    is_demo: bool = False
    use_ai: bool = False
    contact: ContactPlan | None = None


class QuotePrice(BaseModel):
    unit_low: Decimal
    unit_high: Decimal
    unit_recommended: Decimal
    total_recommended: Decimal
    target_position: Literal["BELOW", "IN_RANGE", "ABOVE"] | None


class HistoryReference(BaseModel):
    id: str
    closed_on: date
    quantity: int
    unit_price: Decimal
    is_demo: bool


class CostItem(BaseModel):
    label: str
    unit_cost: Decimal


class DemoCost(BaseModel):
    source_id: str
    updated_on: date
    components: list[CostItem]
    total_unit_cost: Decimal
    markup_low: Decimal
    markup_high: Decimal


class AdviceEvidence(BaseModel):
    type: Literal["history", "demo_cost", "knowledge"]
    id: str


class QuoteAdvice(BaseModel):
    explanation: str
    negotiation: str
    risks: list[str]
    generation_source: Literal["AI", "TEMPLATE"]
    fallback_code: str | None
    prompt_version: str = "tradepilot-quote-v1"
    choice: Literal["A", "B", "C"] | None = None
    evidence_refs: list[AdviceEvidence] = Field(default_factory=list)


class QuoteResult(BaseModel):
    quote_id: str
    created_at: str
    requirement: QuoteRequest
    basis: Basis
    confidence: Literal["LIMITED", "DEMO", "INSUFFICIENT"]
    price: QuotePrice | None
    cost: DemoCost | None
    comparable_orders: list[HistoryReference]
    knowledge_refs: list[KnowledgeSearchItem]
    knowledge_status: Literal["MATCHED", "NO_MATCH", "UNAVAILABLE"]
    advice: QuoteAdvice
    timing: TimeCheckResult | None


class QuoteSummary(BaseModel):
    quote_id: str
    created_at: str
    product: str
    market: str
    basis: Basis
    is_demo: bool


class QuotePage(BaseModel):
    items: list[QuoteSummary]
    total: int
    page: int
    page_size: int
