"""Frozen V4 prompt and constrained natural-language realization (Day9)."""
import json
from app.advice.provider import AIError

PROMPT_VERSION = "tradepilot-ai-prompt-v4.0-day9"
SYSTEM_PROMPT = """你是 TradePilot AI 的规则解释员。只能在服务器批准的表达范围内生成 json。
规则引擎的 status、data_quality、原因码、时间、时区、DST、节假日、证据、客户偏好和推荐窗口是只读事实。不得重新计算、补齐、改写或自行判断。
输入只有去标识化的规则分类和安全表达选项。不要推断客户真实意愿、假期或具体日期；不要引入知乎或外部事实。
返回且只返回 decision_summary、human_reason、suggested_opening、caution、citation_ids 五个字段。
decision_summary 选 summaries 中一条完整原文；human_reason 使用 reason_phrases 全部原文（可排序，不得遗漏、重复）；suggested_opening 选 openings 中一项，若只有 null 则输出 null；caution 选 cautions 一项；citation_ids 从 allowed_citations 选取（允许空数组）。不允许添加或改写任何字句。
RED/UNKNOWN 不生成开场；YELLOW 只生成确认改期后的草稿。演示、partial、unknown 不得宣称已核实。不要输出 markdown。
示例结构（实际值必须来自本次输入）：{"decision_summary":"规则结果需要谨慎处理。","human_reason":["客户明确要求改期。"],"suggested_opening":null,"caution":"先确认限制。","citation_ids":[]}
"""

# Per-status wording. The model selects phrasing and rationale order, not facts.
SUMMARIES = {
    "BLUE": (["规则结果支持考虑本次联系安排。", "按当前规则结论，可考虑本次联系。"], ["The rule result supports considering this contact.", "The current decision supports considering contact."]),
    "YELLOW": (["本次安排需要谨慎处理，优先考虑改期。", "建议先确认更合适的联系时机。"], ["This contact requires caution; consider rescheduling.", "Confirm a more suitable contact time first."]),
    "RED": (["规则判定本次不宜联系，建议暂缓。", "本次联系命中限制，应遵守规则结论。"], ["The rule decision advises against this contact.", "Contact restrictions apply; defer this contact."]),
    "UNKNOWN": (["关键事实不足，目前无法判断是否宜联系。", "目前不能确认可联系，应先补充信息。"], ["Evidence is insufficient to determine contact suitability.", "Contact suitability is unconfirmed; obtain more information first."]),
}
REASONS = {
    "CUSTOMER_DO_NOT_CONTACT": ("命中客户明确禁扰。", "An explicit contact restriction applies."),
    "CUSTOMER_CONFIRMED_LEAVE": ("命中客户确认休假。", "Confirmed customer leave applies."),
    "OFFICIAL_PUBLIC_HOLIDAY": ("规则命中公共假日记录。", "The rule matched a public-holiday record."),
    "BRIDGE_DAY_UNCONFIRMED_LEAVE": ("桥假休假情况尚未确认。", "Bridge-day leave is unconfirmed."),
    "OUTSIDE_BUSINESS_HOURS": ("命中非工作时段。", "The rule matched non-business hours."),
    "LOCAL_WEEKEND": ("命中当地周末。", "The rule matched a local weekend."),
    "CUSTOMER_NOTE_ALLOWS_CONTACT": ("规则识别到适用的客户许可备注。", "The rule identified applicable permission."),
    "CUSTOMER_NOTE_REQUIRES_RESCHEDULE": ("客户备注要求改期。", "The applicable preference requests rescheduling."),
    "TIMEZONE_DATA_MISSING": ("时区资料不足。", "Time-zone data is insufficient."),
    "HOLIDAY_DATA_MISSING": ("节假日资料不足。", "Holiday data is insufficient."),
    "REGION_MAPPING_INCOMPLETE": ("地区映射不完整。", "Regional mapping is incomplete."),
    "CUSTOMER_NOTE_MISSING": ("缺少明确适用的客户备注。", "An explicit applicable preference is missing."),
    "INSUFFICIENT_EVIDENCE": ("关键证据不足。", "Critical evidence is insufficient."),
    "DATA_SOURCE_UNAVAILABLE": ("数据来源不可用。", "A data source is unavailable."),
    "INSIDE_BUSINESS_HOURS": ("规则命中工作时段。", "The rule matched business hours."),
}
OPENINGS = {
    "BLUE": (["您好，想与您确认一下相关事项，方便时回复即可。", "您好，想继续沟通相关事项，您方便时我们再交流。"], ["Hello, I would like to follow up. Please reply at your convenience.", "Hello, I would be happy to continue our discussion when convenient."]),
    "YELLOW": (["您好，想与您确认一个更合适的沟通安排，方便时再交流。", "您好，希望与您约定合适的沟通时段，届时再联系。"], ["Hello, I would like to arrange a suitable time to talk.", "Hello, I would be happy to discuss this at a mutually convenient time."]),
}
CAUTIONS = {
    "BLUE": ("以规则结论为参考，不代表客户一定愿意回复。", "The decision does not guarantee the customer's willingness to respond."),
    "YELLOW": ("先确认改期，开场白仅供后续合适时段使用，不建议现在发送。", "Confirm a new time first; the opening is a later-use draft, not a message to send now."),
    "RED": ("暂缓联系，不生成联系开场白。", "Defer contact; no opening message is generated."),
    "UNKNOWN": ("先补齐或核验缺失事实，不生成联系开场白。", "Verify missing facts first; no opening message is generated."),
}


def options_for(facts: dict, language: str) -> dict:
    i = int(language == "en-US")
    status = facts["status"]
    demo = bool(facts.get("is_demo"))
    quality = facts["data_quality"]
    eligible = status in OPENINGS and (quality == "verified" or demo)
    summaries = list(SUMMARIES[status][i])
    if status == "BLUE" and quality != "verified" and not demo:
        summaries = ["规则返回 BLUE，但资料未完整核验，需先确认。" if not i else "The rule returned BLUE, but verification is incomplete; confirm first."]
    reasons = list(dict.fromkeys(REASONS.get(code, ("另有规则原因，见原始判断依据。", "See the original rule reasons."))[i] for code in facts.get("reason_codes", [])))
    if not reasons:
        reasons = ["详见后端原始判断依据。" if not i else "See the original backend decision."]
    caution = CAUTIONS[status][i]
    if status == "BLUE" and quality != "verified" and not demo:
        caution = "资料未完整核验，不生成可直接发送的开场白。" if not i else "Verification is incomplete; no send-ready opening is provided."
    if demo:
        caution += " 本结果及草稿仅为演示，不用于真实客户触达。" if not i else " Demo only; do not use for real outreach."
    if quality != "verified":
        caution += " 数据尚未完整核验。" if not i else " Data verification is incomplete."
    return {"summaries": summaries, "reason_phrases": reasons,
            "openings": OPENINGS[status][i] if eligible else [None], "cautions": [caution],
            "allowed_citations": [f"rule_evidence_{n+1}" for n, _ in enumerate(facts.get("evidence", []))]}


def messages_for(facts: dict, language: str, options: dict) -> list[dict]:
    # No check/customer IDs, name, company, raw notes, time values, URLs or third-party prose leave the server.
    preference_categories = sorted({e.get("note_outcome") for e in facts.get("evidence", [])
                                    if e.get("evidence_type") == "CUSTOMER_NOTE" and e.get("verified_at")
                                    and e.get("note_outcome") in {"DO_NOT_CONTACT", "CONFIRMED_LEAVE", "ALLOWS_CONTACT", "REQUIRES_RESCHEDULE", "UNCLEAR"}})
    data = {"status": facts["status"], "data_quality": facts["data_quality"],
            "is_demo": bool(facts.get("is_demo")), "language": language,
            "customer_country": facts.get("country_code") if facts.get("country_code") in {"US", "DE", "JP"} else None,
            "channel": (facts.get("context") or {}).get("channel") if (facts.get("context") or {}).get("channel") in {"EMAIL", "PHONE", "WHATSAPP", "OTHER"} else None,
            "reason_codes": [x for x in facts.get("reason_codes", []) if x in REASONS],
            "confirmed_applicable_preference_categories": preference_categories,
            "has_recommended_windows": bool(facts.get("recommended_windows")), **options}
    return [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": json.dumps(data, ensure_ascii=False)}]


def default_output(options: dict) -> dict:
    return {"decision_summary": options["summaries"][0], "human_reason": list(options["reason_phrases"]),
            "suggested_opening": options["openings"][0], "caution": options["cautions"][0],
            "citation_ids": list(options["allowed_citations"])}


def _no_duplicate_keys(pairs):
    result = {}
    for k, v in pairs:
        if k in result:
            raise ValueError("duplicate key")
        result[k] = v
    return result


def validate_output(raw: str, options: dict) -> dict:
    if not isinstance(raw, str) or not raw.strip() or len(raw) > 12000:
        raise AIError("AI_BAD_OUTPUT")
    try:
        value = json.loads(raw, object_pairs_hook=_no_duplicate_keys)
        if not isinstance(value, dict) or set(value) != {"decision_summary", "human_reason", "suggested_opening", "caution", "citation_ids"}:
            raise ValueError("fields")
        if value["decision_summary"] not in options["summaries"] or value["suggested_opening"] not in options["openings"] or value["caution"] not in options["cautions"]:
            raise ValueError("unapproved prose")
        reasons, citations = value["human_reason"], value["citation_ids"]
        if not isinstance(reasons, list) or not all(isinstance(x, str) for x in reasons) or sorted(reasons) != sorted(options["reason_phrases"]):
            raise ValueError("reasons")
        if not isinstance(citations, list) or not all(isinstance(x, str) for x in citations) or len(set(citations)) != len(citations) or not set(citations) <= set(options["allowed_citations"]):
            raise ValueError("citations")
        return value
    except (ValueError, TypeError, KeyError, RecursionError) as exc:
        raise AIError("AI_BAD_OUTPUT") from exc
