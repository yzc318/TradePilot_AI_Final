"""Day3 immutable temporal fact contract: parse formats, NEVER convert time zones.

All timestamps, cross-day flags, DST/fold decisions and rule effective statuses
MUST originate in the authoritative backend. This module cannot infer any of them.
"""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
import re
from .contracts import ContractError

EXTRA_TIME_FIELDS = (
    "utc_datetime", "utc_offset", "source_datetime", "source_timezone",
    "requested_local_datetime", "time_resolution", "dst_state", "dst_fold",
    "crosses_date", "rule_effective_at", "rule_expires_at", "rule_time_state"
)
# The first three are present in the original V1 contract.
IMMUTABLE_TIME_FIELDS = (
    "checked_at", "local_datetime", "timezone", *EXTRA_TIME_FIELDS
)

TIME_RESOLUTION = {"valid", "ambiguous", "nonexistent", "unknown"}
DST_STATES = {"dst", "standard", "not_applicable", "unknown"}
RULE_TIME_STATES = {"effective", "not_yet_effective", "expired", "unknown"}
LOCAL_NAIVE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?$")
OFFSET_RE = re.compile(r"^([+-])(\d{2}):(\d{2})$")


def _optional_text(obj, name, maxlen=100):
    value = obj.get(name)
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip() or len(value) > maxlen:
        raise ContractError(f"{name}: 必须是非空且长度不超过 {maxlen} 的字符串")
    return value


def _aware(obj, name):
    value = _optional_text(obj, name)
    if value is None:
        return None
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if result.utcoffset() is None:
            raise ValueError("missing UTC offset")
    except (TypeError, ValueError):
        raise ContractError(f"{name}: 必须是带时区偏移量的 ISO 8601 日期时间")
    return value


def _iana(obj, key):
    value = _optional_text(obj, key)
    if value is None:
        return None
    try:
        ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError):
        raise ContractError(f"{key}: 无效 IANA 时区")
    return value


def validate_time_addendum(payload, local_datetime, timezone):
    """Validate *structure* of backend supplied facts; do not calculate outcomes.

    `utc_offset` matching local ISO timestamp is a simple literal-string
    agreement check, not a geographic timezone or DST conversion.
    """
    utc_datetime = _aware(payload, "utc_datetime")
    if utc_datetime is not None:
        dt = datetime.fromisoformat(utc_datetime.replace("Z","+00:00"))
        if dt.utcoffset() != timedelta(0):
            raise ContractError("utc_datetime: 必须为 UTC 格式（Z 或 +00:00）")

    source_datetime = _aware(payload, "source_datetime")
    source_timezone = _iana(payload, "source_timezone")
    if source_datetime and not source_timezone:
        # Source IANA zone not mandatory in the old front-end proposal;
        # an explicit source_datetime with fixed offset can be valid.
        pass

    requested_local_datetime = _optional_text(payload, "requested_local_datetime")
    if requested_local_datetime is not None:
        if not LOCAL_NAIVE_RE.fullmatch(requested_local_datetime):
            raise ContractError("requested_local_datetime: 必须为无偏移量的本地年月日时分秒")
        try:
            datetime.fromisoformat(requested_local_datetime)
        except ValueError:
            raise ContractError("requested_local_datetime: 日历字段不合法")

    utc_offset = _optional_text(payload, "utc_offset", 6)
    if utc_offset is not None:
        match = OFFSET_RE.fullmatch(utc_offset)
        if not match:
            raise ContractError("utc_offset: 应为 +HH:MM 或 -HH:MM")
        hours, minutes = int(match.group(2)), int(match.group(3))
        if minutes >= 60 or hours > 14 or (hours == 14 and minutes != 0):
            raise ContractError("utc_offset: 超出允许的 UTC 偏移格式范围")
        if local_datetime is None:
            raise ContractError("utc_offset: 缺失 local_datetime，不能孤立展示")
        suffix = "+00:00" if local_datetime.endswith("Z") else local_datetime[-6:]
        if suffix != utc_offset:
            raise ContractError("utc_offset: 与 local_datetime 字符串中的偏移不一致")

    resolution = _optional_text(payload, "time_resolution", 20)
    if resolution is not None and resolution not in TIME_RESOLUTION:
        raise ContractError("time_resolution: 不在合法枚举内")

    dst_state = _optional_text(payload, "dst_state", 20)
    if dst_state is not None and dst_state not in DST_STATES:
        raise ContractError("dst_state: 不在合法枚举内")

    fold = payload.get("dst_fold")
    if fold is not None and (type(fold) is not int or fold not in (0, 1)):
        raise ContractError("dst_fold: 必须为 0、1 或 null")
    if resolution != "ambiguous" and fold is not None:
        raise ContractError("dst_fold: 只能在 time_resolution=ambiguous 时出现")
    if resolution == "ambiguous":
        if any(x is None for x in (fold, utc_offset, utc_datetime, local_datetime, timezone)):
            raise ContractError("ambiguous: 必须提供 fold、UTC/local 时间、时区和偏移")
    if resolution == "nonexistent" and any(x is not None for x in (utc_offset, utc_datetime, local_datetime, fold)):
        raise ContractError("nonexistent: 不可伪造解析成功的当地时间或 UTC 结果")

    crosses_date = payload.get("crosses_date")
    if crosses_date is not None and type(crosses_date) is not bool:
        raise ContractError("crosses_date: 必须是 true、false 或 null")

    effective_at = _aware(payload, "rule_effective_at")
    expires_at = _aware(payload, "rule_expires_at")
    rule_time_state = _optional_text(payload, "rule_time_state", 24)
    if rule_time_state is not None and rule_time_state not in RULE_TIME_STATES:
        raise ContractError("rule_time_state: 不在合法枚举内")
    if rule_time_state == "not_yet_effective" and not effective_at:
        raise ContractError("缺失规则生效起点，不能断言尚未生效")
    if rule_time_state == "expired" and not expires_at:
        raise ContractError("缺失规则失效时间，不能断言已过期")

    return dict(
        utc_datetime=utc_datetime,
        utc_offset=utc_offset,
        source_datetime=source_datetime,
        source_timezone=source_timezone,
        requested_local_datetime=requested_local_datetime,
        time_resolution=resolution,
        dst_state=dst_state,
        dst_fold=fold,
        crosses_date=crosses_date,
        rule_effective_at=effective_at,
        rule_expires_at=expires_at,
        rule_time_state=rule_time_state,
    )


def time_facts_for_display(rule):
    """Exact values preserved from a backend-supplied RuleResult; no calculations."""
    return {key: getattr(rule, key) for key in IMMUTABLE_TIME_FIELDS}
