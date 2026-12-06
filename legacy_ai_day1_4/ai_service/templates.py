"""Auditable fallback: all business facts originate in rules, never from AI."""
from .contracts import RuleResult
from .time_guard import time_facts_for_display

SUMMARIES = {
    "BLUE": "规则引擎给出了适合联系的判断。",
    "YELLOW": "规则引擎提示联系时机需要谨慎处理。",
    "RED": "规则引擎判定当前不适合联系。",
    "UNKNOWN": "现有规则数据不足，暂时无法确认联系时机。",
}
SUGGESTIONS = {
    "BLUE": "可按业务流程准备联系；发送前仍需确认客户的最新偏好。",
    "YELLOW": "建议改期或人工核实相关条件，不应自动发送。",
    "RED": "请暂缓联系，并由规则引擎重新评估其他时间。",
    "UNKNOWN": "暂勿据此发送；请补充规则所需数据后重新判断。",
}

def build_template(rule: RuleResult) -> dict:
    suggestion = SUGGESTIONS[rule.status]
    summary = SUMMARIES[rule.status]
    if rule.status == "BLUE" and rule.data_quality != "verified":
        summary = "规则状态为 BLUE，但数据未完全核实，不能据此直接发送。"
    warnings = []
    if rule.data_quality == "partial":
        warnings.append("部分证据尚未核实，不能把缺失信息当成规则通过。")
        if rule.status == "BLUE":
            suggestion = "虽然规则状态为 BLUE，但证据不完整；请先人工核实缺失信息再决定是否发送。"
    elif rule.data_quality == "unknown":
        warnings.append("数据质量未知，不能将未知数据视为无风险。")
        if rule.status == "BLUE":
            suggestion = "虽然规则状态为 BLUE，但数据质量未知；请先补齐并核实证据再决定是否发送。"
    if rule.status == "UNKNOWN":
        warnings.append("UNKNOWN 不表示可以联系。")
    if rule.status == "RED":
        warnings.append("RED 不允许被 AI、知乎经验或数据缺失覆盖。")
    return {
        "status": rule.status,
        "data_quality": rule.data_quality,
        "summary": summary,
        "reason_texts": list(rule.reasons),
        "reason_codes": list(rule.reason_codes),
        "evidence": [dict(item) for item in rule.evidence],
        "recommendation": suggestion,
        "warnings": warnings,
        "checked_at": rule.checked_at,
        "local_datetime": rule.local_datetime,
        "timezone": rule.timezone,
        "rule_version": rule.rule_version,
        "time_facts": time_facts_for_display(rule),
        "ai_narrative": None,
        "generator": "template",
        "fallback_code": None,
    }
