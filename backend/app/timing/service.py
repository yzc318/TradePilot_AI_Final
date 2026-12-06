from datetime import datetime
from uuid import uuid4

import tzdata

from app.core.errors import TimeInputError
from app.core.responses import utc_now
from app.customers.service import CustomerService
from app.rules.engine import RuleEngine
from app.rules.reason_codes import RULE_VERSION
from app.timing.repository import HistoryRepository
from app.timing.schemas import TimeCheckRequest, TimeCheckResult
from app.timing.timezone import to_local


def _facts(local: dict, evaluation: dict) -> dict:
    return {
        "working_hours": evaluation["working_hours"],
        "is_weekend": evaluation["is_weekend"],
        "holiday_status": evaluation["holiday_status"],
        "holiday_names": evaluation["holiday_names"],
        "coverage_scope": evaluation["coverage_scope"],
        "jurisdiction": evaluation["jurisdiction"],
        "time_data_source": "tzdata",
        "tzdata_version": tzdata.__version__,
        "iana_version": tzdata.IANA_VERSION,
        "local_weekday_iso": local["weekday"],
        "local_date": local["date"],
        "local_time": local["time"],
        "utc_offset_minutes": local["utc_offset_minutes"],
        "utc_offset_seconds": local["utc_offset_seconds"],
        "local_time_fold": local["fold"],
        "tz_abbreviation": local["tz_abbreviation"],
        "is_daylight_saving": local["is_daylight_saving"],
        "utc_datetime": local["utc_datetime"].replace("+00:00", "Z"),
    }


class TimingService:
    def __init__(self, customers: CustomerService, history: HistoryRepository, rules: RuleEngine):
        self.customers = customers
        self.history = history
        self.rules = rules

    def check(self, body: TimeCheckRequest, *, commit: bool = True) -> dict:
        customer = self.customers.get(body.customer_id)
        if body.customer_timezone != customer["customer_timezone"]:
            raise TimeInputError("TIMEZONE_CONFLICT", "请求时区与已保存客户时区不一致，请刷新客户资料", "customer_timezone")
        try:
            local = to_local(body.scheduled_at, customer["customer_timezone"])
            china = to_local(body.scheduled_at, "Asia/Shanghai")
        except (OverflowError, ValueError) as exc:
            raise TimeInputError("INVALID_DATETIME", "时间超出可换算范围", "scheduled_at") from exc
        context = body.context.model_dump() if body.context else None
        evaluation = self.rules.evaluate(customer, body.scheduled_at, context)
        if body.deadline_at is not None and evaluation["recommended_windows"]:
            windows = []
            for window in evaluation["recommended_windows"]:
                if datetime.fromisoformat(window["start_at"]) >= body.deadline_at:
                    continue
                if datetime.fromisoformat(window["end_at"]) > body.deadline_at:
                    window = window | {"end_at": body.deadline_at.isoformat(), "customer_local_end": to_local(body.deadline_at, customer["customer_timezone"])["datetime"]}
                windows.append(window)
            evaluation["recommended_windows"] = windows
            if not windows:
                evaluation["window_unavailable_reason"] = "截止时间前没有可安全推荐的联系窗口。"
        result = {
            "check_id": f"chk_{uuid4().hex}",
            "customer_id": customer["customer_id"],
            "scheduled_at": body.scheduled_at.isoformat(),
            "customer_timezone": customer["customer_timezone"],
            "source_timezone": body.source_timezone,
            "deadline_at": body.deadline_at.isoformat() if body.deadline_at else None,
            "context": context,
            "status": evaluation["status"],
            "reason_codes": evaluation["reason_codes"],
            "reasons": evaluation["reasons"],
            "data_quality": evaluation["data_quality"],
            "missing_data": evaluation["missing_data"],
            "customer_local_datetime": local["datetime"],
            "china_local_datetime": china["datetime"],
            "country_code": customer["country_code"],
            "region_code": customer["region_code"],
            "city_code": customer["city_code"],
            "tzdata_version": tzdata.__version__,
            "facts": _facts(local, evaluation["facts"]),
            "evidence": evaluation["evidence"],
            "data_sources": evaluation["data_sources"],
            "recommended_windows": evaluation["recommended_windows"],
            "window_unavailable_reason": evaluation["window_unavailable_reason"],
            "advice": None,
            "explanation": evaluation["explanation"],
            "rule_version": RULE_VERSION,
            "business_spec_version": "1.2",
            "evaluated_at": utc_now(),
            "engine_ready": True,
            "evaluation_stage": "FULL_RULES",
            "is_demo": customer["is_demo"],
            "degradation": {"is_degraded": False, "services_unavailable": []},
        }
        validated = TimeCheckResult.model_validate(result).model_dump()
        self.history.append(customer, body.model_dump(mode="json"), validated, commit=commit)
        return validated

    def history_page(self, customer_id: str, page: int, page_size: int) -> dict:
        self.customers.get(customer_id)
        return self.history.list_for_customer(customer_id, page, page_size)
