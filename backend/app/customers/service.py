from datetime import datetime, timezone
from uuid import uuid4

from app.core.errors import CustomerNotFound, InputConflict
from app.customers.repository import CustomerRepository
from app.customers.schemas import CustomerCreate, CustomerOut

_CREATE_FIELDS = tuple(CustomerCreate.model_fields)


def _canonical(row) -> dict:
    data = CustomerOut.model_validate(row, from_attributes=True).model_dump()
    return {key: data[key] for key in _CREATE_FIELDS}


def _to_sql(data: dict) -> dict:
    sql_data = dict(data)
    if "customer_timezone" in sql_data:
        sql_data["timezone"] = sql_data.pop("customer_timezone")
    return sql_data


class CustomerService:
    def __init__(self, repository: CustomerRepository):
        self.repository = repository

    def list(self, page: int = 1, page_size: int = 20, keyword: str | None = None, country_code: str | None = None):
        rows, total = self.repository.list(page, page_size, keyword, country_code)
        return {
            "items": [CustomerOut.model_validate(row, from_attributes=True).model_dump() for row in rows],
            "page": page,
            "page_size": page_size,
            "total": total,
        }

    def get(self, customer_id: str):
        row = self.repository.get(customer_id)
        if row is None:
            raise CustomerNotFound()
        return CustomerOut.model_validate(row, from_attributes=True).model_dump()

    def create(self, data: dict):
        validated = CustomerCreate.model_validate(data).model_dump()
        sql_data = _to_sql(validated)
        sql_data.update(id=f"cus_{uuid4().hex}", is_demo=False, data_source="user_input")
        if sql_data["customer_notes"]:
            sql_data["note_updated_at"] = datetime.now(timezone.utc).isoformat()
        return CustomerOut.model_validate(self.repository.create(sql_data), from_attributes=True).model_dump()

    def update(self, customer_id: str, changes: dict):
        row = self.repository.get(customer_id)
        if row is None:
            raise CustomerNotFound()
        current = _canonical(row)
        try:
            CustomerCreate.model_validate(current | changes)
        except ValueError as exc:
            raise InputConflict("修改后的国家、时区或客户字段不一致，请检查") from exc
        sql_changes = _to_sql(changes)
        if "customer_notes" in changes:
            sql_changes["note_updated_at"] = datetime.now(timezone.utc).isoformat()
        return CustomerOut.model_validate(self.repository.update(row, sql_changes), from_attributes=True).model_dump()

    def delete(self, customer_id: str):
        row = self.repository.get(customer_id)
        if row is None:
            raise CustomerNotFound()
        self.repository.delete(row)
        return {"customer_id": customer_id, "deleted": True}
