from datetime import datetime, timezone
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, Path, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.dependencies import get_session
from app.core.errors import AppError
from app.core.models import CustomerMemory
from app.core.responses import ApiResponse, success
from app.customers.router import Service
from app.memory.schemas import CustomerMemoryOut, CustomerNoteCreate, CustomerNoteOut
from app.rules import reason_codes as rc
from app.rules.engine import config_is_ready
from app.rules.repository import RuleRepository

router = APIRouter(prefix="/api/customer", tags=["客户备注与偏好"])


@router.get("/memory", response_model=ApiResponse[CustomerMemoryOut])
def customer_memory(
    request: Request,
    service: Service,
    session: Annotated[Session, Depends(get_session)],
    customer_id: Annotated[str, Query(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")],
):
    customer = service.get(customer_id)
    repository = RuleRepository(session)
    notes = repository.memories(customer_id)
    region = repository.region_config(customer["country_code"], customer["region_code"], customer["city_code"], allow_demo=bool(customer["is_demo"]))
    ready = config_is_ready(region)
    working_hours = [region["working_hours"]] if ready else []
    missing = []
    if not ready:
        missing.append(rc.MISSING_REGION_CONFIG)
    if region and region["is_demo"]:
        missing.append(rc.MISSING_DEMO_VERIFICATION)
    if not notes or not all(note["verified"] for note in notes):
        missing.append(rc.MISSING_NOTE_POLICY)
    quality = "verified" if not missing else ("partial" if notes or region else "unknown")
    return success(
        {
            "customer_id": customer_id,
            "customer_notes": notes,
            "working_hours": working_hours,
            "weekend_days": region["weekend_days"] if region and region["weekend_days"] else [],
            "data_quality": quality,
            "missing_data": missing,
        },
        request_id=request.state.request_id,
    )


@router.post("/memory", response_model=ApiResponse[CustomerNoteOut], description="协议 6.6 的写入侧补充接口：备注必须结构化保存原文、适用范围、结论与来源，规则引擎只信任 verified=true 的备注。")
def create_customer_memory(
    request: Request,
    service: Service,
    session: Annotated[Session, Depends(get_session)],
    customer_id: Annotated[str, Query(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")],
    body: CustomerNoteCreate,
):
    service.get(customer_id)
    now = datetime.now(timezone.utc).isoformat()
    row = CustomerMemory(
        id=f"mem_{uuid4().hex}",
        customer_id=customer_id,
        note_text=body.note_text,
        note_scope=body.note_scope,
        note_outcome=body.note_outcome,
        source_type=body.source_type,
        verified=body.verified,
        note_updated_at=now,
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return success(
        {
            "note_id": row.id,
            "note_text": row.note_text,
            "note_scope": row.note_scope,
            "note_outcome": row.note_outcome,
            "source_type": row.source_type,
            "note_updated_at": row.note_updated_at,
            "verified": row.verified,
        },
        request_id=request.state.request_id,
    )


@router.put("/memory/{note_id}", response_model=ApiResponse[CustomerNoteOut])
def update_customer_memory(request: Request, service: Service, session: Annotated[Session, Depends(get_session)],
                           note_id: Annotated[str, Path(min_length=1,max_length=64,pattern=r"^[A-Za-z0-9_-]+$")],
                           customer_id: Annotated[str, Query(min_length=1,max_length=64,pattern=r"^[A-Za-z0-9_-]+$")], body: CustomerNoteCreate):
    service.get(customer_id)
    row = session.get(CustomerMemory, note_id)
    if row is None or row.customer_id != customer_id:
        raise AppError("客户偏好记录不存在", 404, "MEMORY_NOT_FOUND")
    for key, value in body.model_dump().items():
        setattr(row, key, value)
    row.note_updated_at = datetime.now(timezone.utc).isoformat()
    session.commit()
    return success({"note_id":row.id,"note_text":row.note_text,"note_scope":row.note_scope,"note_outcome":row.note_outcome,"source_type":row.source_type,"verified":row.verified,"note_updated_at":row.note_updated_at},request_id=request.state.request_id)


@router.post("/{customer_id}/memory", response_model=ApiResponse[CustomerNoteOut], description="V1.1 客户记忆写入路径；与 /memory?customer_id= 使用同一写入逻辑。")
def create_customer_memory_alias(request: Request, service: Service, session: Annotated[Session, Depends(get_session)],
                                 customer_id: Annotated[str, Path(min_length=1,max_length=64,pattern=r"^[A-Za-z0-9_-]+$")], body: CustomerNoteCreate):
    return create_customer_memory(request, service, session, customer_id, body)
