"""演示用官方数据与客户备注种子。

节假日参考各国官方公开页面，工作时间是演示约定而非法定标准。
数据统一标记 data_source="demo_seed"，仅 is_demo=true 的客户可使用，质量为 partial。
"""

DEMO_SOURCE = "demo_seed"

REGION_CONFIGS = [
    {
        "region_code": "US-NY", "country_code": "US", "timezone": "America/New_York",
        "working_hours": {"start": "09:00", "end": "17:00"},
        "weekend_days": ["SATURDAY", "SUNDAY"],
        "source_url": "https://www.opm.gov/policy-data-oversight/pay-leave/federal-holidays/",
        "data_version": "demo-2026", "coverage": {"scope": "REGION"},
    },
    {
        "region_code": "US", "country_code": "US", "timezone": "America/New_York",
        "working_hours": {"start": "09:00", "end": "17:00"},
        "weekend_days": ["SATURDAY", "SUNDAY"],
        "source_url": "https://www.opm.gov/policy-data-oversight/pay-leave/federal-holidays/",
        "data_version": "demo-2026", "coverage": {"scope": "COUNTRY"},
    },
    {
        "region_code": "DE-BE", "country_code": "DE", "timezone": "Europe/Berlin",
        "working_hours": {"start": "09:00", "end": "17:00"},
        "weekend_days": ["SATURDAY", "SUNDAY"],
        "source_url": "https://www.berlin.de/sen/inneres/buerger-und-staat/feiertage/",
        "data_version": "demo-2026", "coverage": {"scope": "REGION"},
    },
    {
        "region_code": "DE", "country_code": "DE", "timezone": "Europe/Berlin",
        "working_hours": {"start": "09:00", "end": "17:00"},
        "weekend_days": ["SATURDAY", "SUNDAY"],
        "source_url": "https://www.berlin.de/sen/inneres/buerger-und-staat/feiertage/",
        "data_version": "demo-2026", "coverage": {"scope": "COUNTRY"},
    },
    {
        "region_code": "JP-13", "country_code": "JP", "timezone": "Asia/Tokyo",
        "working_hours": {"start": "09:00", "end": "18:00"},
        "weekend_days": ["SATURDAY", "SUNDAY"],
        "source_url": "https://www8.cao.go.jp/chosei/shukujitsu/gaiyou.html",
        "data_version": "demo-2026", "coverage": {"scope": "REGION"},
    },
    {
        "region_code": "JP", "country_code": "JP", "timezone": "Asia/Tokyo",
        "working_hours": {"start": "09:00", "end": "18:00"},
        "weekend_days": ["SATURDAY", "SUNDAY"],
        "source_url": "https://www8.cao.go.jp/chosei/shukujitsu/gaiyou.html",
        "data_version": "demo-2026", "coverage": {"scope": "COUNTRY"},
    },
]

US_2026 = [
    ("2026-01-01", "New Year's Day"), ("2026-01-19", "Martin Luther King Jr. Day"),
    ("2026-02-16", "Washington's Birthday"), ("2026-05-25", "Memorial Day"),
    ("2026-06-19", "Juneteenth"), ("2026-07-03", "Independence Day (observed)"),
    ("2026-09-07", "Labor Day"), ("2026-10-12", "Columbus Day"),
    ("2026-11-11", "Veterans Day"), ("2026-11-26", "Thanksgiving Day"),
    ("2026-12-25", "Christmas Day"),
]
US_2027 = [
    ("2027-01-01", "New Year's Day"), ("2027-01-18", "Martin Luther King Jr. Day"),
    ("2027-02-15", "Washington's Birthday"), ("2027-05-31", "Memorial Day"),
    ("2027-06-18", "Juneteenth (observed)"), ("2027-07-05", "Independence Day (observed)"),
    ("2027-09-06", "Labor Day"), ("2027-10-11", "Columbus Day"),
    ("2027-11-11", "Veterans Day"), ("2027-11-25", "Thanksgiving Day"),
    ("2027-12-24", "Christmas Day (observed)"), ("2027-12-31", "New Year's Day (observed)"),
]
DE_2026 = [
    ("2026-01-01", "Neujahr"), ("2026-04-03", "Karfreitag"), ("2026-04-06", "Ostermontag"),
    ("2026-05-01", "Tag der Arbeit"), ("2026-05-14", "Christi Himmelfahrt"),
    ("2026-05-25", "Pfingstmontag"), ("2026-10-03", "Tag der Deutschen Einheit"),
    ("2026-12-25", "1. Weihnachtstag"), ("2026-12-26", "2. Weihnachtstag"),
]
DE_2027 = [
    ("2027-01-01", "Neujahr"), ("2027-03-26", "Karfreitag"), ("2027-03-29", "Ostermontag"),
    ("2027-05-01", "Tag der Arbeit"), ("2027-05-06", "Christi Himmelfahrt"),
    ("2027-05-17", "Pfingstmontag"), ("2027-10-03", "Tag der Deutschen Einheit"),
    ("2027-12-25", "1. Weihnachtstag"), ("2027-12-26", "2. Weihnachtstag"),
]
DE_BE_2026 = [("2026-03-08", "Internationaler Frauentag")]
DE_BE_2027 = [("2027-03-08", "Internationaler Frauentag")]
JP_2026 = [
    ("2026-01-01", "元日"), ("2026-01-12", "成人の日"), ("2026-02-11", "建国記念の日"),
    ("2026-02-23", "天皇誕生日"), ("2026-03-20", "春分の日"), ("2026-04-29", "昭和の日"),
    ("2026-05-03", "憲法記念日"), ("2026-05-04", "みどりの日"), ("2026-05-05", "こどもの日"),
    ("2026-05-06", "振替休日"), ("2026-07-20", "海の日"), ("2026-08-11", "山の日"),
    ("2026-09-21", "敬老の日"), ("2026-09-22", "国民の休日"), ("2026-09-23", "秋分の日"),
    ("2026-10-12", "スポーツの日"), ("2026-11-03", "文化の日"), ("2026-11-23", "勤労感謝の日"),
]
JP_2027 = [
    ("2027-01-01", "元日"), ("2027-01-11", "成人の日"), ("2027-02-11", "建国記念の日"),
    ("2027-02-23", "天皇誕生日"), ("2027-03-21", "春分の日"), ("2027-03-22", "振替休日"), ("2027-04-29", "昭和の日"),
    ("2027-05-03", "憲法記念日"), ("2027-05-04", "みどりの日"), ("2027-05-05", "こどもの日"),
    ("2027-07-19", "海の日"), ("2027-08-11", "山の日"), ("2027-09-20", "敬老の日"),
    ("2027-09-23", "秋分の日"), ("2027-10-11", "スポーツの日"), ("2027-11-03", "文化の日"),
    ("2027-11-23", "勤労感謝の日"),
]

HOLIDAY_CALENDARS = [
    {"country_code": "US", "region_code": "US-NY", "year": 2026, "records": US_2026, "source_url": "https://www.opm.gov/policy-data-oversight/pay-leave/federal-holidays/", "jurisdiction": "US-NY"},
    {"country_code": "US", "region_code": "US-NY", "year": 2027, "records": US_2027, "source_url": "https://www.opm.gov/policy-data-oversight/pay-leave/federal-holidays/", "jurisdiction": "US-NY"},
    {"country_code": "US", "region_code": None, "year": 2026, "records": US_2026, "source_url": "https://www.opm.gov/policy-data-oversight/pay-leave/federal-holidays/", "jurisdiction": "US"},
    {"country_code": "US", "region_code": None, "year": 2027, "records": US_2027, "source_url": "https://www.opm.gov/policy-data-oversight/pay-leave/federal-holidays/", "jurisdiction": "US"},
    {"country_code": "DE", "region_code": "DE-BE", "year": 2026, "records": DE_2026 + DE_BE_2026, "bridge": [("2026-12-24", "Heiligabend (Brückentag)"), ("2026-12-31", "Silvester (Brückentag)")], "source_url": "https://www.berlin.de/sen/inneres/buerger-und-staat/feiertage/", "jurisdiction": "DE-BE"},
    {"country_code": "DE", "region_code": "DE-BE", "year": 2027, "records": DE_2027 + DE_BE_2027, "source_url": "https://www.berlin.de/sen/inneres/buerger-und-staat/feiertage/", "jurisdiction": "DE-BE"},
    {"country_code": "DE", "region_code": None, "year": 2026, "records": DE_2026, "source_url": "https://www.berlin.de/sen/inneres/buerger-und-staat/feiertage/", "jurisdiction": "DE"},
    {"country_code": "DE", "region_code": None, "year": 2027, "records": DE_2027, "source_url": "https://www.berlin.de/sen/inneres/buerger-und-staat/feiertage/", "jurisdiction": "DE"},
    {"country_code": "JP", "region_code": "JP-13", "year": 2026, "records": JP_2026, "source_url": "https://www8.cao.go.jp/chosei/shukujitsu/gaiyou.html", "jurisdiction": "JP-13"},
    {"country_code": "JP", "region_code": "JP-13", "year": 2027, "records": JP_2027, "source_url": "https://www8.cao.go.jp/chosei/shukujitsu/gaiyou.html", "jurisdiction": "JP-13"},
    {"country_code": "JP", "region_code": None, "year": 2026, "records": JP_2026, "source_url": "https://www8.cao.go.jp/chosei/shukujitsu/gaiyou.html", "jurisdiction": "JP"},
    {"country_code": "JP", "region_code": None, "year": 2027, "records": JP_2027, "source_url": "https://www8.cao.go.jp/chosei/shukujitsu/gaiyou.html", "jurisdiction": "JP"},
]

BRIDGE_DAYS = []

DEMO_MEMORIES = [
    {
        "customer_id": "cus_002",
        "note_text": "客户邮件确认 11 月 23 日至 27 日休年假，期间请勿联系。",
        "note_scope": "DATE_RANGE:2026-11-23:2026-11-27",
        "note_outcome": "CONFIRMED_LEAVE",
        "source_type": "CUSTOMER_EXPLICIT",
        "verified": True,
    },
    {
        "customer_id": "cus_003",
        "note_text": "客户表示周末会处理邮件，周六上午可以联系。",
        "note_scope": "WEEKEND",
        "note_outcome": "ALLOWS_CONTACT",
        "source_type": "CUSTOMER_EXPLICIT",
        "verified": True,
    },
]
