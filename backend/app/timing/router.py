from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.core.dependencies import get_session
from app.core.responses import ApiResponse, success
from app.customers.router import get_service
from app.customers.service import CustomerService
from app.rules.engine import RuleEngine
from app.rules.repository import RuleRepository
from app.timing.conversion import convert_time
from app.timing.repository import HistoryRepository
from app.timing.schemas import HistoryPage, TimeCheckRequest, TimeCheckResult, TimeConvertRequest, TimeConvertResult
from app.timing.service import TimingService

router = APIRouter(tags=["联系时机判断"])


def get_timing_service(customers: Annotated[CustomerService, Depends(get_service)], session: Annotated[Session, Depends(get_session)]) -> TimingService:
    return TimingService(customers, HistoryRepository(session), RuleEngine(RuleRepository(session)))


Timing = Annotated[TimingService, Depends(get_timing_service)]


@router.post("/api/time/convert", response_model=ApiResponse[TimeConvertResult])
def time_convert(body: TimeConvertRequest, request: Request):
    return success(convert_time(body), request_id=request.state.request_id)


@router.post("/api/customer/time-check", response_model=ApiResponse[TimeCheckResult], description="按 R01–R10 输出 BLUE/YELLOW/RED/UNKNOWN，返回证据、数据质量与 14 天替代窗口。规则服务故障时须返回 503，不能由 AI 补造结果。")
def time_check(body: TimeCheckRequest, request: Request, service: Timing):
    return success(service.check(body), request_id=request.state.request_id)


@router.get("/api/customer/history", response_model=ApiResponse[HistoryPage])
def customer_history(request: Request, service: Timing, customer_id: Annotated[str, Query(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")], page: Annotated[int, Query(ge=1)] = 1, page_size: Annotated[int, Query(ge=1, le=100)] = 20):
    return success(service.history_page(customer_id, page, page_size), request_id=request.state.request_id)
