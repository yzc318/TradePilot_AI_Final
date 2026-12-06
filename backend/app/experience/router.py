from datetime import datetime, timezone
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.core.dependencies import get_session
from app.core.errors import CheckNotFound, CustomerNotFound
from app.core.models import Customer, FeedbackRecord, JudgmentHistory
from app.core.responses import ApiResponse, success
from app.experience.schemas import ExperienceSearchRequest, ExperienceSearchResponse, FeedbackRequest, FeedbackResponse
from app.experience.service import search

router = APIRouter(tags=["经验参考与反馈"])


@router.post("/api/experience/search", response_model=ApiResponse[ExperienceSearchResponse], description="只返回附来源、检索时间的经验参考，不能作为官方节假日证据，也不参与 BLUE/YELLOW/RED 裁决。配置 ZHIHU_ACCESS_SECRET 时走知乎官方检索（带 7 天缓存与超时降级），未配置或调用失败时降级到内置索引并在 degradation 中标记。")
def search_experience(body: ExperienceSearchRequest, request: Request):
    return success(search(body, settings=request.app.state.settings), request_id=request.state.request_id)


@router.post("/api/experience/feedback", response_model=ApiResponse[FeedbackResponse], description="反馈只作为新增证据，不覆盖历史判断状态。")
def submit_feedback(body: FeedbackRequest, request: Request, session: Annotated[Session, Depends(get_session)]):
    linked_status = None
    if body.customer_id is not None and session.get(Customer, body.customer_id) is None:
        raise CustomerNotFound()
    if body.check_id is not None:
        history = session.get(JudgmentHistory, body.check_id)
        if history is None or (body.customer_id is not None and history.customer_id != body.customer_id):
            raise CheckNotFound()
        linked_status = (history.result_snapshot or {}).get("status")

    now = datetime.now(timezone.utc).isoformat()
    row = FeedbackRecord(
        id=f"fb_{uuid4().hex}",
        check_id=body.check_id,
        customer_id=body.customer_id,
        feedback_type=body.feedback_type,
        rating=body.rating,
        comment=body.comment,
        occurred_at=body.occurred_at.isoformat() if body.occurred_at else None,
        created_at=now,
    )
    session.add(row)
    session.commit()
    return success(
        {
            "feedback_id": row.id,
            "saved": True,
            "evidence_only": True,
            "affects_history": False,
            "linked_status": linked_status,
            "created_at": now,
        },
        request_id=request.state.request_id,
    )
