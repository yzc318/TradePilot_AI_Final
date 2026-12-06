"""Example for real FastAPI backend, NOT automatically exposed in AI adapter.

Implement user auth/rate limiting and request trace in the host backend before
including this router; client must NOT send privileged holiday/DND evidence.
"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from .time_convert import convert_time, TimeConvertError

router=APIRouter(prefix='/api', tags=['time-convert'])

class ConvertBody(BaseModel):
    local_datetime:str
    source_timezone:str
    customer_timezone:str
    selected_utc_offset:str|None=None

@router.post('/time/convert')
def time_convert(body:ConvertBody):
    try:return convert_time(body.model_dump())
    except TimeConvertError as exc:
        raise HTTPException(status_code=422,detail=exc.as_error())
