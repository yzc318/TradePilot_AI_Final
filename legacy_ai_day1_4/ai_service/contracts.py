"""Strict V1 input validation. Never infer status, holidays or time rules in this module."""
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

VALID_STATUS = {"BLUE", "YELLOW", "RED", "UNKNOWN"}
VALID_QUALITY = {"verified", "partial", "unknown"}

class ContractError(ValueError):
    pass

@dataclass(frozen=True)
class RuleResult:
    status: str
    data_quality: str
    reasons: tuple[str, ...]
    checked_at: str | None = None
    local_datetime: str | None = None
    timezone: str | None = None
    rule_version: str | None = None
    reason_codes: tuple[str, ...] = ()
    evidence: tuple[dict, ...] = ()
    utc_datetime: str | None = None
    utc_offset: str | None = None
    source_datetime: str | None = None
    source_timezone: str | None = None
    requested_local_datetime: str | None = None
    time_resolution: str | None = None
    dst_state: str | None = None
    dst_fold: int | None = None
    crosses_date: bool | None = None
    rule_effective_at: str | None = None
    rule_expires_at: str | None = None
    rule_time_state: str | None = None

def _optional_string(obj, key, limit=80):
    value = obj.get(key)
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ContractError(f"{key}: 必须为非空且长度不超过 {limit} 的字符串")
    return value

def _aware_datetime(value, name):
    if value is None:
        return
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if dt.utcoffset() is None:
            raise ValueError("missing offset")
    except (ValueError, TypeError):
        raise ContractError(f"{name}: 必须为带 UTC 偏移量的 ISO 8601 时间")

def validate_rule_result(payload: dict) -> RuleResult:
    if not isinstance(payload, dict):
        raise ContractError("rule_result 必须为 JSON 对象")
    status = payload.get("status")
    quality = payload.get("data_quality")
    if not isinstance(status, str) or status not in VALID_STATUS:
        raise ContractError("status 必须是 BLUE/YELLOW/RED/UNKNOWN")
    if not isinstance(quality, str) or quality not in VALID_QUALITY:
        raise ContractError("data_quality 必须是 verified/partial/unknown")
    reasons = payload.get("reasons")
    if not isinstance(reasons, list) or not (1 <= len(reasons) <= 12):
        raise ContractError("reasons 必须是 1–12 条规则依据")
    if any(not isinstance(s, str) or not s.strip() or len(s) > 240 for s in reasons):
        raise ContractError("reasons 中每一项必须是 1–240 字的非空字符串")
    checked_at = _optional_string(payload, "checked_at")
    local_datetime = _optional_string(payload, "local_datetime")
    timezone = _optional_string(payload, "timezone")
    rule_version = _optional_string(payload, "rule_version", 32)
    _aware_datetime(checked_at, "checked_at")
    _aware_datetime(local_datetime, "local_datetime")
    if timezone:
        try:
            ZoneInfo(timezone)
        except (ZoneInfoNotFoundError, ValueError):
            raise ContractError("timezone 必须是有效的 IANA 时区")

    reason_codes = payload.get("reason_codes", [])
    if not isinstance(reason_codes, list) or len(reason_codes) > 12 or any(
        not isinstance(code, str) or not code or len(code) > 64 or
        not all(ch.isascii() and (ch.isupper() or ch.isdigit() or ch == "_") for ch in code)
        for code in reason_codes
    ):
        raise ContractError("reason_codes 必须是最多12条的大写英文数字下划线代码")
    evidence = payload.get("evidence", [])
    if not isinstance(evidence, list) or len(evidence) > 12:
        raise ContractError("evidence 必须是最多12项数组")
    clean_evidence = []
    for item in evidence:
        if not isinstance(item, dict) or not {"code", "detail", "source"} <= set(item):
            raise ContractError("evidence 项需要 code、detail、source")
        if set(item) - {"code", "detail", "source", "verified"}:
            raise ContractError("evidence 含未经约定的字段")
        if any(not isinstance(item[key], str) or not item[key].strip() or len(item[key]) > 240
               for key in ("code", "detail", "source")):
            raise ContractError("evidence 文本字段不合法")
        if "verified" in item and not isinstance(item["verified"], bool):
            raise ContractError("evidence.verified 必须为布尔值")
        clean_evidence.append(dict(item))
    from .time_guard import validate_time_addendum
    time_facts = validate_time_addendum(payload, local_datetime, timezone)
    return RuleResult(status, quality, tuple(reasons),
                      checked_at, local_datetime, timezone, rule_version,
                      tuple(reason_codes), tuple(clean_evidence),
                      **time_facts)
