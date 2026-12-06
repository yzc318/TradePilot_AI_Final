"""Versioned local snapshots of country-level public calendars."""
from datetime import date
from functools import lru_cache

CHECKED_ON = date(2026, 12, 3)
YEARS = (2026, 2027)

MARKETS = {
    "DE": {"name": "德国", "timezone": "Europe/Berlin", "authority": "德国联邦银行",
           "scope": "全国公共假日及德国联邦银行额外休业日",
           "risk": "各州另有公共假日。银行休业日和客户公司的营业安排需要分别核对。",
           "tip": "约时间前先确认客户所在联邦州，并在邮件中写明双方时区。"},
    "US": {"name": "美国", "timezone": "America/New_York", "authority": "美国人事管理局（OPM）",
           "scope": "OPM 联邦雇员休假日历，含适用的补休日期",
           "risk": "联邦雇员休假表无法推断各州或企业是否营业。美国日历预览使用纽约时区。",
           "tip": "约会议时写明客户城市和当地时间，确认客户是否按联邦日历休假。"},
    "JP": {"name": "日本", "timezone": "Asia/Tokyo", "authority": "日本内阁府",
           "scope": "国民祝日及依祝日法安排的休日",
           "risk": "企业可能另有年末或其他休业安排。发货和收货时间以双方核实的安排为准。",
           "tip": "连续假期前，把问题和截止时间一次写清，并请客户确认复工后的回复安排。"},
}
SOURCES = {
    ("DE", 2026): "https://www.bundesbank.de/resource/blob/749314/edbf269e7e236ff9dcf3e95dab122a0b/472B63F073F071307366337C94F8C870/feiertage-in-deutschland-1-data.pdf",
    ("DE", 2027): "https://www.bundesbank.de/resource/blob/764518/3629a4cd43381209f860d4e5a190fede/472B63F073F071307366337C94F8C870/feiertage-in-deutschland-1-data.pdf",
    **{("US", year): f"https://www.opm.gov/policy-data-oversight/pay-leave/federal-holidays/#{year}" for year in YEARS},
    **{("JP", year): "https://www8.cao.go.jp/chosei/shukujitsu/gaiyou.html" for year in YEARS},
}

# Ordered arrays for dates that move between the two published years.
GERMAN = (
    ("元旦", "01-01", "01-01"), ("耶稣受难日", "04-03", "03-26"),
    ("复活节星期一", "04-06", "03-29"), ("劳动节", "05-01", "05-01"),
    ("耶稣升天节", "05-14", "05-06"), ("圣灵降临节星期一", "05-25", "05-17"),
    ("德国统一日", "10-03", "10-03"), ("圣诞节", "12-25", "12-25"), ("圣诞节次日", "12-26", "12-26"),
)
FEDERAL = (
    ("元旦", "01-01", "01-01"), ("马丁·路德·金纪念日", "01-19", "01-18"),
    ("华盛顿诞辰纪念日", "02-16", "02-15"), ("阵亡将士纪念日", "05-25", "05-31"),
    ("六月节", "06-19", "06-18"), ("独立日", "07-03", "07-05"), ("劳动节", "09-07", "09-06"),
    ("哥伦布日", "10-12", "10-11"), ("退伍军人节", "11-11", "11-11"),
    ("感恩节", "11-26", "11-25"), ("圣诞节", "12-25", "12-24"),
)
US_OBSERVED = {2026: {"07-03": "07-04"}, 2027: {"06-18": "06-19", "07-05": "07-04", "12-24": "12-25"}}
JAPANESE = (
    ("元旦", "01-01", "01-01"), ("成人日", "01-12", "01-11"), ("建国纪念日", "02-11", "02-11"),
    ("天皇诞辰", "02-23", "02-23"), ("春分日", "03-20", "03-21"), ("昭和日", "04-29", "04-29"),
    ("宪法纪念日", "05-03", "05-03"), ("绿之日", "05-04", "05-04"), ("儿童节", "05-05", "05-05"),
    ("海之日", "07-20", "07-19"), ("山之日", "08-11", "08-11"), ("敬老日", "09-21", "09-20"),
    ("秋分日", "09-23", "09-23"), ("体育日", "10-12", "10-11"), ("文化日", "11-03", "11-03"),
    ("勤劳感谢日", "11-23", "11-23"),
)
TABLES = {"DE": GERMAN, "US": FEDERAL, "JP": JAPANESE}


@lru_cache(maxsize=len(MARKETS) * len(YEARS))
def holidays(country: str, year: int) -> tuple[dict, ...]:
    def full_date(day):
        return date.fromisoformat(f"{year}-{day}")

    rows = []
    for name, *dates in TABLES[country]:
        day = dates[YEARS.index(year)]
        ordinary = US_OBSERVED[year].get(day) if country == "US" else None
        rows.append({"date": full_date(day), "name": name,
                     "kind": "observed" if ordinary else "holiday",
                     "nominal_date": full_date(ordinary) if ordinary else None})
    if country == "DE":
        rows.extend({"date": full_date(day), "name": name, "kind": "bank_closure", "nominal_date": None}
                    for day, name in (("12-24", "平安夜"), ("12-31", "除夕")))
    if country == "JP":
        extra = (("05-06", "宪法纪念日补休", "observed", "05-03"), ("09-22", "国民休日", "public_day", None)) if year == 2026 else (
            ("03-22", "春分日补休", "observed", "03-21"),)
        rows.extend({"date": full_date(day), "name": name, "kind": kind,
                     "nominal_date": full_date(ordinary) if ordinary else None}
                    for day, name, kind, ordinary in extra)
    return tuple(sorted(rows, key=lambda item: item["date"]))
