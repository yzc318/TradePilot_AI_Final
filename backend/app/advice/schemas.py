from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class AdviceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    customer_id: Annotated[str, StringConstraints(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")]
    check_id: Annotated[str, StringConstraints(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")]
    language: Literal["zh-CN", "en-US"] = "zh-CN"
    channel: str | None = Field(default=None, max_length=64)
    purpose: str | None = Field(default=None, max_length=64)
    user_context: Text | None = None


class Degradation(BaseModel):
    is_degraded: bool
    services_unavailable: list[str]
    reason: str | None = None


class StructuredExplanation(BaseModel):
    verdict: str
    why: list[str]
    data_limits: list[str]
    next_step: str


class AdviceSnapshot(BaseModel):
    rule_version: str | None = None
    evaluated_at: str | None = None
    data_quality: str | None = None
    is_demo: bool = False


class Citation(BaseModel):
    citation_id: str
    evidence_index: int
    evidence_type: str
    source_id: str | None = None


class AdviceResponse(BaseModel):
    advice_id: str | None = None
    check_id: str
    status: Literal["BLUE", "YELLOW", "RED", "UNKNOWN"]
    explanation: str
    opening_message: str | None
    structured_explanation: StructuredExplanation
    fact_refs: list[str]
    blocked_actions: list[str]
    snapshot: AdviceSnapshot
    read_only: Literal[True] = True
    generation_source: Literal["AI", "TEMPLATE", "NONE"]
    degradation: Degradation

    decision_summary: str
    human_reason: list[str]
    suggested_opening: str | None
    caution: str
    citation_ids: list[str]
    citations: list[Citation]
    prompt_version: str
    fallback_code: str | None = None


class SavedAdvice(BaseModel):
    explanation_id: str
    generated_at: str
    output: AdviceResponse
