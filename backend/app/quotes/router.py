from datetime import date
from hashlib import sha256
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.dependencies import get_session
from app.core.errors import AppError
from app.core.models import QuoteRecord
from app.core.responses import ApiResponse, success, utc_now
from app.customers.router import get_service
from app.quotes.calculation import calculate
from app.quotes.schemas import QuotePage, QuoteRequest, QuoteResult
from app.timing.conversion import resolve_wall_time
from app.timing.router import get_timing_service
from app.timing.schemas import Identifier, TimeCheckRequest, TimeConvertRequest

router = APIRouter(prefix="/api/quote", tags=["智能报价"])
DatabaseSession = Annotated[Session, Depends(get_session)]
BEIJING = "Asia/Shanghai"


def _replay(row: QuoteRecord, digest: str, request: Request):
    if row.request_digest != digest:
        raise AppError("这个提交标识已对应另一笔报价，请重新提交。", 409, "QUOTE_SUBMISSION_CONFLICT")
    return success(row.result_snapshot, request_id=request.state.request_id)


@router.post("/generate", response_model=ApiResponse[QuoteResult], responses={409: {"description": "提交标识冲突"}})
def generate(body: QuoteRequest, request: Request, session: DatabaseSession):
    """计算并保存报价快照。业务数值始终由后端计算。"""
    quote_id = f"quo_{(body.submission_id or uuid4()).hex}"
    digest = sha256(body.model_dump_json(exclude={"submission_id"}).encode()).hexdigest()
    row = session.get(QuoteRecord, quote_id)
    if row is not None:
        return _replay(row, digest, request)
    timing = None
    if body.contact:
        customers = get_service(session)
        customer = customers.get(body.contact.customer_id)
        zone = customer["customer_timezone"]
        instant = resolve_wall_time(TimeConvertRequest(
            local_datetime=body.contact.beijing_datetime + ":00", source_timezone=BEIJING, customer_timezone=zone,
        ))
        timing = get_timing_service(customers, session).check(TimeCheckRequest(
            customer_id=body.contact.customer_id, scheduled_at=instant.isoformat(),
            customer_timezone=zone, source_timezone=BEIJING,
        ), commit=False)
    created_at = utc_now()
    result = QuoteResult.model_validate({
        "quote_id": quote_id, "created_at": created_at, "requirement": body,
        **calculate(session, request.app.state.settings, body, date.fromisoformat(created_at[:10]), timing),
    }).model_dump(mode="json")
    session.add(QuoteRecord(id=quote_id, request_digest=digest, created_at=created_at, result_snapshot=result))
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        conflict = session.get(QuoteRecord, quote_id)
        if conflict is not None:
            return _replay(conflict, digest, request)
        raise
    return success(result, request_id=request.state.request_id)


@router.get("/history", response_model=ApiResponse[QuotePage])
def history(request: Request, session: DatabaseSession,
            page: Annotated[int, Query(ge=1)] = 1, page_size: Annotated[int, Query(ge=1, le=30)] = 10):
    """按时间倒序查已保存报价。"""
    rows = session.scalars(select(QuoteRecord).order_by(QuoteRecord.created_at.desc(), QuoteRecord.id.desc())
                           .offset((page - 1) * page_size).limit(page_size))
    items = [{
        "quote_id": row.id, "created_at": row.created_at, "basis": row.result_snapshot["basis"],
        **{key: row.result_snapshot["requirement"][key] for key in ("product", "market", "is_demo")},
    } for row in rows]
    return success({"items": items, "total": session.scalar(select(func.count()).select_from(QuoteRecord)) or 0,
                    "page": page, "page_size": page_size}, request_id=request.state.request_id)


@router.get("/history/{quote_id}", response_model=ApiResponse[QuoteResult])
def detail(quote_id: Identifier, request: Request, session: DatabaseSession):
    """读取原报价结果、依据和当时的联系规则快照。"""
    row = session.get(QuoteRecord, quote_id)
    if row is None:
        raise AppError("未找到这条报价记录。", 404, "QUOTE_NOT_FOUND")
    return success(row.result_snapshot, request_id=request.state.request_id)
