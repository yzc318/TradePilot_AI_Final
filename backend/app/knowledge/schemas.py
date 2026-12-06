from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Category = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]
Content = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20000)]
SourceName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Tag = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=32)]


def _validate_source_url(value: str | None) -> str | None:
    if value is None:
        return None
    parts = urlsplit(value)
    if parts.scheme not in {"http", "https"} or not parts.netloc or parts.query or parts.fragment:
        raise ValueError("source_url 必须是明确的 http/https 来源，不能带查询参数或锚点")
    return value


class KnowledgeDocumentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: Title
    category: Category
    content: Content
    source_name: SourceName
    source_url: str | None = Field(default=None, max_length=500)
    tags: list[Tag] = Field(default_factory=list, max_length=20)
    is_demo: bool = False

    @field_validator("source_url")
    @classmethod
    def valid_source_url(cls, value):
        return _validate_source_url(value)


class KnowledgeDocumentPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: Title | None = None
    category: Category | None = None
    content: Content | None = None
    source_name: SourceName | None = None
    source_url: str | None = Field(default=None, max_length=500)
    tags: list[Tag] | None = Field(default=None, max_length=20)
    is_demo: bool | None = None

    @field_validator("source_url")
    @classmethod
    def valid_source_url(cls, value):
        return _validate_source_url(value)


    @model_validator(mode="after")
    def non_nullable_fields(self):
        for name in self.model_fields_set - {"source_url"}:
            if getattr(self, name) is None:
                raise ValueError(f"{name} 不可为空")
        return self


class KnowledgeDocumentOut(BaseModel):
    document_id: str
    title: str
    category: str
    content: str
    source_name: str
    source_url: str | None
    tags: list[str]
    is_demo: bool
    used_for_decision: Literal[False] = False
    created_at: str
    updated_at: str


class KnowledgeDocumentPage(BaseModel):
    items: list[KnowledgeDocumentOut]
    page: int
    page_size: int
    total: int


class KnowledgeSearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    keyword: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    category: str | None = Field(default=None, max_length=64)
    limit: int = Field(default=5, ge=1, le=20)


class KnowledgeSearchItem(BaseModel):
    document_id: str
    title: str
    category: str
    snippet: str
    citation_id: str
    source_id: str
    updated_at: str
    snippet_start: int = Field(ge=0)
    snippet_end: int = Field(ge=0)
    match_in_content: bool
    matched_terms: list[str]
    source_name: str
    source_url: str | None
    tags: list[str]
    score: float
    is_demo: bool
    used_for_decision: Literal[False] = False


class KnowledgeSearchResponse(BaseModel):
    keyword: str
    total: int
    returned: int
    query_status: Literal["MATCHED", "NO_MATCH"]
    items: list[KnowledgeSearchItem]
    used_for_decision: Literal[False] = False
    note: str = "知识库资料仅供文本参考，不作为官方节假日或规则证据，不参与 BLUE/YELLOW/RED 裁决。"


class KnowledgeAskRequest(KnowledgeSearchRequest):
    use_ai: bool = False


class KnowledgeAskResponse(BaseModel):
    keyword: str
    answer: str
    citations: list[KnowledgeSearchItem]
    generation_source: Literal["AI", "EXTRACTIVE", "NONE"]
    fallback_code: str | None = None
    used_for_decision: Literal[False] = False
    prompt_version: str = "tradepilot-kb-v1.1"
    note: str = "仅为企业知识资料原文摘录，不表示已核验其事实或完整回答问题；不参与联系时机规则裁决。"

    @model_validator(mode="after")
    def verify_citations(self):
        if self.generation_source == "NONE":
            if self.citations:
                raise ValueError("无答案不得附假引用")
        else:
            if not self.citations or self.answer != "\n".join(f"[{i+1}] {item.snippet}" for i, item in enumerate(self.citations)):
                raise ValueError("回答必须与引用原文完全一致")
            if len({item.citation_id for item in self.citations}) != len(self.citations):
                raise ValueError("引用 ID 不得重复")
        return self


class KnowledgeAIStatus(BaseModel):
    ai_enabled: bool
    ai_provider: str
    ai_model: str
    ai_key_configured: bool
    zhihu_key_configured: bool
    zhida_local_24h_limit: int
    zhida_local_used: int | None = None
    zhida_local_remaining: int | None = None
    zhida_total: int | None = None
    zhihu_search_total: int | None = None
    quota_status: Literal["NOT_REQUESTED", "AVAILABLE", "UNAVAILABLE"]
    zhihu_search_remaining: int | None = None
    zhida_remaining: int | None = None
    fallback_code: str | None = None

