from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session
from app.core.models import Customer


def _like_pattern(keyword: str) -> str:
    escaped = keyword.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


class CustomerRepository:
    def __init__(self, session: Session):
        self.session = session

    def list(self, page: int, page_size: int, keyword: str | None, country_code: str | None):
        filters = []
        if country_code:
            filters.append(Customer.country_code == country_code)
        if keyword:
            pattern = _like_pattern(keyword)
            filters.append(
                or_(
                    Customer.name.like(pattern, escape="\\"),
                    Customer.company.like(pattern, escape="\\"),
                    Customer.country.like(pattern, escape="\\"),
                )
            )
        total = self.session.scalar(select(func.count()).select_from(Customer).where(*filters))
        rows = self.session.scalars(
            select(Customer)
            .where(*filters)
            .order_by(Customer.created_at, Customer.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
        return list(rows), total

    def get(self, customer_id: str) -> Customer | None:
        return self.session.get(Customer, customer_id)

    def create(self, data: dict) -> Customer:
        customer = Customer(**data)
        self.session.add(customer)
        self.session.commit()
        self.session.refresh(customer)
        return customer

    def update(self, customer: Customer, data: dict) -> Customer:
        for key, value in data.items():
            setattr(customer, key, value)
        self.session.commit()
        self.session.refresh(customer)
        return customer

    def delete(self, customer: Customer) -> None:
        self.session.delete(customer)
        self.session.commit()
