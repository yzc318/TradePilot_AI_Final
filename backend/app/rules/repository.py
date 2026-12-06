from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.models import CustomerMemory, HolidayCalendar, HolidayRecord, RegionConfig


class RuleRepository:
    def __init__(self, session: Session):
        self.session = session

    def region_config(self, country_code: str, region_code: str | None, city_code: str | None, allow_demo: bool = False) -> dict | None:
        keys = [code for code in (city_code, region_code, country_code) if code]
        rows = self.session.scalars(
            select(RegionConfig).where(
                RegionConfig.country_code == country_code,
                RegionConfig.region_code.in_(keys),
            ).order_by(RegionConfig.updated_at.desc(), RegionConfig.id)
        ).all()
        for code in keys:
            for row in rows:
                coverage = row.coverage or {}
                is_demo = bool(coverage.get("is_demo")) or (row.data_version or "").startswith("demo-")
                if row.region_code != code or (is_demo and not allow_demo):
                    continue
                return {
                    "region_code": row.region_code,
                    "coverage_scope": coverage.get("scope", "COUNTRY"),
                    "working_hours": row.working_hours,
                    "weekend_days": row.weekend_days,
                    "source_url": row.source_url,
                    "data_version": row.data_version,
                    "verified_at": None if is_demo else row.verified_at,
                    "is_demo": is_demo,
                }
        return None

    def holiday(self, country_code: str, region_code: str | None, city_code: str | None, year: int, allow_demo: bool = False) -> dict | None:
        keys = [code for code in (city_code, region_code) if code] + [None]
        rows = self.session.scalars(
            select(HolidayCalendar).where(
                HolidayCalendar.country_code == country_code,
                HolidayCalendar.year == year,
            ).order_by(HolidayCalendar.updated_at.desc(), HolidayCalendar.id)
        ).all()
        calendar = None
        for code in keys:
            calendar = next((row for row in rows if row.region_code == code and (allow_demo or row.data_source != "demo_seed")), None)
            if calendar is not None:
                break
        if calendar is None:
            return None
        records = self.session.scalars(
            select(HolidayRecord).where(HolidayRecord.calendar_id == calendar.id)
            .order_by(HolidayRecord.holiday_date, HolidayRecord.id)
        ).all()
        coverage = calendar.coverage or {}
        is_demo = calendar.data_source == "demo_seed"
        return {
            "calendar_id": calendar.id,
            "calendar_year": calendar.year,
            "jurisdiction": coverage.get("jurisdiction") or calendar.region_code or calendar.country_code,
            "coverage_scope": coverage.get("scope") or ("REGION" if calendar.region_code else "COUNTRY"),
            "source_url": calendar.source_url,
            "verified_at": None if is_demo else calendar.verified_at,
            "version": calendar.version,
            "data_source": calendar.data_source,
            "is_demo": is_demo,
            "is_complete": bool(coverage.get("is_complete", is_demo)),
            "records": [
                {
                    "date": record.holiday_date,
                    "name": record.name,
                    "kind": record.kind,
                    "is_verified": record.is_verified,
                    "source_url": record.source_url,
                }
                for record in records
            ],
        }

    def memories(self, customer_id: str) -> list[dict]:
        rows = self.session.scalars(
            select(CustomerMemory)
            .where(CustomerMemory.customer_id == customer_id)
            .order_by(CustomerMemory.note_updated_at.desc(), CustomerMemory.id)
        ).all()
        return [
            {
                "note_id": row.id,
                "note_text": row.note_text,
                "note_scope": row.note_scope,
                "note_outcome": row.note_outcome,
                "source_type": row.source_type,
                "verified": row.verified,
                "note_updated_at": row.note_updated_at,
            }
            for row in rows
        ]
