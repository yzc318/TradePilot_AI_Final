import re
from datetime import datetime, timezone
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator
from pydantic_core import PydanticCustomError

from app.core.timezones import load_timezone

IanaTimezone = Annotated[str, StringConstraints(min_length=1, max_length=100)]
Identifier = Annotated[str, StringConstraints(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")]
MachineText = Annotated[str, StringConstraints(min_length=1, max_length=64, pattern=r"^[A-Z][A-Z0-9_]*$")]


def require_aware_iso(value):
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+-]\d{2}:\d{2})", value) or value.endswith("-00:00"):
        raise PydanticCustomError("INVALID_DATETIME", "时间必须为带秒和明确 UTC 偏移的 ISO 8601 字符串")
    try:
        datetime.fromisoformat(value)
    except ValueError as exc:
        raise PydanticCustomError("INVALID_DATETIME", "日期或时间值不合法") from exc
    return value


def require_timezone(value):
    try:
        load_timezone(value)
    except (ValueError, TypeError) as exc:
        raise PydanticCustomError("INVALID_TIMEZONE", "必须提供合法 IANA 时区") from exc
    return value


class TimeConvertRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    local_datetime: str = Field(description="来源时区的墙上时间，带秒、不带UTC偏移", examples=["2026-11-22T14:30:00"])
    source_timezone: IanaTimezone
    customer_timezone: IanaTimezone
    selected_utc_offset: str | None = Field(default=None, description="重复墙上时间选中的UTC偏移，格式±HH:MM")

    @field_validator("local_datetime")
    @classmethod
    def valid_wall_time(cls, value):
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?", value):
            raise PydanticCustomError("INVALID_DATETIME", "local_datetime 必须带秒且不能含 UTC 偏移")
        try:
            datetime.fromisoformat(value)
        except ValueError as exc:
            raise PydanticCustomError("INVALID_DATETIME", "日期或时间值不合法") from exc
        return value

    @field_validator("source_timezone", "customer_timezone")
    @classmethod
    def valid_timezone(cls, value):
        return require_timezone(value)

    @field_validator("selected_utc_offset")
    @classmethod
    def valid_offset(cls, value):
        if value is not None and (not re.fullmatch(r"[+-](?:[01]\d|2[0-3]):[0-5]\d", value) or value == "-00:00"):
            raise PydanticCustomError("INVALID_DATETIME", "selected_utc_offset 必须为明确的±HH:MM偏移")
        return value


class TimeConvertResult(BaseModel):
    scheduled_at: str
    source_timezone: str
    customer_timezone: str
    customer_local_datetime: str
    china_local_datetime: str
    utc_datetime: str
    day_offset: int
    tzdata_version: str
    source_weekday_iso: int = Field(ge=1, le=7)
    customer_weekday_iso: int = Field(ge=1, le=7)
    china_weekday_iso: int = Field(ge=1, le=7)
    source_utc_offset_seconds: int
    customer_utc_offset_seconds: int
    customer_is_daylight_saving: bool
    customer_local_time_fold: Literal[0, 1]
    iana_version: str


class ContactContext(BaseModel):
    model_config = ConfigDict(extra="forbid")

    channel: MachineText | None = None
    purpose: MachineText | None = None
    risk_mode: Literal["AVOID_DISTURBANCE", "AVOID_DELAY"] | None = None


class TimeCheckRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    customer_id: Identifier
    scheduled_at: AwareDatetime = Field(description="唯一绝对时刻，带秒和UTC偏移；偏移须匹配source_timezone", examples=["2026-11-22T14:30:00+08:00"])
    customer_timezone: IanaTimezone
    source_timezone: IanaTimezone
    deadline_at: AwareDatetime | None = None
    context: ContactContext | None = None

    @model_validator(mode="before")
    @classmethod
    def adapt_legacy_input(cls, value):
        if not isinstance(value, dict):
            return value
        value = dict(value)
        if "timezone" in value:
            legacy = value.pop("timezone")
            if "customer_timezone" in value and value["customer_timezone"] != legacy:
                raise PydanticCustomError("TIMEZONE_CONFLICT", "新旧客户时区字段不一致")
            value["customer_timezone"] = legacy
        if "concern" in value:
            concern = value.pop("concern")
            modes = {"avoid_disturbance": "AVOID_DISTURBANCE", "avoid_delay": "AVOID_DELAY"}
            if concern is not None:
                if not isinstance(concern, str) or concern not in modes:
                    raise PydanticCustomError("VALIDATION_ERROR", "concern 不是合法关注点")
                raw_context = value.get("context")
                if raw_context is not None and not isinstance(raw_context, dict):
                    raise PydanticCustomError("VALIDATION_ERROR", "context 必须是对象")
                context = dict(raw_context or {})
                if context.get("risk_mode") not in {None, modes[concern]}:
                    raise PydanticCustomError("VALIDATION_ERROR", "新旧风险模式不一致")
                context["risk_mode"] = modes[concern]
                value["context"] = context
        return value

    @field_validator("scheduled_at", "deadline_at", mode="before")
    @classmethod
    def valid_instant(cls, value, info):
        if value is None and info.field_name == "deadline_at":
            return None
        return require_aware_iso(value)

    @field_validator("customer_timezone", "source_timezone")
    @classmethod
    def valid_timezone(cls, value):
        return require_timezone(value)

    @model_validator(mode="after")
    def match_source_offset(self):
        try:
            source = self.scheduled_at.astimezone(timezone.utc).astimezone(load_timezone(self.source_timezone))
        except (OverflowError, ValueError) as exc:
            raise PydanticCustomError("INVALID_DATETIME", "时间超出可换算范围") from exc
        if source.utcoffset() != self.scheduled_at.utcoffset():
            raise PydanticCustomError("OFFSET_MISMATCH", "scheduled_at 的偏移与 source_timezone 不一致，不会静默修正")
        return self


class TimeFacts(BaseModel):
    model_config = ConfigDict(extra="forbid")

    working_hours: dict | None
    is_weekend: bool | None
    holiday_status: Literal["unknown", "holiday", "not_holiday"]
    holiday_names: list[str]
    coverage_scope: str | None
    jurisdiction: str | None
    time_data_source: Literal["tzdata"]
    tzdata_version: str
    iana_version: str
    local_weekday_iso: int = Field(ge=1, le=7)
    local_date: str
    local_time: str
    utc_offset_minutes: float
    utc_offset_seconds: int
    tz_abbreviation: str
    is_daylight_saving: bool
    local_time_fold: Literal[0, 1]
    utc_datetime: str


class Degradation(BaseModel):
    is_degraded: bool
    services_unavailable: list[str]


class TimeCheckResult(BaseModel):
    check_id: str
    customer_id: str
    scheduled_at: str
    customer_timezone: str
    source_timezone: str
    deadline_at: str | None
    context: ContactContext | None
    status: Literal["BLUE", "YELLOW", "RED", "UNKNOWN"]
    reason_codes: list[str]
    reasons: list[str]
    data_quality: Literal["verified", "partial", "unknown"]
    missing_data: list[str]
    customer_local_datetime: str
    china_local_datetime: str
    country_code: str
    region_code: str | None
    city_code: str | None
    tzdata_version: str
    facts: TimeFacts
    evidence: list[dict]
    data_sources: list[dict]
    recommended_windows: list[dict]
    window_unavailable_reason: str | None
    advice: str | None
    explanation: str
    rule_version: str
    business_spec_version: str
    evaluated_at: str
    engine_ready: bool
    evaluation_stage: Literal["FULL_RULES"]
    is_demo: bool
    degradation: Degradation


class HistoryPage(BaseModel):
    items: list[TimeCheckResult]
    page: int
    page_size: int
    total: int
