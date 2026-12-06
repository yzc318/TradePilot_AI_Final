"""Produce trusted display payload; LLM is optional and strictly subordinate."""
import json
import re
from typing import Callable, Optional
from .contracts import validate_rule_result, RuleResult
from .templates import build_template
from .model import call_model, ModelError

class ModelOutputError(ValueError):
    pass

# Defense-in-depth only. Semantic correctness is NOT guaranteed by regex;
# business conclusions/reasons are never taken from model output.
# V2 deliberately forbids ALL time claims in free-form intro.
# Raw backend time facts are rendered unchanged in the separate time_facts object.
UNSAFE_TIME_V2 = re.compile(
    r"(?i)(?:\d|[零一二三四五六七八九十百两〇]+(?:点|时|月|日|号|分|秒)|"
    r"UTC|GMT|DST|PST|PDT|EST|EDT|CST|CDT|CET|CEST|JST|"
    r"时区|偏移|夏令时|冬令时|标准时|当地时间|本地时间|北京时间|"
    r"昨天|今天|明天|后天|前天|下周|上周|星期|周[一二三四五六日天]|"
    r"凌晨|清晨|早上|上午|中午|下午|傍晚|晚上|深夜|"
    r"纽约|洛杉矶|东京|柏林|伦敦|悉尼|节假日|法定假日)"
)

UNSAFE = re.compile(
    r"(?i)(https?://|www\.|"
    r"\d{1,4}[:/\-年月日点时分%]|UTC|GMT|"
    r"凌晨|上午|下午|晚上|假日|节假日|放假|"
    r"客户已经|客户一定|保证成功|完全核实|"
    r"现在(?:可以|直接|立即)(?:发送|联系)|"
    r"立即(?:发送|联系)|可以直接(?:发送|联系))"
)

def validate_model_json(raw: str, rule: RuleResult) -> str:
    if not isinstance(raw, str) or not raw.strip() or len(raw) > 1600:
        raise ModelOutputError("AI 输出为空或长度不合法")
    try:
        data = json.loads(raw)
    except (ValueError, TypeError) as err:
        raise ModelOutputError("AI 输出不是 JSON") from err
    if not isinstance(data, dict) or set(data) != {"status", "data_quality", "intro"}:
        raise ModelOutputError("AI 输出字段缺失或多出字段")
    if data["status"] != rule.status or data["data_quality"] != rule.data_quality:
        raise ModelOutputError("AI 尝试变更规则状态或数据质量")
    intro = data["intro"]
    if not isinstance(intro, str) or not (4 <= len(intro.strip()) <= 80):
        raise ModelOutputError("AI intro 长度不合格")
    if UNSAFE.search(intro) or UNSAFE_TIME_V2.search(intro):
        raise ModelOutputError("AI intro 中存在不可核实或越权内容")
    forbidden = ("可以联系", "可联系", "适合联系", "建议发送", "可以发送",
                 "可发送", "适合发送", "尽快发送")
    if rule.status in ("RED", "UNKNOWN", "YELLOW") and any(s in intro for s in forbidden):
        raise ModelOutputError("AI intro 与禁止发送条件矛盾")
    if rule.data_quality != "verified" and any(s in intro for s in ("已核实", "全部验证", "全部通过", "证据完整")):
        raise ModelOutputError("AI intro 与数据质量矛盾")
    return intro.strip()

def explain(rule_payload: dict, model_callable: Optional[Callable] = None) -> dict:
    rule = validate_rule_result(rule_payload)  # reject invalid upstream input
    response = build_template(rule)             # immutable authoritative layer
    try:
        raw = call_model(rule) if model_callable is None else model_callable(rule)
        response["ai_narrative"] = validate_model_json(raw, rule)
        response["generator"] = "model"
    except ModelError as exc:
        response["fallback_code"] = exc.code
    except (ModelOutputError, TypeError, ValueError):
        response["fallback_code"] = "AI_BAD_OUTPUT"
    except Exception:
        # Do not expose tokens, response bodies or customer data in errors.
        response["fallback_code"] = "AI_UNAVAILABLE"
    return response
