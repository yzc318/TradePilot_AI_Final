import json
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from app.advice import provider
from app.core.config import ROOT, Settings
from app.main import create_app
from app.quotes import calculation

FIXTURES = json.loads((ROOT.parent / "fixtures" / "day13_quotes.json").read_text(encoding="utf-8"))
REQUIREMENT = ("product", "market", "specification", "unit", "quantity", "currency", "trade_term")


def body(sample, **overrides):
    return {"submission_id": str(uuid4()), "is_demo": True,
            **{name: sample[name] for name in REQUIREMENT}, **overrides}


@pytest.fixture
def settings(tmp_path):
    return Settings(_env_file=None, database_url=f"sqlite:///{(tmp_path / 'quotes.db').as_posix()}")


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings)) as instance:
        yield instance


@pytest.mark.parametrize("sample", FIXTURES, ids=lambda item: item["id"])
def test_demo_calculation_and_replay(client, sample):
    request = body(sample, target_price=sample["target_price"], delivery_date=sample["delivery_date"],
                   contact={"customer_id": sample["customer_id"], "beijing_datetime": sample["beijing_datetime"]})
    response = client.post("/api/quote/generate", json=request)
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["basis"] == sample["expected_basis"]
    assert data["price"]["unit_low"] == sample["expected_low"]
    assert data["price"]["unit_high"] == sample["expected_high"]
    assert data["price"]["unit_recommended"] == sample["expected_recommended"]
    assert data["confidence"] == "DEMO"
    assert data["timing"]["customer_id"] == sample["customer_id"]
    if sample["id"] == "custom":
        assert data["timing"]["status"] == "YELLOW"
        assert any("晚于" in message for message in data["advice"]["risks"])
        assert not data["cost"] and all(row["is_demo"] for row in data["comparable_orders"])
    else:
        assert len(data["cost"]["components"]) == 3
    assert client.post("/api/quote/generate", json=request).json()["data"] == data
    assert client.post("/api/quote/generate", json=request | {"notes": "变更"}).status_code == 409
    assert client.get("/api/quote/history").json()["data"]["total"] == 1
    assert client.get("/api/quote/history/" + data["quote_id"]).json()["data"] == data
    history = client.get("/api/customer/history", params={"customer_id": sample["customer_id"]}).json()["data"]
    assert history["total"] == 1 and history["items"][0] == data["timing"]


def test_only_comparable_real_history_and_restart(settings):
    sample = FIXTURES[1]
    with TestClient(create_app(settings)) as client:
        request = body(sample, is_demo=False)
        no_price = client.post("/api/quote/generate", json=request).json()["data"]
        assert no_price["price"] is None and no_price["comparable_orders"] == []
        review = {**{key: request[key] for key in REQUIREMENT}, "closed_on": "2026-11-01",
                  "approach": "核对包装", "outcome": "成交", "unit_price": "11.80"}
        for row in (review, review | {"unit_price": "12.60"}, review | {"specification": "加长", "unit_price": "40"},
                    review | {"quantity": 10, "unit_price": "7"}, review | {"currency": "USD", "unit_price": "300"}):
            assert client.post("/api/deal-reviews", json=row).status_code == 201
        data = client.post("/api/quote/generate", json=body(sample, is_demo=False)).json()["data"]
        assert data["basis"] == "HISTORY"
        assert data["price"]["unit_recommended"] == "12.2000"
        assert data["price"]["total_recommended"] == "6100.0000"
        assert len(data["comparable_orders"]) == 2 and not any(row["is_demo"] for row in data["comparable_orders"])

    with TestClient(create_app(settings)) as client:
        assert client.get("/ready").json()["data"]["migration"] == "0010"
        assert client.get("/api/quote/history/" + data["quote_id"]).json()["data"] == data


def test_ai_cannot_change_price_and_knowledge_can_degrade(client, monkeypatch):
    sample = FIXTURES[1]
    content = "铝合金支架先核对安装孔位和包装。"
    kb = {"title": "铝合金支架", "category": "报价", "content": content,
          "source_name": "企业手册演示", "is_demo": True}
    assert client.post("/api/knowledge/documents", json=kb).status_code == 200

    def choose(settings, messages):
        assert settings.ai_timeout_seconds <= 6
        assert all(value not in messages[1]["content"] for value in ("内部备注", sample["product"], "12.30"))
        return '{"choice":"B"}'

    monkeypatch.setattr(provider, "generate_json", choose)
    options = {"use_ai": True, "target_price": "12.30", "notes": "内部备注"}
    data = client.post("/api/quote/generate", json=body(sample, **options)).json()["data"]
    assert data["advice"]["generation_source"] == "AI"
    assert data["knowledge_refs"][0]["snippet"] == content

    def fail_search(*_args):
        raise SQLAlchemyError("test only")

    monkeypatch.setattr(calculation, "search_documents", fail_search)
    monkeypatch.setattr(provider, "generate_json", lambda *_: '{"choice":"B","price":"6"}')
    fallback = client.post("/api/quote/generate", json=body(sample, **options)).json()["data"]
    assert fallback["knowledge_status"] == "UNAVAILABLE"
    assert fallback["advice"]["fallback_code"] == "AI_BAD_OUTPUT"
    assert fallback["price"] == data["price"]


def test_quote_validation_and_navigation(client):
    assert client.get("/quotes").status_code == 200
    assert '<a href="/quotes">智能报价</a>' in client.get("/knowledge/").text
    assert client.get("/market").status_code == 200
    for invalid in ({"quantity": 0}, {"target_price": "-1"}, {"delivery_date": "2026-02-31"},
                    {"contact": {"customer_id": "cus_001", "beijing_datetime": "2026-02-31T11:15"}}):
        assert client.post("/api/quote/generate", json=body(FIXTURES[0], **invalid)).status_code == 422
    assert client.get("/api/quote/history").json()["data"]["total"] == 0
    assert client.get("/api/quote/history/quote_missing").status_code == 404
