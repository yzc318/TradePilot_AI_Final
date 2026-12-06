"""V1.1 integration sketch: snapshot loaded server-side by check_id only.

This is deliberately NOT a working customer database. Replace the two dependency
functions with authenticated real implementations before mounting the route.
"""
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from ai_service.machine_bridge import generate_from_snapshot
from ai_service.contracts import ContractError

router = APIRouter(prefix='/api',tags=['advice'])

class AdviceBody(BaseModel):
    customer_id: str
    check_id: str
    language: str = 'zh-CN'


def authorized_snapshot_loader():
    """Override in real backend; MUST check that logged-in user owns the check_id."""
    raise HTTPException(status_code=501,detail='未连接正式后端：请注入授权的规则快照读取函数')

@router.post('/advice/generate')
def advice_generate(body: AdviceBody, load_snapshot=Depends(authorized_snapshot_loader)):
    try:
        snapshot=load_snapshot(body.check_id)
        actual=snapshot.get('data',snapshot)
        if actual.get('customer_id')!=body.customer_id:
            raise HTTPException(status_code=403,detail='客户与规则快照不匹配')
        return generate_from_snapshot(body.check_id,lambda _:snapshot)
    except ContractError as e:
        raise HTTPException(status_code=422,detail=str(e))
