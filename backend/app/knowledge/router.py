from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.core.dependencies import get_session
from app.core.responses import ApiResponse, success
from app.knowledge import service
from app.knowledge.repository import KnowledgeRepository
from app.knowledge.schemas import (
    KnowledgeAIStatus,
    KnowledgeAskRequest,
    KnowledgeAskResponse,
    KnowledgeDocumentCreate,
    KnowledgeDocumentOut,
    KnowledgeDocumentPage,
    KnowledgeDocumentPatch,
    KnowledgeSearchRequest,
    KnowledgeSearchResponse,
)

router = APIRouter(prefix="/api/knowledge", tags=["企业知识库"])


def _repository(session: Session) -> KnowledgeRepository:
    return KnowledgeRepository(session)


@router.post(
    "/documents",
    response_model=ApiResponse[KnowledgeDocumentOut],
    description="新增企业知识库资料。资料仅作文本参考，不作为官方规则或节假日证据，不参与 BLUE/YELLOW/RED 裁决。",
)
def create_document(body: KnowledgeDocumentCreate, request: Request, session: Annotated[Session, Depends(get_session)]):
    return success(service.create_document(_repository(session), body), request_id=request.state.request_id)


@router.get("/documents", response_model=ApiResponse[KnowledgeDocumentPage])
def list_documents(
    request: Request,
    session: Annotated[Session, Depends(get_session)],
    keyword: Annotated[str | None, Query(max_length=100)] = None,
    category: Annotated[str | None, Query(max_length=64)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
):
    return success(
        service.list_documents(_repository(session), keyword, category, page, page_size),
        request_id=request.state.request_id,
    )


@router.get("/documents/{document_id}", response_model=ApiResponse[KnowledgeDocumentOut])
def get_document(document_id: str, request: Request, session: Annotated[Session, Depends(get_session)]):
    return success(service.get_document(_repository(session), document_id), request_id=request.state.request_id)


@router.put("/documents/{document_id}", response_model=ApiResponse[KnowledgeDocumentOut])
def replace_document(
    document_id: str,
    body: KnowledgeDocumentCreate,
    request: Request,
    session: Annotated[Session, Depends(get_session)],
):
    return success(service.replace_document(_repository(session), document_id, body), request_id=request.state.request_id)


@router.patch("/documents/{document_id}", response_model=ApiResponse[KnowledgeDocumentOut])
def patch_document(
    document_id: str,
    body: KnowledgeDocumentPatch,
    request: Request,
    session: Annotated[Session, Depends(get_session)],
):
    return success(service.patch_document(_repository(session), document_id, body), request_id=request.state.request_id)


@router.delete("/documents/{document_id}", response_model=ApiResponse[dict])
def delete_document(document_id: str, request: Request, session: Annotated[Session, Depends(get_session)]):
    return success(service.delete_document(_repository(session), document_id), request_id=request.state.request_id)


@router.post(
    "/search",
    response_model=ApiResponse[KnowledgeSearchResponse],
    description="关键词检索，返回命中资料、片段与来源 ID，供 AI 引用；无命中返回 NO_MATCH 空列表，不报错。",
)
def search_documents(body: KnowledgeSearchRequest, request: Request, session: Annotated[Session, Depends(get_session)]):
    return success(service.search_documents(_repository(session), body), request_id=request.state.request_id)


@router.post("/ask", response_model=ApiResponse[KnowledgeAskResponse], description="带引用的本地摘录问答；仅显式选择时允许 AI 对演示资料选段，失败自动降级。")
def ask_documents(body: KnowledgeAskRequest, request: Request, session: Annotated[Session, Depends(get_session)]):
    return success(service.ask_documents(_repository(session), body, request.app.state.settings), request_id=request.state.request_id)


@router.get("/ai-status", response_model=ApiResponse[KnowledgeAIStatus], description="检查非敏感 AI 配置；仅显式刷新时查询官方额度，不发起生成或搜索。")
def knowledge_ai_status(request: Request, refresh_quota: bool = False):
    return success(service.ai_status(request.app.state.settings, refresh_quota), request_id=request.state.request_id)


@router.get("/zhida-diagnostics", description="读取本机最近直答最终正文及离线解析，不访问外部接口。")
def zhida_diagnostics(request: Request):
    from app.advice.zhida_diagnostics import recent
    from fastapi import HTTPException
    import ipaddress
    settings = request.app.state.settings
    try:
        local = bool(request.client and ipaddress.ip_address(request.client.host).is_loopback)
    except ValueError:
        local = False
    if settings.app_env != "local" or not local:
        raise HTTPException(status_code=403, detail="本机诊断仅限本地单用户模式")
    return success({"items": recent(settings), "network_calls": 0}, request_id=request.state.request_id)
