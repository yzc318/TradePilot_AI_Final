from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StringConstraints, field_validator, Field

from app.knowledge.schemas import KnowledgeSearchItem
from app.timing.schemas import Identifier, TimeCheckResult

InquiryField = Literal["product", "quantity", "delivery", "price", "specification", "sample"]
Topic = Literal["quote", "delivery", "sample", "specification", "general"]


class InquiryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    submission_id: UUID
    customer_id: Identifier
    original_text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)]
    beijing_datetime: Annotated[str, StringConstraints(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}$")]
    use_ai: bool = False

    @field_validator("beijing_datetime")
    @classmethod
    def valid_datetime(cls, value: str) -> str:
        try:
            datetime.fromisoformat(value)
        except ValueError as exc:
            raise ValueError("计划回复日期或时间不合法") from exc
        return value


class InquiryFields(BaseModel):
    product: str | None = None
    quantity: str | None = None
    delivery: str | None = None
    price: str | None = None
    specification: str | None = None
    sample: str | None = None


class InquiryAnalysis(BaseModel):
    fields: InquiryFields
    topics: list[Topic]
    pending: list[InquiryField]
    reply: str
    reply_language: Literal["zh-CN", "en-US"]
    generation_source: Literal["AI", "TEMPLATE"]
    fallback_code: str | None = None
    prompt_version: str
    knowledge_refs: list[KnowledgeSearchItem]
    knowledge_status: Literal["MATCHED","NO_MATCH","UNAVAILABLE"] = "NO_MATCH"
    summary: str = ""
    cautions: list[str] = Field(default_factory=list)


class InquirySummary(BaseModel):
    inquiry_id: str
    customer_id: str | None
    customer_name: str
    product: str | None
    created_at: str


class InquiryResult(InquirySummary):
    original_text: str
    analysis: InquiryAnalysis
    timing: TimeCheckResult


class InquiryPage(BaseModel):
    items: list[InquirySummary]
    total: int
    page: int
    page_size: int
