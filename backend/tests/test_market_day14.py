from fastapi.testclient import TestClient
import pytest

from app.advice import provider
from app.core.config import Settings
from app.experience import service
from app.experience.zhihu_client import ZhihuError
from app.main import create_app


@pytest.fixture
def client(tmp_path):
    settings = Settings(_env_file=None, database_url=f"sqlite:///{(tmp_path / 'market.db').as_posix()}")
    with TestClient(create_app(settings)) as instance:
        yield instance


@pytest.mark.parametrize("country,year,day,kind,count", [
    ("DE", 2026, "2026-12-24", "bank_closure", 11),
    ("DE", 2027, "2027-05-06", "holiday", 11),
    ("US", 2026, "2026-07-03", "observed", 11),
    ("US", 2027, "2027-12-24", "observed", 11),
    ("JP", 2026, "2026-09-22", "public_day", 18),
    ("JP", 2027, "2027-03-22", "observed", 17),
])
def test_calendar_sources_and_scope(client, country, year, day, kind, count):
    overview = client.get("/api/market/overview", params={"country": country}).json()["data"]
    assert overview["country"] == country
    assert year in overview["coverage_years"]
    calendar = client.get("/api/market/holidays", params={"country": country, "year": year})
    assert calendar.status_code == 200
    data = calendar.json()["data"]
    assert len(data["items"]) == count
    assert data["source_url"].startswith("https://")
    assert data["calendar_scope"] == overview["calendar_scope"]
    date_map = {item["date"]: item for item in data["items"]}
    assert len(date_map) == count and list(date_map) == sorted(date_map)
    assert date_map[day]["kind"] == kind


def test_navigation_and_unsupported_calendar(client):
    assert client.get("/market").status_code == 200
    assert '<a href="/market">海外商务情报</a>' in client.get("/knowledge/").text
    assert client.get("/api/market/overview", params={"country": "GB"}).status_code == 422
    response = client.get("/api/market/holidays", params={"country": "DE", "year": 2028})
    assert response.json()["error"]["code"] == "MARKET_YEAR_NOT_COVERED"


def test_missing_credentials_uses_labeled_demo_and_template(client):
    data = client.post("/api/market/insights", json={"country": "JP", "use_ai": True}).json()["data"]
    assert data["guidance"]["generation_source"] == "TEMPLATE"
    assert data["guidance"]["fallback_code"] == "AI_DISABLED"
    assert data["references"]["degradation"]["reason"] == "ZHIHU_NOT_CONFIGURED"
    assert all(item["is_demo"] and not item["source_url"] for item in data["references"]["items"])
    assert client.post("/api/market/insights", json={"country": "JP", "customer_id": "private"}).status_code == 422


def test_real_shape_cache_and_validated_ai_selection(client, monkeypatch):
    client.app.state.settings.zhihu_access_secret = "market-tests-only"
    calls = []

    def public_search(query, *_args, **_kwargs):
        calls.append(query)
        return [{"entry_id": "ref_one", "title": "沟通案例", "snippet": "计划提前核对安排",
                 "source_url": "https://www.zhihu.com/question/123", "published_at": "2026-01-10T00:00:00Z"}]

    monkeypatch.setattr(service, "search_zhihu", public_search)
    monkeypatch.setattr(provider, "generate_json", lambda *_: '{"choice":"B"}')
    service.reset_cache()
    try:
        first = client.post("/api/market/insights", json={"country": "US", "use_ai": True}).json()["data"]
        assert first["guidance"]["generation_source"] == "AI"
        assert first["references"]["items"][0]["published_at"] == "2026-01-10T00:00:00Z"
        assert first["references"]["items"][0]["source_url"].startswith("https://www.zhihu.com")
        monkeypatch.setattr(provider, "generate_json", lambda *_: '{"choice":"A","status":"RED"}')
        second = client.post("/api/market/insights", json={"country": "US", "use_ai": True}).json()["data"]
        assert second["references"]["cache"]["hit"]
        assert second["guidance"]["fallback_code"] == "AI_BAD_OUTPUT"
        assert "status" not in second["guidance"]
        assert len(calls) == 1 and calls[0].startswith("美国")
    finally:
        service.reset_cache()


def test_remote_empty_and_rate_limited(client, monkeypatch):
    client.app.state.settings.zhihu_access_secret = "market-tests-only"
    service.reset_cache()
    monkeypatch.setattr(service, "search_zhihu", lambda *_args, **_kwargs: [])
    first = client.post("/api/market/insights", json={"country": "DE"}).json()["data"]
    assert first["references"]["query_status"] == "NO_MATCH"
    assert first["references"]["items"] == []

    def rate_limited(*_args, **_kwargs):
        raise ZhihuError("ZHIHU_RATE_LIMIT")

    monkeypatch.setattr(service, "search_zhihu", rate_limited)
    second = client.post("/api/market/insights", json={"country": "DE"}).json()["data"]
    assert second["references"]["degradation"]["reason"] == "ZHIHU_RATE_LIMIT"
    assert second["guidance"]["next_step"]
