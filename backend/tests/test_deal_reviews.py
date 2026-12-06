from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def test_saved_deal_is_found_in_next_session_and_demo_is_separate(tmp_path):
    settings = Settings(_env_file=None, database_url=f"sqlite:///{(tmp_path / 'reviews.db').as_posix()}")
    query = {"product": " bracket ", "market": " Germany "}
    body = {
        "product": "Bracket", "market": "Germany", "specification": "100mm", "unit": "piece",
        "currency": "eur", "trade_term": "FOB", "closed_on": "2026-11-29", "quantity": 200,
        "unit_price": "11.9051", "approach": "Confirm shipment window", "outcome": "Order placed",
    }
    with TestClient(create_app(settings)) as client:
        actual = client.post("/api/deal-reviews", json=body)
        sample = client.post("/api/deal-reviews", json=body | {"is_demo": True})
        assert actual.status_code == sample.status_code == 201
        record = actual.json()["data"]
        assert record["unit_price"] == "11.9051"
        assert record["currency"] == "EUR"
        assert client.post("/api/deal-reviews", json=body | {"unit_price": "-1"}).status_code == 422

    with TestClient(create_app(settings)) as client:
        assert client.get("/api/deal-reviews", params=query).json()["data"] == [record]
        assert client.get("/api/deal-reviews", params=query | {"is_demo": True}).json()["data"] == [sample.json()["data"]]
        assert client.get("/api/deal-reviews", params=query | {"market": "Canada"}).json()["data"] == []
        demo = client.get("/api/deal-reviews", params={"is_demo": True, "product": "铝合金支架", "market": "德国"})
        assert len(demo.json()["data"]) == 4
