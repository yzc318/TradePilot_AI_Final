from hashlib import sha256
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.dependencies import get_session
from app.core.errors import AppError
from app.core.models import Inquiry, JudgmentHistory
from app.core.responses import ApiResponse, success
from app.customers.router import get_service
from app.inquiries.analysis import analyze
from app.inquiries.schemas import InquiryAnalysis, InquiryPage, InquiryRequest, InquiryResult
from app.timing.conversion import resolve_wall_time
from app.timing.router import get_timing_service
from app.timing.schemas import Identifier, TimeCheckRequest, TimeConvertRequest

router = APIRouter(prefix="/api/inquiries", tags=["智能询盘"])
DbSession = Annotated[Session, Depends(get_session)]
BEIJING = "Asia/Shanghai"


def _summary(row: Inquiry) -> dict:
    return {
        "inquiry_id": row.id, "customer_id": row.customer_id, "customer_name": row.customer_name,
        "product": row.analysis["fields"]["product"], "created_at": row.created_at,
    }


def _detail(row: Inquiry, session: Session) -> dict:
    timing = session.get(JudgmentHistory, row.check_id)
    return _summary(row) | {
        "original_text": row.original_text,
        "analysis": row.analysis,
        "timing": timing.result_snapshot,
    }


def _existing(row: Inquiry, digest: str, session: Session, request: Request):
    if row.request_digest != digest:
        raise AppError("这条提交记录已用于其他询盘，请重新提交。", 409, "INQUIRY_SUBMISSION_CONFLICT")
    return success(_detail(row, session), request_id=request.state.request_id)


@router.post("", response_model=ApiResponse[InquiryResult], responses={409: {"description": "提交标识已对应另一条询盘"}})
def create_inquiry(body: InquiryRequest, request: Request, session: DbSession):
    """分析并保存询盘。相同 submission_id 与内容可安全重试。"""
    inquiry_id = f"inq_{body.submission_id.hex}"
    digest = sha256(body.model_dump_json().encode()).hexdigest()
    row = session.get(Inquiry, inquiry_id)
    if row is not None:
        return _existing(row, digest, session, request)

    customers = get_service(session)
    customer = customers.get(body.customer_id)
    zone = customer["customer_timezone"]
    scheduled = resolve_wall_time(TimeConvertRequest(
        local_datetime=body.beijing_datetime + ":00", source_timezone=BEIJING, customer_timezone=zone,
    ))
    timing = get_timing_service(customers, session).check(
        TimeCheckRequest(customer_id=body.customer_id, scheduled_at=scheduled.isoformat(),
                         source_timezone=BEIJING, customer_timezone=zone),
        commit=False,
    )
    analysis = InquiryAnalysis.model_validate(
        analyze(body.original_text, session, request.app.state.settings, body.use_ai)
    ).model_dump()
    row = Inquiry(
        id=inquiry_id, customer_id=body.customer_id, check_id=timing["check_id"],
        customer_name=customer["name"], original_text=body.original_text,
        request_digest=digest, analysis=analysis, created_at=timing["evaluated_at"],
    )
    try:
        # Both records are committed together. Insert the referenced rule snapshot first.
        session.flush()
        session.add(row)
        session.commit()
    except IntegrityError:
        session.rollback()
        match = session.get(Inquiry, inquiry_id)
        if match is not None:
            return _existing(match, digest, session, request)
        raise
    return success(_detail(row, session), request_id=request.state.request_id)


@router.get("", response_model=ApiResponse[InquiryPage])
def list_inquiries(request: Request, session: DbSession, customer_id: Identifier | None = None,
                   page: Annotated[int, Query(ge=1)] = 1, page_size: Annotated[int, Query(ge=1, le=30)] = 10):
    """按客户筛选，按保存时间从近到远分页。"""
    listing = select(Inquiry)
    count = select(func.count()).select_from(Inquiry)
    if customer_id:
        listing = listing.where(Inquiry.customer_id == customer_id)
        count = count.where(Inquiry.customer_id == customer_id)
    rows = session.scalars(listing.order_by(Inquiry.created_at.desc(), Inquiry.id.desc())
                           .offset((page - 1) * page_size).limit(page_size))
    data = {"items": [_summary(row) for row in rows], "total": session.scalar(count) or 0,
            "page": page, "page_size": page_size}
    return success(data, request_id=request.state.request_id)


@router.get("/{inquiry_id}", response_model=ApiResponse[InquiryResult])
def get_inquiry(inquiry_id: Identifier, request: Request, session: DbSession):
    """读取已保存的分析、回复草稿与原规则快照。"""
    row = session.get(Inquiry, inquiry_id)
    if row is None:
        raise AppError("没有找到这条询盘记录。", 404, "INQUIRY_NOT_FOUND")
    return success(_detail(row, session), request_id=request.state.request_id)
