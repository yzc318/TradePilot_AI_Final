from importlib.resources import files
from datetime import datetime, timezone
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator
from pydantic_core import PydanticCustomError

from app.core.timezones import load_timezone

ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
CompanyText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
RegionCode = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]
CountryCode = Literal["DE", "US", "JP"]

_INVALID_REGION = PydanticCustomError(
    "INVALID_REGION", "地区或城市代码仅允许 A-Z a-z 0-9 . _ : -，不校验未冻结的代码标准"
)
_INVALID_COUNTRY_TIMEZONE = PydanticCustomError(
    "INVALID_COUNTRY_TIMEZONE", "客户时区必须是所属国家的标准 IANA 时区，不能用国家猜测时区或使用别名"
)
_TIMEZONE_CONFLICT = PydanticCustomError(
    "TIMEZONE_CONFLICT", "timezone 与 customer_timezone 同时提供且不一致，不能隐式选择"
)


def validate_timezone(value: str) -> str:
    try:
        load_timezone(value)
    except ValueError as exc:
        raise PydanticCustomError("INVALID_TIMEZONE", "必须提供合法 IANA 时区") from exc
    return value


def validate_country_timezone(country_code: str, timezone: str) -> None:
    entries = files("tzdata").joinpath("zoneinfo", "zone.tab").read_text(encoding="utf-8")
    supported = {
        line.split()[2]
        for line in entries.splitlines()
        if line and not line.startswith("#") and line.split()[0] == country_code
    }
    if timezone not in supported:
        raise _INVALID_COUNTRY_TIMEZONE


def _adapt_legacy_timezone(values):
    if isinstance(values, dict) and "timezone" in values:
        legacy = values["timezone"]
        if "customer_timezone" in values and values["customer_timezone"] != legacy:
            raise _TIMEZONE_CONFLICT
        values = {**values, "customer_timezone": legacy}
        values.pop("timezone", None)
    return values


def _safe_code(value):
    if value is not None and not all(char.isascii() and (char.isalnum() or char in "._:-") for char in value):
        raise _INVALID_REGION
    return value


class CustomerCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: ShortText
    company: CompanyText
    country: ShortText
    country_code: CountryCode
    region_code: RegionCode | None = None
    city_code: RegionCode | None = None
    city: ShortText | None = None
    customer_timezone: ShortText
    customer_notes: str = Field(default="", max_length=5000)
    email: str | None = Field(default=None, max_length=254)
    phone: str | None = Field(default=None, max_length=64)
    last_contact_at: str | None = Field(default=None, max_length=40)

    @field_validator("last_contact_at")
    @classmethod
    def valid_last_contact(cls, value):
        if value is None:
            return None
        try:
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
            if dt.tzinfo is None or dt.utcoffset() is None:
                raise ValueError()
            return dt.astimezone(timezone.utc).isoformat()
        except (ValueError, OverflowError):
            raise ValueError("最近联系时间必须包含日期、时间及 UTC 偏移") from None

    @field_validator("email", "phone")
    @classmethod
    def clean_contact_field(cls, value):
        return value.strip() or None if value is not None else None

    @model_validator(mode="before")
    @classmethod
    def adapt_legacy_timezone(cls, values):
        return _adapt_legacy_timezone(values)

    @field_validator("region_code", "city_code")
    @classmethod
    def valid_code(cls, value):
        return _safe_code(value)

    @field_validator("customer_timezone")
    @classmethod
    def valid_timezone(cls, value):
        return validate_timezone(value)

    @model_validator(mode="after")
    def check_country_timezone(self):
        validate_country_timezone(self.country_code, self.customer_timezone)
        return self


class CustomerPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: ShortText | None = None
    company: CompanyText | None = None
    country: ShortText | None = None
    country_code: CountryCode | None = None
    region_code: RegionCode | None = None
    city_code: RegionCode | None = None
    city: ShortText | None = None
    customer_timezone: ShortText | None = None
    customer_notes: str | None = Field(default=None, max_length=5000)
    email: str | None = Field(default=None, max_length=254)
    phone: str | None = Field(default=None, max_length=64)
    last_contact_at: str | None = Field(default=None, max_length=40)

    @field_validator("last_contact_at")
    @classmethod
    def valid_last_contact(cls, value):
        if value is None:
            return None
        try:
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
            if dt.tzinfo is None or dt.utcoffset() is None:
                raise ValueError()
            return dt.astimezone(timezone.utc).isoformat()
        except (ValueError, OverflowError):
            raise ValueError("最近联系时间必须包含日期、时间及 UTC 偏移") from None

    @field_validator("email", "phone")
    @classmethod
    def clean_contact_field(cls, value):
        return value.strip() or None if value is not None else None

    @model_validator(mode="before")
    @classmethod
    def adapt_legacy_timezone(cls, values):
        return _adapt_legacy_timezone(values)

    @field_validator("region_code", "city_code")
    @classmethod
    def valid_code(cls, value):
        return _safe_code(value)

    @field_validator("customer_timezone")
    @classmethod
    def valid_timezone(cls, value):
        if value is not None:
            validate_timezone(value)
        return value

    @model_validator(mode="after")
    def check_patch(self):
        if not self.model_fields_set:
            raise ValueError("至少提供一个需要修改的字段")
        required = {"name", "company", "country", "country_code", "customer_timezone", "customer_notes"}
        for key in required.intersection(self.model_fields_set):
            if getattr(self, key) is None:
                raise ValueError(f"{key} 不允许为 null")
        return self


class CustomerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    customer_id: str = Field(validation_alias="id")
    name: str
    company: str
    country: str
    country_code: CountryCode
    region_code: str | None = None
    city_code: str | None = None
    city: str | None = None
    customer_timezone: str = Field(validation_alias="timezone")
    customer_notes: str = ""
    email: str | None = None
    phone: str | None = None
    last_contact_at: str | None = None
    is_demo: bool
    data_source: str
    created_at: str
    updated_at: str
    note_updated_at: str | None = None


class CustomerPage(BaseModel):
    items: list[CustomerOut]
    page: int
    page_size: int
    total: int
