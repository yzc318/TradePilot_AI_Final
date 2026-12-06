import time
from datetime import date, datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Request, Depends
from typing import Annotated
from sqlalchemy.orm import Session
from app.core.dependencies import get_session
from app.customers.router import get_service
from app.timing.router import get_timing_service
from app.timing.conversion import resolve_wall_time
from app.timing.schemas import TimeCheckRequest, TimeConvertRequest, TimeCheckResult
from app.quotes.schemas import ContactPlan
from app.advice.day14_planning import bounded
from app.market.advice import guidance
from pydantic import BaseModel, ConfigDict, HttpUrl, Field

from app.advice import provider
from app.core.errors import AppError
from app.core.responses import ApiResponse, success, utc_now
from app.core.timezones import load_timezone
from app.experience.schemas import ExperienceSearchRequest, ExperienceSearchResponse
from app.experience.service import search
from app.knowledge.prompt import choose
from app.market.calendar import CHECKED_ON, MARKETS, SOURCES, YEARS, holidays

router = APIRouter(prefix="/api/market", tags=["海外商务情报"])
Country = Literal["DE", "US", "JP"]


class Overview(BaseModel):
    country: Country
    name: str
    reference_timezone: str
    reference_date: date
    coverage_years: list[int]
    calendar_scope: str
    communication_tip: str
    risk: str
    checked_on: date


class Holiday(BaseModel):
    date: date
    name: str
    kind: Literal["holiday", "observed", "bank_closure", "public_day"]
    nominal_date: date | None


class Calendar(BaseModel):
    country: Country
    year: int
    source_name: str
    source_url: HttpUrl
    calendar_scope: str
    checked_on: date
    items: list[Holiday]


class InsightsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    country: Country
    use_ai: bool = False
    use_zhihu: bool = True
    contact: ContactPlan | None = None


class Guidance(BaseModel):
    next_step: str
    generation_source: Literal["AI", "TEMPLATE"]
    fallback_code: str | None
    generated_at: str
    interpretation: str
    communication_advice: list[str]
    risks: list[str]
    evidence_refs: list[dict[str, str]] = Field(default_factory=list)
    prompt_version: str
    choice: Literal["A", "B", "C"]


class Insights(BaseModel):
    country: Country
    references: ExperienceSearchResponse
    guidance: Guidance
    timing: TimeCheckResult | None = None


@router.get("/overview", response_model=ApiResponse[Overview])
def overview(country: Country, request: Request):
    """市场资料范围、沟通提醒和当地参考日期。"""
    market = MARKETS[country]
    local_day = datetime.now(load_timezone(market["timezone"])).date()
    return success({"country": country, "name": market["name"], "reference_timezone": market["timezone"],
                    "reference_date": local_day, "coverage_years": YEARS, "calendar_scope": market["scope"],
                    "communication_tip": market["tip"], "risk": market["risk"], "checked_on": CHECKED_ON},
                   request_id=request.state.request_id)


@router.get("/holidays", response_model=ApiResponse[Calendar])
def calendar(country: Country, year: int, request: Request):
    """返回带来源与年份的本地官方日历快照。"""
    if year not in YEARS:
        raise AppError("目前提供 2026 和 2027 年日历。", 422, "MARKET_YEAR_NOT_COVERED")
    market = MARKETS[country]
    return success({"country": country, "year": year, "source_name": market["authority"],
                    "source_url": SOURCES[country, year], "calendar_scope": market["scope"],
                    "checked_on": CHECKED_ON, "items": holidays(country, year)}, request_id=request.state.request_id)


@router.post("/insights", response_model=ApiResponse[Insights])

def insights(body: InsightsRequest, request: Request, session: Annotated[Session, Depends(get_session)]):
    """Local country calendar, optional public references and constrained interpretation."""
    deadline=time.monotonic()+(16.0 if body.use_ai and body.use_zhihu else 11.0 if body.use_ai else 8.5)
    market=MARKETS[body.country]
    settings=request.app.state.settings
    timing=None
    if body.contact:
        customers=get_service(session)
        customer=customers.get(body.contact.customer_id)
        if customer["country_code"]!=body.country:
            raise AppError("所选客户与当前国家不一致，请切换国家或客户。",422,"MARKET_CUSTOMER_MISMATCH")
        zone=customer["customer_timezone"]
        scheduled=resolve_wall_time(TimeConvertRequest(local_datetime=body.contact.beijing_datetime+":00",
                                 source_timezone="Asia/Shanghai",customer_timezone=zone))
        timing=get_timing_service(customers,session).check(TimeCheckRequest(customer_id=body.contact.customer_id,
                         scheduled_at=scheduled.isoformat(),customer_timezone=zone,source_timezone="Asia/Shanghai"),commit=False)
        session.commit()
    search_req=ExperienceSearchRequest(country_code=body.country,
                       query=f'{market["name"]} 外贸 客户沟通 节假日 商务经验',limit=3)
    # Reserve time for model selection. No customer data or notes leave the local service.
    if not body.use_zhihu:
        references=search(search_req,settings=settings.model_copy(update={"zhihu_access_secret":None}))
        references["degradation"]["reason"]="ZHIHU_NOT_REQUESTED"
    else:
        try:
            budget=min(4.0,max(.1,deadline-time.monotonic()-2.0))
            limited=settings.model_copy(update={"zhihu_timeout_seconds":max(1.0,min(settings.zhihu_timeout_seconds,budget))})
            references=bounded(lambda:search(search_req,settings=limited),budget)
        except Exception as exc:
            references=search(search_req,settings=settings.model_copy(update={"zhihu_access_secret":None}))
            references["degradation"]["reason"]="ZHIHU_TIMEOUT" if getattr(exc,"code",None)=="AI_TIMEOUT" else "ZHIHU_SEARCH_UNAVAILABLE"
    if references["cache"]["hit"] and references["items"]:
        age=references["cache"]["age_seconds"] or 0
        checked_at=datetime.fromisoformat(references["items"][0]["retrieved_at"])
        fetched_at=(checked_at.astimezone(timezone.utc)-timedelta(seconds=age)).isoformat()
        references=references | {"items":[item|{"retrieved_at":fetched_at} for item in references["items"]]}
    return success({"country":body.country,"references":references,
                    "guidance":guidance(settings,body.country,market,references,body.use_ai,timing,deadline),
                    "timing":timing},request_id=request.state.request_id)
