from datetime import datetime, timezone

import tzdata

from app.core.errors import TimeInputError
from app.core.timezones import load_timezone
from app.timing.schemas import TimeConvertRequest
from app.timing.timezone import to_local


def _offset_text(moment: datetime) -> str:
    seconds = int(moment.utcoffset().total_seconds())
    if seconds % 60:
        raise TimeInputError("INVALID_DATETIME", "来源时区在该历史时刻的偏移精度无法由±HH:MM表示", "local_datetime")
    sign = "+" if seconds >= 0 else "-"
    minutes = abs(seconds) // 60
    return f"{sign}{minutes // 60:02d}:{minutes % 60:02d}"


def resolve_wall_time(body: TimeConvertRequest) -> datetime:
    wall = datetime.fromisoformat(body.local_datetime)
    zone = load_timezone(body.source_timezone)
    candidates = {}
    try:
        for fold in (0, 1):
            local = wall.replace(tzinfo=zone, fold=fold)
            instant = local.astimezone(timezone.utc)
            round_trip = instant.astimezone(zone)
            if round_trip.replace(tzinfo=None) == wall:
                candidates[instant] = round_trip
    except (OverflowError, ValueError) as exc:
        raise TimeInputError("INVALID_DATETIME", "时间超出可换算范围", "local_datetime") from exc
    if not candidates:
        raise TimeInputError("DST_NONEXISTENT_TIME", "来源时区的这个墙上时间不存在，请修改时间，不会自动跳时", "local_datetime")
    ordered = [local for _, local in sorted(candidates.items())]
    offsets = [_offset_text(local) for local in ordered]
    if len(ordered) > 1 and body.selected_utc_offset is None:
        choices = [{"selected_utc_offset": offset, "scheduled_at": local.isoformat(), "utc_datetime": local.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")} for offset, local in zip(offsets, ordered)]
        raise TimeInputError("DST_AMBIGUOUS_TIME", "墙上时间出现两次，请选择一个有效UTC偏移", "selected_utc_offset", candidate_offsets=offsets, candidates=choices)
    if body.selected_utc_offset is not None:
        if body.selected_utc_offset not in offsets:
            raise TimeInputError("OFFSET_MISMATCH", "所选偏移不适用于这个墙上时间", "selected_utc_offset", candidate_offsets=offsets)
        return ordered[offsets.index(body.selected_utc_offset)]
    return ordered[0]


def convert_time(body: TimeConvertRequest) -> dict:
    source = resolve_wall_time(body)
    try:
        customer = to_local(source, body.customer_timezone)
        china = to_local(source, "Asia/Shanghai")
        customer_date = datetime.fromisoformat(customer["datetime"]).date()
    except (OverflowError, ValueError) as exc:
        raise TimeInputError("INVALID_DATETIME", "时间超出可换算范围", "local_datetime") from exc
    return {
        "scheduled_at": source.isoformat(),
        "source_timezone": body.source_timezone,
        "customer_timezone": body.customer_timezone,
        "customer_local_datetime": customer["datetime"],
        "china_local_datetime": china["datetime"],
        "utc_datetime": source.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
        "day_offset": (customer_date - source.date()).days,
        "tzdata_version": tzdata.__version__,
        "iana_version": tzdata.IANA_VERSION,
        "source_weekday_iso": source.isoweekday(),
        "customer_weekday_iso": customer["weekday"],
        "china_weekday_iso": china["weekday"],
        "source_utc_offset_seconds": int(source.utcoffset().total_seconds()),
        "customer_utc_offset_seconds": customer["utc_offset_seconds"],
        "customer_is_daylight_saving": customer["is_daylight_saving"],
        "customer_local_time_fold": customer["fold"],
    }
