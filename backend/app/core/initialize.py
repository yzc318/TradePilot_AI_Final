from datetime import date
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import func, select
from sqlalchemy.engine import make_url

from app.core.config import ROOT
from app.core.database import Database
from app.core.models import Customer, CustomerMemory, HolidayCalendar, HolidayRecord, RegionConfig
from app.rules import seed_data
from app.deal_reviews import seed_reviews

DEMO_CUSTOMERS = [
    {"id": "cus_001", "name": "Michael Brown", "company": "Northstar Trading", "country": "美国 · 纽约", "country_code": "US", "region_code": "US-NY", "city": "纽约", "timezone": "America/New_York"},
    {"id": "cus_002", "name": "Sophie Weber", "company": "Weber Handels GmbH", "country": "德国 · 柏林", "country_code": "DE", "region_code": "DE-BE", "city": "柏林", "timezone": "Europe/Berlin"},
    {"id": "cus_003", "name": "田中健太", "company": "TANAKA Commerce", "country": "日本 · 东京", "country_code": "JP", "region_code": "JP-13", "city": "东京", "timezone": "Asia/Tokyo"},
]

SEED_VERIFIED_AT = "2026-11-01T00:00:00Z"


def _seed_official_data(session) -> None:
    existing_customers = set(session.scalars(select(Customer.id)).all())
    for config in seed_data.REGION_CONFIGS:
        session.add(RegionConfig(**(config | {"coverage": config["coverage"] | {"is_demo": True}}), verified_at=None))
    for entry in seed_data.HOLIDAY_CALENDARS:
        calendar = HolidayCalendar(
            country_code=entry["country_code"],
            region_code=entry["region_code"],
            year=entry["year"],
            coverage={"scope": "COUNTRY" if entry["country_code"] in {"US", "JP"} or not entry["region_code"] else "REGION", "jurisdiction": entry["country_code"] if entry["country_code"] in {"US", "JP"} else entry["jurisdiction"], "is_complete": True, "is_demo": True},
            source_url=entry["source_url"],
            verified_at=None,
            version=f"{entry['year']}.2",
            data_source=seed_data.DEMO_SOURCE,
        )
        session.add(calendar)
        session.flush()
        for holiday_date, name in entry["records"]:
            session.add(HolidayRecord(calendar_id=calendar.id, holiday_date=date.fromisoformat(holiday_date), name=name, kind="official", is_verified=True, source_url=entry["source_url"]))
        for holiday_date, name in entry.get("bridge", []):
            session.add(HolidayRecord(calendar_id=calendar.id, holiday_date=date.fromisoformat(holiday_date), name=name, kind="bridge", is_verified=False, source_url=entry["source_url"]))
    for memory in seed_data.DEMO_MEMORIES:
        if memory["customer_id"] in existing_customers:
            session.add(CustomerMemory(**memory, note_updated_at=SEED_VERIFIED_AT))
    session.commit()


def _refresh_demo_calendars(session) -> None:
    entries = {(entry["country_code"], entry["region_code"], entry["year"]): entry for entry in seed_data.HOLIDAY_CALENDARS}
    for calendar in session.scalars(select(HolidayCalendar).where(HolidayCalendar.data_source == seed_data.DEMO_SOURCE)):
        entry = entries.get((calendar.country_code, calendar.region_code, calendar.year))
        if entry is None or calendar.version == f"{calendar.year}.2":
            continue
        calendar.coverage = {"scope": "COUNTRY" if calendar.country_code in {"US", "JP"} or not calendar.region_code else "REGION", "jurisdiction": calendar.country_code if calendar.country_code in {"US", "JP"} else entry["jurisdiction"], "is_complete": True, "is_demo": True}
        calendar.source_url = entry["source_url"]
        calendar.verified_at = None
        calendar.version = f"{calendar.year}.2"
        existing = {(row.holiday_date, row.kind) for row in session.scalars(select(HolidayRecord).where(HolidayRecord.calendar_id == calendar.id))}
        for holiday_date, name in entry["records"]:
            day = date.fromisoformat(holiday_date)
            if (day, "official") not in existing:
                session.add(HolidayRecord(calendar_id=calendar.id, holiday_date=day, name=name, kind="official", is_verified=True, source_url=entry["source_url"]))
    session.commit()


def initialize_database(database: Database, seed_demo: bool) -> None:
    Path(make_url(str(database.engine.url)).database).parent.mkdir(parents=True, exist_ok=True)
    config = Config(str(ROOT / "alembic.ini"))
    with database.engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
    if seed_demo:
        with database.session_factory() as session:
            if session.scalar(select(func.count()).select_from(Customer)) == 0:
                for data in DEMO_CUSTOMERS:
                    session.add(Customer(**data, is_demo=True, data_source="frontend_demo"))
                session.commit()
            if session.scalar(select(func.count()).select_from(RegionConfig)) == 0:
                _seed_official_data(session)
            _refresh_demo_calendars(session)
            seed_reviews(session)
            session.commit()
    database.ready = True
