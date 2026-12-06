from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints

Identifier = Annotated[str, StringConstraints(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")]


class ExperienceSearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    customer_id: Identifier | None = None
    query: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    country_code: Literal["DE", "US", "JP"] | None = None
    region_code: str | None = Field(default=None, max_length=64)
    city_code: str | None = Field(default=None, max_length=64)
    limit: int = Field(default=5, ge=1, le=20)


class ExperienceItem(BaseModel):
    entry_id: str
    title: str
    snippet: str
    scope: Literal["COUNTRY", "GLOBAL"]
    relevance: float
    matched_terms: list[str]
    source_name: str
    source_type: Literal["ZHIHU_REFERENCE", "DEMO_REFERENCE"]
    is_demo: bool = False
    source_url: str | None
    published_at: str | None
    retrieved_at: str
    reliability: Literal["UNVERIFIED"]


class Degradation(BaseModel):
    is_degraded: bool
    services_unavailable: list[str]
    reason: str | None = None


class ExperienceIndex(BaseModel):
    index_version: str
    strategy: Literal["COUNTRY_FILTER+KEYWORD_BIGRAM", "ZHIHU_OFFICIAL_SEARCH"]
    is_demo_index: bool
    entry_count: int


class ExperienceCache(BaseModel):
    enabled: bool
    hit: bool
    ttl_seconds: int
    age_seconds: int | None = None


class ExperienceSearchResponse(BaseModel):
    items: list[ExperienceItem]
    total_candidates: int
    returned: int
    query_status: Literal["MATCHED", "FALLBACK", "NO_MATCH"]
    index: ExperienceIndex
    cache: ExperienceCache
    degradation: Degradation


class FeedbackRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    check_id: Identifier | None = None
    customer_id: Identifier | None = None
    feedback_type: Literal["CONTACT_RESULT", "TIMING_ACCURACY", "DATA_ISSUE"]
    rating: Literal["HELPFUL", "NOT_HELPFUL", "NEUTRAL"]
    comment: Annotated[str, StringConstraints(max_length=2000)] | None = None
    occurred_at: AwareDatetime | None = None


class FeedbackResponse(BaseModel):
    feedback_id: str
    saved: bool
    evidence_only: bool
    affects_history: bool
    linked_status: str | None
    created_at: str
