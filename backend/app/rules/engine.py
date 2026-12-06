import re
from datetime import date, datetime, time, timedelta, timezone

import tzdata

from app.core.timezones import load_timezone
from app.rules import reason_codes as rc
from app.rules.repository import RuleRepository
from app.timing.timezone import to_local

WEEKDAY_NAMES = {
    "MONDAY": 1, "TUESDAY": 2, "WEDNESDAY": 3, "THURSDAY": 4,
    "FRIDAY": 5, "SATURDAY": 6, "SUNDAY": 7,
}
DEFAULT_WEEKEND = ["SATURDAY", "SUNDAY"]
WINDOW_DAYS = 14
WINDOW_LIMIT = 5

_DAILY = re.compile(r"^DAILY_(\d{2})_(\d{2})_TO_(\d{2})_(\d{2})$")
_RANGE = re.compile(r"^DATE_RANGE:(\d{4}-\d{2}-\d{2}):(\d{4}-\d{2}-\d{2})$")


def is_weekend(weekday_iso: int, weekend_days) -> bool:
    names = DEFAULT_WEEKEND if weekend_days is None else weekend_days
    return weekday_iso in {WEEKDAY_NAMES[name] for name in names if name in WEEKDAY_NAMES}


def config_is_ready(region: dict | None) -> bool:
    if not region or not (region["verified_at"] or region["is_demo"]):
        return False
    hours = region["working_hours"]
    days = region["weekend_days"]
    if not isinstance(hours, dict) or not isinstance(days, list) or any(day not in WEEKDAY_NAMES for day in days):
        return False
    try:
        return time.fromisoformat(hours["start"]) < time.fromisoformat(hours["end"])
    except (KeyError, TypeError, ValueError):
        return False


def within_business_hours(local_time: time, working_hours) -> bool:
    if not working_hours:
        return False
    start = time.fromisoformat(working_hours["start"])
    end = time.fromisoformat(working_hours["end"])
    return start <= local_time < end


def scope_matches(scope: str, local: dict, weekend: bool, business: bool | None) -> bool:
    if scope == "ALL":
        return True
    if scope == "WEEKEND":
        return weekend
    if scope == "BUSINESS_HOURS":
        return bool(business)
    daily = _DAILY.match(scope)
    if daily:
        start = time(int(daily.group(1)), int(daily.group(2)))
        end = time(int(daily.group(3)), int(daily.group(4)))
        moment = time.fromisoformat(local["time"])
        if start <= end:
            return start <= moment < end
        return moment >= start or moment < end
    window = _RANGE.match(scope)
    if window:
        return window.group(1) <= local["date"] <= window.group(2)
    return False


def _tz_evidence() -> dict:
    return {
        "evidence_type": "TIMEZONE_DATABASE",
        "source_priority": "IANA_TZDATA",
        "source_id": tzdata.__version__,
        "iana_version": tzdata.IANA_VERSION,
    }


def _tz_source() -> dict:
    return {
        "source_type": "TIMEZONE_DATABASE",
        "source_name": "IANA tzdata",
        "source_url": "https://www.iana.org/time-zones",
        "coverage_scope": "CUSTOMER",
        "tzdata_version": tzdata.__version__,
        "verified_at": None,
    }


class RuleEngine:
    def __init__(self, repository: RuleRepository):
        self.repository = repository

    def evaluate(self, customer: dict, instant: datetime, context: dict | None = None, include_windows: bool = True) -> dict:
        local = to_local(instant, customer["customer_timezone"])
        core = self._evaluate_core(customer, instant, local, context)
        if include_windows and core["status"] in {"RED", "YELLOW", "UNKNOWN"}:
            windows, reason = self._windows(customer, local, core)
        else:
            windows, reason = [], core["window_unavailable_reason"]
        reasons = core["reasons"]
        return {
            "status": core["status"],
            "data_quality": core["data_quality"],
            "missing_data": core["missing_data"],
            "reason_codes": core["reason_codes"],
            "reasons": reasons,
            "facts": {
                "working_hours": core["working_hours"],
                "is_weekend": core["is_weekend"],
                "holiday_status": core["holiday_status"],
                "holiday_names": core["holiday_names"],
                "coverage_scope": core["coverage_scope"],
                "jurisdiction": core["jurisdiction"],
            },
            "evidence": core["evidence"],
            "data_sources": core["data_sources"],
            "recommended_windows": windows,
            "window_unavailable_reason": reason,
            "explanation": core["explanation"],
        }

    def _evaluate_core(self, customer: dict, instant: datetime, local: dict, context: dict | None) -> dict:
        country = customer["country_code"]
        region_code = customer.get("region_code")
        city_code = customer.get("city_code")
        local_date = date.fromisoformat(local["date"])

        reason_codes: list[str] = []
        reasons: list[str] = []
        missing: list[str] = []
        evidence: list[dict] = [_tz_evidence()]
        data_sources: list[dict] = [_tz_source()]

        allow_demo = bool(customer.get("is_demo"))
        region = self.repository.region_config(country, region_code, city_code, allow_demo=allow_demo)
        region_ready = config_is_ready(region)
        if not region_ready:
            missing.append(rc.MISSING_REGION_CONFIG)
            reason_codes.append(rc.REGION_MAPPING_INCOMPLETE)
            reasons.append("客户所在地区缺少已核验的工作时间配置，无法判断是否处于工作时段。")
            weekend = is_weekend(local["weekday"], DEFAULT_WEEKEND)
            business = None
            working_hours = None
            coverage_scope = None
            jurisdiction = region_code or country
        else:
            working_hours = region["working_hours"]
            weekend = is_weekend(local["weekday"], region["weekend_days"])
            business = within_business_hours(time.fromisoformat(local["time"]), working_hours) if working_hours else None
            coverage_scope = region["coverage_scope"]
            jurisdiction = region["region_code"]
            evidence.append({
                "evidence_type": "REGION_CONFIG",
                "source_priority": "DEMO_SEED" if region["is_demo"] else "OFFICIAL_REGION_CONFIG",
                "is_demo": region["is_demo"],
                "source_id": region["region_code"],
                "coverage_scope": coverage_scope,
                "data_version": region["data_version"],
                "verified_at": region["verified_at"],
            })
            data_sources.append({
                "source_type": "REGION_CONFIG",
                "source_name": f"{coverage_scope} 工作时间配置",
                "source_url": region["source_url"],
                "coverage_scope": coverage_scope,
                "verified_at": region["verified_at"],
            })

        if region and region["is_demo"]:
            missing.append(rc.MISSING_DEMO_VERIFICATION)
        holiday = self.repository.holiday(country, region_code, city_code, local_date.year, allow_demo=allow_demo)
        holiday_ready = bool(holiday and holiday["is_complete"] and (holiday["verified_at"] or holiday["is_demo"]))
        records_today: list[dict] = []
        if holiday is None:
            missing.append(rc.MISSING_HOLIDAY)
            reason_codes.append(rc.HOLIDAY_DATA_MISSING)
            reasons.append(f"{local_date.year} 年 {country} 的官方节假日数据未核实。")
            holiday_status = "unknown"
            holiday_names: list[str] = []
        else:
            records_today = [record for record in holiday["records"] if record["date"] == local_date]
            official = [record for record in records_today if record["kind"] == "official" and record["is_verified"] and (holiday["verified_at"] or holiday["is_demo"])]
            holiday_names = [record["name"] for record in records_today]
            holiday_status = "holiday" if official else ("not_holiday" if holiday_ready else "unknown")
            if not holiday_ready or any(record["kind"] == "official" and not record["is_verified"] for record in records_today):
                holiday_ready = False
                if not official:
                    holiday_status = "unknown"
                missing.append(rc.MISSING_HOLIDAY)
                reason_codes.append(rc.HOLIDAY_DATA_MISSING)
                reasons.append("节假日日历未核验、覆盖不完整或当天记录未确认，不能将无命中视为无假日。")
            if holiday["is_demo"]:
                missing.append(rc.MISSING_DEMO_VERIFICATION)
            jurisdiction = holiday["jurisdiction"]
            coverage_scope = coverage_scope or holiday["coverage_scope"]
            if holiday["coverage_scope"] == "COUNTRY":
                if city_code:
                    missing.append(rc.MISSING_CITY_HOLIDAY)
                if region_code:
                    missing.append(rc.MISSING_REGION_HOLIDAY)
            evidence.append({
                "evidence_type": "HOLIDAY_CALENDAR",
                "source_priority": "DEMO_SEED" if holiday["is_demo"] else "OFFICIAL_GOVERNMENT",
                "is_demo": holiday["is_demo"],
                "is_complete": holiday["is_complete"],
                "source_id": holiday["calendar_id"],
                "calendar_year": holiday["calendar_year"],
                "jurisdiction": holiday["jurisdiction"],
                "coverage_scope": holiday["coverage_scope"],
                "version": holiday["version"],
                "data_source": holiday["data_source"],
                "verified_at": holiday["verified_at"],
            })
            data_sources.append({
                "source_type": "HOLIDAY_CALENDAR",
                "source_name": f"{holiday['jurisdiction']} {holiday['calendar_year']} 年节假日（演示数据）" if holiday["is_demo"] else f"{holiday['jurisdiction']} {holiday['calendar_year']} 年官方节假日",
                "is_demo": holiday["is_demo"],
                "version": holiday["version"],
                "source_url": holiday["source_url"],
                "coverage_scope": holiday["coverage_scope"],
                "verified_at": holiday["verified_at"],
            })

        notes = self.repository.memories(customer["customer_id"])
        applicable = [note for note in notes if scope_matches(note["note_scope"], local, weekend, business)]
        matched = [note for note in applicable if note["verified"]]
        unverified_restrictions = [note for note in applicable if not note["verified"] and note["note_outcome"] in {"DO_NOT_CONTACT", "CONFIRMED_LEAVE", "REQUIRES_RESCHEDULE"}]
        for note in matched:
            evidence.append({
                "evidence_type": "CUSTOMER_NOTE",
                "source_priority": "CUSTOMER_EXPLICIT",
                "source_id": note["note_id"],
                "note_scope": note["note_scope"],
                "note_outcome": note["note_outcome"],
                "verified_at": note["note_updated_at"],
            })
            data_sources.append({
                "source_type": "CUSTOMER_NOTE",
                "source_name": "客户明确备注",
                "source_url": None,
                "coverage_scope": "CUSTOMER",
                "verified_at": note["note_updated_at"],
            })

        official_hits = [record for record in records_today if record["kind"] == "official" and record["is_verified"] and holiday and (holiday["verified_at"] or holiday["is_demo"])]
        strong: list[str] = []
        if any(note["note_outcome"] == "DO_NOT_CONTACT" for note in matched):
            strong.append(rc.CUSTOMER_DO_NOT_CONTACT)
            reasons.append("客户明确禁止在该时段联系。")
        if any(note["note_outcome"] == "CONFIRMED_LEAVE" for note in matched):
            strong.append(rc.CUSTOMER_CONFIRMED_LEAVE)
            reasons.append("客户已确认在此期间休假。")
        if official_hits:
            strong.append(rc.OFFICIAL_PUBLIC_HOLIDAY)
            label = "演示日历中的公共假日" if holiday["is_demo"] else "已核实的官方公共假日"
            reasons.append(f"当天是{label}（{official_hits[0]['name']}）。")

        base = {
            "working_hours": working_hours,
            "is_weekend": weekend,
            "holiday_status": holiday_status,
            "holiday_names": holiday_names,
            "coverage_scope": coverage_scope,
            "jurisdiction": jurisdiction,
            "evidence": evidence,
            "data_sources": data_sources,
            "missing_data": missing,
        }

        if strong:
            return self._result(base, "RED", strong, reasons, missing, evidence, data_sources,
                                "命中客户明确禁扰、客户确认休假或已核实官方公共假日等强事实，规则判定为不建议联系。")

        if not region_ready or not holiday_ready:
            codes = reason_codes + [rc.INSUFFICIENT_EVIDENCE]
            reasons.append("关键事实不足，无法可靠裁决，按协议输出 UNKNOWN，不推断为可以联系。")
            return self._result(base, "UNKNOWN", codes, reasons, missing, evidence, data_sources,
                                "缺少已核验的工作时段或节假日事实，当前无法判断是否可以联系。")

        if unverified_restrictions:
            missing.append(rc.MISSING_NOTE_POLICY)
            reasons.append("存在尚未核实的客户禁扰、休假或改期备注，应先确认，不能直接推断可联系。")
            return self._result(base, "UNKNOWN", [rc.CUSTOMER_NOTE_MISSING, rc.INSUFFICIENT_EVIDENCE], reasons, missing, evidence, data_sources,
                                "客户限制性备注尚未核实，暂停推荐联系并请求确认。")

        bridge_hits = [record for record in records_today if record["kind"] == "bridge"]
        allows = [note for note in matched if note["note_outcome"] == "ALLOWS_CONTACT"]
        reschedule = [note for note in matched if note["note_outcome"] == "REQUIRES_RESCHEDULE"]
        unclear = [note for note in matched if note["note_outcome"] == "UNCLEAR"]
        special = weekend or business is False
        period_code = rc.LOCAL_WEEKEND if weekend else rc.OUTSIDE_BUSINESS_HOURS

        if bridge_hits:
            reasons.append(f"当天为人工标注的桥假（{bridge_hits[0]['name']}），客户尚未确认休假，按协议判为谨慎联系。")
            codes = [rc.BRIDGE_DAY_UNCONFIRMED_LEAVE] + ([period_code] if special else [])
            return self._result(base, "YELLOW", codes, reasons, missing, evidence, data_sources,
                                "当天是桥假且客户尚未确认休假，建议谨慎联系并优先选择替代窗口。")

        if reschedule:
            reasons.append("客户备注明确要求调整联系时间，不被其他允许联系备注覆盖。")
            codes = [rc.CUSTOMER_NOTE_REQUIRES_RESCHEDULE] + ([period_code] if special else [])
            return self._result(base, "YELLOW", codes, reasons, missing, evidence, data_sources,
                                "客户备注要求改期，建议谨慎联系并改用推荐的替代窗口。")

        if allows:
            reasons.append("客户备注明确允许在该时段联系，且不存在更高优先级的红色事实或改期要求。")
            codes = [rc.CUSTOMER_NOTE_ALLOWS_CONTACT] + ([period_code] if special else [])
            return self._result(base, "BLUE", codes, reasons, missing, evidence, data_sources,
                                "客户明确允许在该时段联系，规则判定为可以联系。")

        if weekend:
            missing.append(rc.MISSING_NOTE_POLICY)
            reasons.append("该时段属于客户当地周末，且缺少可核验的客户备注，无法确认客户是否工作，按协议输出 UNKNOWN。")
            reasons.append("如需确认该时段，可在客户备注中补充是否允许周末联系，补充后重新判断即可。")
            if unclear:
                reasons.append("已有客户备注含义不明确，不能推定同意联系。")
            return self._result(base, "UNKNOWN", [rc.CUSTOMER_NOTE_MISSING, rc.LOCAL_WEEKEND, rc.INSUFFICIENT_EVIDENCE], reasons, missing, evidence, data_sources,
                                "该时段属于周末，缺少明确的客户备注，按协议输出 UNKNOWN；下方已列出可用的工作日窗口供参考。")

        if business is False:
            reasons.append("该时段不在客户当地工作时间内，事实明确，规则判定为谨慎联系，建议改到客户工作时段。")
            if unclear:
                reasons.append("已有客户备注含义不明确，不能推定同意联系。")
            return self._result(base, "YELLOW", [rc.OUTSIDE_BUSINESS_HOURS], reasons, missing, evidence, data_sources,
                                "客户当地已超出工作时间，规则判定为谨慎联系，建议选择客户工作时段再联系。")

        reasons.append("该时段在客户当地工作时间内，且没有命中节假日、客户禁扰或休假等红色事实。")
        return self._result(base, "BLUE", [rc.INSIDE_BUSINESS_HOURS], reasons, missing, evidence, data_sources,
                            "客户当地处于工作时间内，且未命中任何红色事实，规则判定为可以联系。")

    @staticmethod
    def _result(base, status, codes, reasons, missing, evidence, data_sources, explanation) -> dict:
        rc.assert_registered(codes)
        return {
            **base,
            "status": status,
            "reason_codes": list(dict.fromkeys(codes)),
            "reasons": reasons,
            "missing_data": list(dict.fromkeys(missing)),
            "data_quality": "partial" if missing else "verified",
            "explanation": explanation,
            "window_unavailable_reason": None,
        }

    def _windows(self, customer: dict, local: dict, core: dict) -> tuple[list[dict], str | None]:
        if core["coverage_scope"] is None or core["holiday_status"] == "unknown":
            return [], "未来 14 天缺少可核验的地区节假日数据，无法安全推荐。"
        working_hours = core["working_hours"]
        if not working_hours:
            return [], "客户所在地的工作时间配置不完整，无法计算替代窗口。"
        zone = load_timezone(customer["customer_timezone"])
        start_time = time.fromisoformat(working_hours["start"])
        end_time = time.fromisoformat(working_hours["end"])
        weekend_days = self._weekend_names(customer)
        cursor = date.fromisoformat(local["date"]) + timedelta(days=1)
        windows: list[dict] = []
        boundaries = {start_time, end_time}
        for note in self.repository.memories(customer["customer_id"]):
            daily = _DAILY.match(note["note_scope"])
            if daily:
                for hour, minute in ((daily.group(1), daily.group(2)), (daily.group(3), daily.group(4))):
                    boundary = time(int(hour), int(minute))
                    if start_time < boundary < end_time:
                        boundaries.add(boundary)
        ordered = sorted(boundaries)
        for _ in range(WINDOW_DAYS):
            candidate_day = cursor
            cursor += timedelta(days=1)
            if is_weekend(candidate_day.isoweekday(), weekend_days):
                continue
            for segment_start, segment_end in zip(ordered, ordered[1:]):
                start_local = self._unambiguous_local(candidate_day, segment_start, zone)
                end_local = self._unambiguous_local(candidate_day, segment_end, zone)
                if start_local is None or end_local is None:
                    continue
                instant = start_local.astimezone(timezone.utc)
                end_instant = end_local.astimezone(timezone.utc)
                if end_instant <= instant:
                    continue
                inner = self._evaluate_core(customer, instant, to_local(instant, customer["customer_timezone"]), None)
                last = end_instant - timedelta(microseconds=1)
                end_result = self._evaluate_core(customer, last, to_local(last, customer["customer_timezone"]), None)
                if inner["status"] != "BLUE" or end_result["status"] != "BLUE":
                    continue
                windows.append({
                    "start_at": instant.isoformat(),
                    "end_at": end_instant.isoformat(),
                    "customer_local_start": start_local.isoformat(),
                    "customer_local_end": end_local.isoformat(),
                    "status": "BLUE",
                    "data_quality": inner["data_quality"],
                    "reason_codes": inner["reason_codes"],
                    "evidence": inner["evidence"],
                })
                if len(windows) >= WINDOW_LIMIT:
                    break
            if len(windows) >= WINDOW_LIMIT:
                break
        if not windows:
            return [], "未来 14 天内没有同时满足客户备注与官方节假日约束的工作时段。"
        return windows, None

    @staticmethod
    def _unambiguous_local(day: date, clock: time, zone) -> datetime | None:
        wall = datetime.combine(day, clock)
        candidates = {}
        for fold in (0, 1):
            local = wall.replace(tzinfo=zone, fold=fold)
            utc = local.astimezone(timezone.utc)
            if utc.astimezone(zone).replace(tzinfo=None) == wall:
                candidates[utc] = local
        return next(iter(candidates.values())) if len(candidates) == 1 else None

    def _weekend_names(self, customer: dict) -> list[str]:
        region = self.repository.region_config(customer["country_code"], customer.get("region_code"), customer.get("city_code"), allow_demo=bool(customer.get("is_demo")))
        return region["weekend_days"] if region and region["weekend_days"] is not None else DEFAULT_WEEKEND
