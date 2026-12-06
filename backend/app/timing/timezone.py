from datetime import datetime, timezone

from app.core.timezones import load_timezone


def to_local(moment: datetime, customer_timezone: str) -> dict:
    if not isinstance(moment, datetime) or moment.tzinfo is None or moment.utcoffset() is None:
        raise ValueError("时间必须带明确 UTC 偏移，不能使用未指定时区的时间")
    zone = load_timezone(customer_timezone)
    try:
        utc = moment.astimezone(timezone.utc)
        local = utc.astimezone(zone)
    except (OverflowError, ValueError) as exc:
        raise ValueError("时间超出可换算范围，请调整发送时间") from exc
    offset_seconds = int(local.utcoffset().total_seconds())
    return {
        "datetime": local.isoformat(),
        "date": local.date().isoformat(),
        "time": local.time().isoformat(),
        "weekday": local.isoweekday(),
        "utc_offset_minutes": offset_seconds / 60,
        "utc_offset_seconds": offset_seconds,
        "tz_abbreviation": local.tzname(),
        "is_daylight_saving": local.dst().total_seconds() != 0,
        "fold": local.fold,
        "utc_datetime": utc.isoformat(),
    }
