"""Export legacy snapshots only through the local application's API."""
import json
from typing import Annotated
from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy import inspect, text
from sqlalchemy.orm import Session
from app.core.dependencies import get_session
from app.core.errors import AppError

router=APIRouter(prefix="/api/legacy-inquiries",tags=["旧询盘归档"])

@router.get("/export")
def export_archive(request:Request,session:Annotated[Session,Depends(get_session)]):
    if request.app.state.settings.app_env!="local":
        raise AppError("旧询盘归档只支持本地导出。",404,"NOT_FOUND")
    table="inquiries_rc61_archive"
    rows=[]
    if table in inspect(session.connection()).get_table_names():
        for row in session.execute(text("SELECT * FROM inquiries_rc61_archive ORDER BY created_at DESC")).mappings():
            result=dict(row)
            for key in ("structured","pending_items","reply_draft","timing_snapshot"):
                if isinstance(result.get(key),str):
                    try: result[key]=json.loads(result[key])
                    except ValueError: pass
            rows.append(result)
    return JSONResponse({"schema":"RC6.1 legacy snapshots; not new rule decisions","count":len(rows),"items":rows},
                        headers={"Content-Disposition":'attachment; filename="tradepilot_rc61_inquiries.json"',"Cache-Control":"no-store"})
