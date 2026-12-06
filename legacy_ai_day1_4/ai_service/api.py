"""Optional FastAPI integration. NEVER publicly expose untrusted rule injection in production."""
import os
import hmac
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel
from .contracts import ContractError
from .service import explain
from .zhihu import search_experience, check_quota

app = FastAPI(title="TradePilot AI explanation adapter", version="1.0.0")

class ExplainBody(BaseModel):
    rule_result: dict

def _internal_guard(x_internal_token: str | None):
    configured = os.environ.get("AI_INTERNAL_TOKEN", "")
    if not configured:
        raise HTTPException(status_code=503, detail="AI_INTERNAL_TOKEN 未配置；接口默认关闭")
    if not x_internal_token or not hmac.compare_digest(x_internal_token, configured):
        raise HTTPException(status_code=403, detail="禁止访问")

@app.get("/health")
def health():
    return {"service": "tradepilot-ai-explanation", "status": "ok"}

@app.post("/api/ai/explain")
def explain_route(body: ExplainBody, x_internal_token: str | None = Header(default=None)):
    _internal_guard(x_internal_token)
    try:
        return explain(body.rule_result)
    except ContractError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

@app.get("/api/ai/zhihu/quota")
def quota_route(x_internal_token: str | None = Header(default=None)):
    _internal_guard(x_internal_token)
    return check_quota()

@app.get("/api/ai/zhihu/search")
def search_route(query: str, count: int = 3,
                 x_internal_token: str | None = Header(default=None)):
    _internal_guard(x_internal_token)
    return search_experience(query, count)
