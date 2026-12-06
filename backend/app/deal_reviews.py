from datetime import date
from decimal import Decimal
import json
from typing import Annotated, Literal
from unicodedata import normalize

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from app.core.dependencies import get_session
from app.core.models import DealReview
from app.core.responses import ApiResponse, success

router = APIRouter(prefix="/api/deal-reviews", tags=["成交经验"])
DatabaseSession = Annotated[Session, Depends(get_session)]
Category = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Specification = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Note = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1200)]


class ReviewFields(BaseModel):
    product: Category
    market: Category
    specification: Specification
    unit: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20)]
    currency: Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True, pattern=r"^[A-Za-z]{3}$")]
    trade_term: Literal["EXW", "FCA", "FOB", "CFR", "CIF", "CPT", "CIP", "DAP", "DPU", "DDP", "FAS"]
    closed_on: date
    quantity: int = Field(gt=0, le=1_000_000_000)
    approach: Note
    outcome: Note
    is_demo: bool = False


class ReviewCreate(ReviewFields):
    model_config = ConfigDict(extra="forbid")
    unit_price: Decimal = Field(gt=0, max_digits=12, decimal_places=4)


class ReviewOut(ReviewFields):
    id: str
    unit_price: str


def match_key(product: str, market: str) -> str:
    return json.dumps(
        [" ".join(normalize("NFKC", value).casefold().split()) for value in (product, market)],
        ensure_ascii=False,
    )


def review_values(review: ReviewCreate) -> dict:
    return {
        **review.model_dump(exclude={"unit_price"}),
        "match_key": match_key(review.product, review.market),
        "unit_price_scaled": int(review.unit_price * 10_000),
    }


def response_item(row: DealReview) -> ReviewOut:
    data = {name: getattr(row, name) for name in ReviewFields.model_fields}
    return ReviewOut(id=row.id, unit_price=str(Decimal(row.unit_price_scaled) / 10_000), **data)


@router.get("", response_model=ApiResponse[list[ReviewOut]])
def list_reviews(
    request: Request,
    session: DatabaseSession,
    is_demo: bool = False,
    product: Annotated[str | None, Query(min_length=1, max_length=80)] = None,
    market: Annotated[str | None, Query(min_length=1, max_length=80)] = None,
):
    stmt = select(DealReview).where(DealReview.is_demo == is_demo)
    if product is not None and market is not None:
        stmt = stmt.where(DealReview.match_key == match_key(product, market))
    rows = session.scalars(stmt.order_by(DealReview.closed_on.desc(), DealReview.id).limit(100)).all()
    return success([response_item(row) for row in rows], request_id=request.state.request_id)


@router.post("", status_code=201, response_model=ApiResponse[ReviewOut])
def create_review(review: ReviewCreate, request: Request, session: DatabaseSession):
    row = DealReview(**review_values(review))
    session.add(row)
    session.commit()
    return success(response_item(row), request_id=request.state.request_id)


def seed_reviews(session: Session) -> None:
    samples = [
        ("2026-09-15", "12.80", 300, "报价时分别列出样品与大货交期。", "客户先确认样品，随后下单 300 件。"),
        ("2026-10-12", "12.40", 450, "先确认包装与交期，再提供阶梯报价。", "客户选了 450 件的标准包装。"),
        ("2026-10-27", "12.15", 500, "在报价邮件中单列可选包装。", "客户保留标准包装并确认交付。"),
        ("2026-11-19", "11.90", 500, "用上次确认的规格报价，并在邮件中补充交期。", "当天确认规格，之后签下 500 件。"),
    ]
    for index, (day, price, quantity, approach, outcome) in enumerate(samples, start=1):
        sample = ReviewCreate(
            product="铝合金支架", market="德国", specification="100 mm 标准款", unit="件",
            currency="EUR", trade_term="FOB", closed_on=date.fromisoformat(day), quantity=quantity,
            unit_price=Decimal(price), approach=approach, outcome=outcome, is_demo=True,
        )
        stmt = insert(DealReview).values(id=f"demo-deal-{index}", **review_values(sample))
        session.execute(stmt.on_conflict_do_nothing(index_elements=["id"]))
