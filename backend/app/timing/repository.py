from copy import deepcopy

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.models import JudgmentHistory


class HistoryRepository:
    def __init__(self, session: Session):
        self.session = session

    def for_customer(self, check_id: str, customer_id: str) -> dict | None:
        row = self.session.get(JudgmentHistory, check_id)
        if row is None or (row.customer_snapshot or {}).get("customer_id") != customer_id:
            return None
        return {"customer": deepcopy(row.customer_snapshot), "result": deepcopy(row.result_snapshot)}

    def append(self, customer: dict, request: dict, result: dict, *, commit: bool = True) -> None:
        calendars = [item for item in result["evidence"] if item.get("evidence_type") == "HOLIDAY_CALENDAR"]
        self.session.add(JudgmentHistory(
            id=result["check_id"],
            customer_id=result["customer_id"],
            customer_snapshot=deepcopy(customer),
            input_snapshot=deepcopy(request),
            result_snapshot=deepcopy(result),
            rule_version=result["rule_version"],
            source_versions={"tzdata_version": result["tzdata_version"], "iana_version": result["facts"]["iana_version"], "holiday_calendar_version": calendars[0]["version"] if calendars else None, "holiday_calendars": [{"calendar_id": item["source_id"], "version": item["version"]} for item in calendars]},
            evaluated_at=result["evaluated_at"],
        ))
        if commit:
            self.session.commit()

    def list_for_customer(self, customer_id: str, page: int, page_size: int) -> dict:
        predicate = JudgmentHistory.customer_id == customer_id
        total = self.session.scalar(select(func.count()).select_from(JudgmentHistory).where(predicate))
        rows = self.session.scalars(select(JudgmentHistory).where(predicate).order_by(JudgmentHistory.evaluated_at.desc(), JudgmentHistory.id.desc()).offset((page - 1) * page_size).limit(page_size)).all()
        return {"items": [deepcopy(row.result_snapshot) for row in rows], "page": page, "page_size": page_size, "total": total}
