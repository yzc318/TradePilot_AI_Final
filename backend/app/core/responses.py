from datetime import datetime, timezone
from typing import Generic, Literal, TypeVar
from uuid import uuid4

from pydantic import BaseModel, ConfigDict

T = TypeVar("T")


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


class ApiError(BaseModel):
    code: str
    message: str
    details: dict | None = None
    retryable: bool = False


class ApiResponse(BaseModel, Generic[T]):
    model_config = ConfigDict(extra="forbid")

    success: Literal[True]
    data: T
    error: None
    request_id: str
    timestamp: str


class ErrorResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    success: Literal[False]
    data: None
    error: ApiError
    request_id: str
    timestamp: str


def success(data, *, request_id: str) -> dict:
    if data is None:
        raise ValueError("成功响应必须包含 data")
    return {"success": True, "data": data, "error": None, "request_id": request_id, "timestamp": utc_now()}


def failure(code: str, message: str, *, request_id: str, details: dict | None = None, retryable: bool = False) -> dict:
    return {"success": False, "data": None, "error": {"code": code, "message": message, "details": details, "retryable": retryable}, "request_id": request_id or uuid4().hex, "timestamp": utc_now()}
