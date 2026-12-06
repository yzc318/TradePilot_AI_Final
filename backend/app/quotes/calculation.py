"""Derive a traceable range from comparable deals or an explicitly selected fictional cost sheet."""
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
import time
from statistics import median
from unicodedata import normalize

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.advice import provider
from app.core.config import Settings
from app.core.models import DealReview
from app.deal_reviews import match_key
from app.quotes.advice import build_advice
from app.knowledge.repository import KnowledgeRepository
from app.knowledge.schemas import KnowledgeSearchRequest
from app.knowledge.service import search_documents
from app.quotes.schemas import QuoteRequest

MATERIALS = "材料及采购"
PROCESSING = "加工"
PACKAGING = "包装"
COST_UPDATED_ON = date(2026, 12, 3)
DEMO_MARKUP_LOW = Decimal("0.15")
DEMO_MARKUP_HIGH = Decimal("0.25")
DEMO_COSTS = {
    ("USB-C 转接板", "美国", "双口标准款", "件", "USD", "FOB"):
        ("quote-demo-electronics", ((MATERIALS, "0.88"), (PROCESSING, "0.24"), (PACKAGING, "0.12"))),
    ("不锈钢紧固件", "日本", "M8 标准款", "件", "JPY", "FOB"):
        ("quote-demo-batch", ((MATERIALS, "39"), (PROCESSING, "15"), (PACKAGING, "6"))),
}
EXPLANATIONS = {
    "HISTORY": "区间取可比成交的最低与最高单价，建议单价取中位数。历史记录用于参考。",
    "DEMO_COST": "示例单价由虚构成本加成计算。可演示计算过程，实际报价请替换成核验过的成本。",
    "INSUFFICIENT": "可比成交不足两条，当前无法形成参考区间。请补充匹配条件的成交记录或核实成本。",
}


def _text(value: str) -> str:
    return " ".join(normalize("NFKC", value).casefold().split())


def _rounded(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


def _references(session: Session, body: QuoteRequest, today: date) -> list[dict]:
    predicate = [
        DealReview.is_demo == body.is_demo,
        DealReview.match_key == match_key(body.product, body.market),
        DealReview.currency == body.currency,
        DealReview.trade_term == body.trade_term,
        DealReview.quantity >= (body.quantity + 1) // 2,
        DealReview.quantity <= body.quantity * 2,
    ]
    if not body.is_demo:
        predicate.append(DealReview.closed_on <= today)
    rows = session.scalars(select(DealReview).where(*predicate).order_by(DealReview.closed_on.desc(), DealReview.id))
    matches = []
    for order in rows:
        if (_text(order.specification), _text(order.unit)) != (_text(body.specification), _text(body.unit)):
            continue
        matches.append({"id": order.id, "closed_on": order.closed_on, "quantity": order.quantity,
                        "unit_price": Decimal(order.unit_price_scaled) / 10_000, "is_demo": order.is_demo})
        if len(matches) == 20:
            break
    return matches


def _demo_cost(body: QuoteRequest) -> dict | None:
    if not body.is_demo:
        return None
    key = (*map(_text, (body.product, body.market, body.specification, body.unit)), body.currency, body.trade_term)
    match = next((value for names, value in DEMO_COSTS.items()
                  if (*map(_text, names[:4]), *names[4:]) == key), None)
    if not match:
        return None
    source, raw = match
    components = [{"label": label, "unit_cost": Decimal(unit_cost)} for label, unit_cost in raw]
    return {"source_id": source, "updated_on": COST_UPDATED_ON, "components": components,
            "total_unit_cost": sum(item["unit_cost"] for item in components),
            "markup_low": DEMO_MARKUP_LOW, "markup_high": DEMO_MARKUP_HIGH}


def _prices(body: QuoteRequest, low: Decimal, high: Decimal, recommended: Decimal) -> dict:
    low, high, recommended = map(_rounded, (low, high, recommended))
    target = body.target_price
    position = None if target is None else "BELOW" if target < low else "ABOVE" if target > high else "IN_RANGE"
    return {"unit_low": low, "unit_high": high, "unit_recommended": recommended,
            "total_recommended": _rounded(recommended * body.quantity), "target_position": position}


def calculate(session: Session, settings: Settings, body: QuoteRequest, today: date, timing: dict | None) -> dict:
    deadline = time.monotonic() + (11.0 if body.use_ai else 8.0)
    orders = _references(session, body, today)
    cost = None
    if len(orders) >= 2:
        prices = [item["unit_price"] for item in orders]
        basis, confidence = "HISTORY", "DEMO" if body.is_demo else "LIMITED"
        price = _prices(body, min(prices), max(prices), median(prices))
    elif cost := _demo_cost(body):
        unit = cost["total_unit_cost"]
        low = unit * (1 + DEMO_MARKUP_LOW)
        high = unit * (1 + DEMO_MARKUP_HIGH)
        basis, confidence = "DEMO_COST", "DEMO"
        price = _prices(body, low, high, (low + high) / 2)
    else:
        basis = confidence = "INSUFFICIENT"
        price = None
    try:
        refs = search_documents(KnowledgeRepository(session), KnowledgeSearchRequest(keyword=body.product, limit=4))["items"]
        knowledge = [item for item in refs if item["match_in_content"] and item["is_demo"] == body.is_demo][:3]
        knowledge_status = "MATCHED" if knowledge else "NO_MATCH"
    except Exception:
        knowledge, knowledge_status = [], "UNAVAILABLE"
    return {"basis": basis, "confidence": confidence, "price": price, "cost": cost,
            "comparable_orders": orders, "knowledge_refs": knowledge, "knowledge_status": knowledge_status,
            "advice": build_advice(settings, body, basis, price, cost, orders, knowledge, knowledge_status, timing, deadline), "timing": timing}
