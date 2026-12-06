from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.advice.schemas import AdviceRequest, AdviceResponse, SavedAdvice
from app.advice.service import AdviceService
from app.core.dependencies import get_session
from app.core.responses import ApiResponse, success
from app.timing.repository import HistoryRepository

router = APIRouter(tags=["AI 与模板解释"])


@router.post("/api/advice/generate", response_model=ApiResponse[AdviceResponse], description="仅解释 check_id 对应的服务端规则快照，不修改 status、日期、节假日、推荐窗口或证据。AI 未接入时使用本地模板。")
def generate_advice(body: AdviceRequest, request: Request, session: Annotated[Session, Depends(get_session)]):
    service = AdviceService(HistoryRepository(session), session, request.app.state.settings)
    return success(service.generate(body), request_id=request.state.request_id)


@router.get("/api/customer/explanations", response_model=ApiResponse[list[SavedAdvice]], description="读取已保存解释；不会触发模型或改写历史。")
def saved_advice(request: Request, session: Annotated[Session, Depends(get_session)],
                 customer_id: Annotated[str, Query(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")],
                 check_id: Annotated[str, Query(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")]):
    service = AdviceService(HistoryRepository(session), session, request.app.state.settings)
    return success(service.saved(check_id, customer_id), request_id=request.state.request_id)
