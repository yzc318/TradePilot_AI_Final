"""Day4: trusted backend snapshot -> model facts -> safe advice response.

Never query a customer/holiday source here. The passed loader MUST be a server-side
function enforcing ownership/authorization and returning immutable saved rule output.
Neither this bridge nor the language model adjudicates a contact status.
"""
from __future__ import annotations
from copy import deepcopy
from datetime import datetime
from typing import Callable, Any
from .contracts import ContractError, validate_rule_result
from .model import call_model, ModelError
from .prompt import messages_for_machine
from .service import explain
from .zhihu import search_experience

ALLOWED_STATUSES = {"RED", "YELLOW", "BLUE", "UNKNOWN"}
KNOWN_MACHINE_META = (
    "check_id", "customer_id", "status", "data_quality", "reason_codes", "reasons",
    "missing_data", "evidence", "data_sources", "recommended_windows",
    "window_unavailable_reason", "scheduled_at", "customer_local_datetime",
    "customer_timezone", "china_local_datetime", "source_timezone", "tzdata_version",
    "rule_version", "evaluated_at", "country_code", "region_code", "city_code",
    "degradation", "working_hours", "customer_notes",
)


def _text(value: Any, key: str, maxlen: int = 255, required: bool = False):
    if value is None:
        if required: raise ContractError(f"{key}: 缺少必要值")
        return None
    if not isinstance(value, str) or not value.strip() or len(value) > maxlen:
        raise ContractError(f"{key}: 必须是有长度限制的非空字符串")
    return value


def _array(value: Any, key: str, maxlen: int = 50):
    if not isinstance(value, list) or len(value) > maxlen:
        raise ContractError(f"{key}: 必须是长度不超过 {maxlen} 的数组")
    return value


def _aware(value: Any, key: str):
    if value is None: return None
    _text(value, key, 80)
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if dt.utcoffset() is None: raise ValueError("missing offset")
    except ValueError as e:
        raise ContractError(f"{key}: 必须为带 UTC offset 的 ISO8601 时间") from e
    return value


def extract_snapshot(response: dict) -> dict:
    """Accept either API envelope or already-loaded stored snapshot."""
    if not isinstance(response, dict):
        raise ContractError("time-check 快照应为 JSON 对象")
    if "success" in response:
        if response.get("success") is not True or not isinstance(response.get("data"), dict):
            raise ContractError("time-check 未成功，不能生成 AI 建议")
        response = response["data"]
    return deepcopy(response)


def prepare_machine_snapshot(response: dict) -> tuple[dict, dict]:
    """Normalize only structural keys; never convert time or derive status.

    Returns (original_snapshot, old-AI-input-shape). Full structured evidence stays
    in original snapshot; limited derived labels are used only as language data.
    """
    src = extract_snapshot(response)
    for k in ("check_id", "customer_id"):
        _text(src.get(k), k, 96, required=True)
    _text(src.get("rule_version"), "rule_version", 64, required=True)
    if src.get("status") not in ALLOWED_STATUSES:
        raise ContractError("status: 非法枚举")
    if src.get("data_quality") not in {"verified", "partial", "unknown"}:
        raise ContractError("data_quality: 非法枚举")
    reasons = _array(src.get("reasons"), "reasons", 12)
    if not reasons or any(not isinstance(x,str) or not x.strip() or len(x)>240 for x in reasons):
        raise ContractError("reasons: 需要 1–12 条明确的后端事实说明")
    codes = _array(src.get("reason_codes",[]), "reason_codes", 12)
    missing = _array(src.get("missing_data",[]), "missing_data", 50)
    for key, items in (("reason_codes",codes),("missing_data",missing)):
        if any(not isinstance(x,str) or not x or len(x)>80 for x in items):
            raise ContractError(f"{key}: 无效机器代码")
    raw_evidence = _array(src.get("evidence",[]), "evidence", 30)
    raw_sources = _array(src.get("data_sources",[]), "data_sources", 30)
    windows = _array(src.get("recommended_windows",[]), "recommended_windows", 30)
    if any(not isinstance(item,dict) for item in raw_evidence + raw_sources + windows):
        raise ContractError("evidence / data_sources / recommended_windows 必须是对象数组")
    if src["status"] in ("RED","YELLOW") and not windows:
        _text(src.get("window_unavailable_reason"), "window_unavailable_reason", 300, required=True)
    elif src.get("window_unavailable_reason") is not None:
        _text(src["window_unavailable_reason"], "window_unavailable_reason", 300)
    for key in ("scheduled_at", "customer_local_datetime", "china_local_datetime", "evaluated_at"):
        _aware(src.get(key), key)
    # A machine result must have these facts populated if it asserts a customer time.
    if src.get("customer_local_datetime") and not src.get("customer_timezone"):
        raise ContractError("customer_timezone: 有客户时间则必须明确 IANA 时区")

    slim_evidence = []
    for row in raw_evidence[:12]:
        # Contract V1.0 evidence was {code/detail/source}; V1.1 evidence is richer.
        # Pull only source-provided labels; do not mark verified unless explicitly confirmed.
        code = row.get("code") or row.get("rule_code") or row.get("evidence_type")
        detail = row.get("detail") or row.get("source_name") or row.get("evidence_type")
        source = row.get("source") or row.get("source_type")
        if not all(isinstance(x,str) and x.strip() for x in (code,detail,source)):
            raise ContractError("evidence: 必须有 code/detail/source 或 V1.1 来源三元组")
        verification = row.get("verified")
        if verification is None:
            verification = row.get("verification_status") == "CONFIRMED"
        if not isinstance(verification,bool):
            raise ContractError("evidence.verified 非法")
        slim_evidence.append({"code":code[:240],"detail":detail[:240],
                              "source":source[:240],"verified":verification})
    slim = {
        "status":src["status"], "data_quality":src["data_quality"],
        "reasons":list(reasons), "reason_codes":list(codes), "evidence":slim_evidence,
        "checked_at":src.get("evaluated_at"),
        "local_datetime":src.get("customer_local_datetime"),
        "timezone":src.get("customer_timezone"),
        "rule_version":src.get("rule_version"),
        "source_datetime":src.get("scheduled_at"),
        "source_timezone":src.get("source_timezone"),
    }
    # Keep explicit additional backend time facts, but don't guess absent values.
    for key in ("utc_datetime","utc_offset","requested_local_datetime","time_resolution",
                "dst_state","dst_fold","crosses_date","rule_effective_at",
                "rule_expires_at","rule_time_state"):
        if key in src:
            slim[key] = deepcopy(src[key])
    validate_rule_result(slim)
    return src, slim


def _machine_prompt_data(src:dict, slim:dict) -> dict:
    """Only codes and controlled, source-provided evidence; never raw customer notes.

    AI does NOT receive arbitrary 'customer_notes' or third-party Zhihu prose.
    """
    return {
        "check_id":src["check_id"],
        "status":src["status"],
        "data_quality":src["data_quality"],
        "reason_codes":list(src.get("reason_codes",[])),
        "missing_data":list(src.get("missing_data",[])),
        "evidence":[{"code": row["code"],"source": row["source"],"verified": row["verified"]}
                    for row in slim.get("evidence",[])],
        "time_facts":{k:slim.get(k) for k in (
            "checked_at","local_datetime","timezone","utc_datetime","utc_offset",
            "source_datetime","source_timezone","requested_local_datetime","time_resolution",
            "dst_state","dst_fold","crosses_date","rule_effective_at",
            "rule_expires_at","rule_time_state")},
        "holiday_and_preference_facts": "Only rule-engine-verified codes are authoritative; do not infer from missing evidence.",
    }


def generate_from_snapshot(check_id: str, snapshot_loader: Callable[[str],dict],
                           model_callable: Callable | None = None,
                           zhihu_query: str | None = None,
                           zhihu_callable: Callable | None = None) -> dict:
    """For authorized BACKEND use only. Never call from Vue with an arbitrary rule JSON.

    `snapshot_loader` must lookup ownership-authorized frozen result by check_id.
    Failure to find snapshot must raise (fail closed, not fabricate UNKNOWN).
    """
    _text(check_id,"check_id",96,required=True)
    if not callable(snapshot_loader): raise ContractError("snapshot_loader 必须由可信后端提供")
    source, slim = prepare_machine_snapshot(snapshot_loader(check_id))
    if source["check_id"] != check_id: raise ContractError("check_id 与快照不一致")
    prompt_data = _machine_prompt_data(source,slim)
    def provider(rule):
        if model_callable is not None:
            return model_callable(rule)
        return call_model(rule, messages=messages_for_machine(rule,prompt_data))
    out = explain(slim, model_callable=provider)
    from_model = out["generator"] == "model"
    experience = {"state":"skipped","items":[],"code":None,
                  "notice":"知乎经验未启用，不能影响规则结论。"}
    if zhihu_query is not None:
        if not isinstance(zhihu_query,str) or not zhihu_query.strip() or len(zhihu_query)>160:
            raise ContractError("zhihu_query 必须是 1–160 字符")
        try:
            zhihu_result = (zhihu_callable or search_experience)(zhihu_query)
            if not isinstance(zhihu_result,dict): raise ValueError("bad response")
            experience = zhihu_result
        except Exception:
            experience = {"state":"unavailable","items":[],"code":"ZHIHU_UNAVAILABLE",
                          "notice":"知乎暂不可用，规则判断仍可正常使用。"}
    # Copy facts from original snapshot. This code NEVER re-evaluates holidays,
    # working hours, customer prohibitions, statuses or recommended windows.
    degraded = (not from_model) or experience.get("state") == "unavailable"
    unavailable = []
    if not from_model: unavailable.append("AI_SERVICE")
    if experience.get("state") == "unavailable": unavailable.append("ZHIHU_SERVICE")
    return {
        "check_id":source["check_id"],"customer_id":source["customer_id"],
        "status":source["status"],"data_quality":source["data_quality"],
        "reason_codes":deepcopy(source.get("reason_codes",[])),
        "reasons":deepcopy(source["reasons"]),
        "missing_data":deepcopy(source.get("missing_data",[])),
        "evidence":deepcopy(source.get("evidence",[])),
        "data_sources":deepcopy(source.get("data_sources",[])),
        "recommended_windows":deepcopy(source.get("recommended_windows",[])),
        "window_unavailable_reason":source.get("window_unavailable_reason"),
        "time_facts":deepcopy(out["time_facts"]),
        "tzdata_version":source.get("tzdata_version"),
        "rule_version":source.get("rule_version"),
        "explanation":out["summary"],"recommendation":out["recommendation"],
        "reason_texts":list(out["reason_texts"]),
        "ai_narrative":out["ai_narrative"],"warnings":list(out["warnings"]),
        "opening_message":None, # do not auto-compose customer outreach in this phase
        "generation_source":"MODEL" if from_model else "TEMPLATE",
        "fallback_code":out["fallback_code"],
        "degradation":{"is_degraded":degraded,"services_unavailable":unavailable},
        "experience":experience,
    }
