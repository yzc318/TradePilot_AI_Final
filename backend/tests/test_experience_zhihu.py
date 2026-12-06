import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.experience.cache import TTLCache
from app.experience.schemas import ExperienceSearchRequest
from app.experience.service import reset_cache, search
from app.main import create_app

SECRET_SETTINGS = {"zhihu_access_secret": "test-secret"}


@pytest.fixture(autouse=True)
def clear_cache():
    reset_cache()
    yield
    reset_cache()


def remote_settings(**extra):
    return Settings(_env_file=None, **SECRET_SETTINGS, **extra)


def client_for(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def payload(items):
    return {"Code": 0, "Data": {"Items": items}}


def zhihu_item(**extra):
    return {
        "Title": "德国客户上午回复更快",
        "ContentText": "多位外贸从业者提到上午集中处理邮件。",
        "Url": "https://www.zhihu.com/question/1/answer/2",
        "ContentID": 123456,
        "AuthorName": "张三",
        "EditTime": 1764000000,
    } | extra


def body(**extra):
    return ExperienceSearchRequest(query="德国客户沟通时段偏好", country_code="DE", limit=5, **extra)


def test_no_secret_degrades_to_local_index():
    result = search(body(), Settings(_env_file=None))
    assert result["items"]
    assert result["index"]["is_demo_index"] is True
    assert result["index"]["strategy"] == "COUNTRY_FILTER+KEYWORD_BIGRAM"
    assert result["cache"] == {"enabled": False, "hit": False, "ttl_seconds": 604800, "age_seconds": None}
    assert result["degradation"] == {
        "is_degraded": True,
        "services_unavailable": ["ZHIHU_SEARCH"],
        "reason": "ZHIHU_NOT_CONFIGURED",
    }


def test_remote_success_maps_official_items():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["auth"] = request.headers.get("Authorization")
        seen["timestamp"] = request.headers.get("X-Request-Timestamp")
        return httpx.Response(200, json=payload([zhihu_item()]))

    with client_for(handler) as client:
        result = search(body(), remote_settings(), client)

    assert "/api/v1/content/zhihu_search" in seen["url"]
    assert "Query=" in seen["url"]
    assert seen["auth"] == "Bearer test-secret"
    assert seen["timestamp"].isdigit()
    assert result["degradation"]["is_degraded"] is False
    assert result["index"] == {
        "index_version": "zhihu-official-search-v1",
        "strategy": "ZHIHU_OFFICIAL_SEARCH",
        "is_demo_index": False,
        "entry_count": 1,
    }
    item = result["items"][0]
    assert item["entry_id"] == "zhihu_123456"
    assert item["title"] == "德国客户上午回复更快"
    assert item["source_name"] == "知乎"
    assert item["source_type"] == "ZHIHU_REFERENCE"
    assert item["reliability"] == "UNVERIFIED"
    assert item["source_url"] == "https://www.zhihu.com/question/1/answer/2"
    assert item["published_at"].endswith("Z")
    assert result["query_status"] == "MATCHED"
    assert result["cache"]["hit"] is False


def test_second_identical_call_hits_cache():
    calls = []

    def handler(request):
        calls.append(str(request.url))
        return httpx.Response(200, json=payload([zhihu_item()]))

    settings = remote_settings()
    with client_for(handler) as client:
        first = search(body(), settings, client)
        second = search(body(), settings, client)

    assert len(calls) == 1
    assert first["cache"]["hit"] is False
    assert second["cache"]["hit"] is True
    assert second["cache"]["age_seconds"] is not None
    assert second["items"][0]["entry_id"] == "zhihu_123456"


def test_timeout_degrades_with_reason():
    def handler(request):
        raise httpx.TimeoutException("timeout")

    with client_for(handler) as client:
        result = search(body(), remote_settings(), client)

    assert result["degradation"] == {
        "is_degraded": True,
        "services_unavailable": ["ZHIHU_SEARCH"],
        "reason": "ZHIHU_TIMEOUT",
    }
    assert result["items"]


@pytest.mark.parametrize("status,reason", [(401, "ZHIHU_AUTH_ERROR"), (403, "ZHIHU_AUTH_ERROR"), (429, "ZHIHU_RATE_LIMIT"), (500, "ZHIHU_PROVIDER_ERROR")])
def test_http_status_degrades_with_reason(status, reason):
    def handler(request):
        return httpx.Response(status)

    with client_for(handler) as client:
        result = search(body(), remote_settings(), client)

    assert result["degradation"]["reason"] == reason
    assert result["degradation"]["is_degraded"] is True


@pytest.mark.parametrize("code,reason", [(20001, "ZHIHU_AUTH_ERROR"), (30001, "ZHIHU_RATE_LIMIT"), (99999, "ZHIHU_PROVIDER_ERROR")])
def test_provider_code_degrades_with_reason(code, reason):
    def handler(request):
        return httpx.Response(200, json={"Code": code, "Data": {}})

    with client_for(handler) as client:
        result = search(body(), remote_settings(), client)

    assert result["degradation"]["reason"] == reason


def test_non_zhihu_urls_are_filtered():
    def handler(request):
        return httpx.Response(200, json=payload([
            zhihu_item(ContentID=1),
            zhihu_item(ContentID=2, Url="https://evil.example.com/fake"),
            zhihu_item(ContentID=3, Url="http://www.zhihu.com/insecure"),
            zhihu_item(ContentID=4, Url="https://zhihu.com.evil.example.com/fake"),
            zhihu_item(ContentID=5, Title="   "),
        ]))

    with client_for(handler) as client:
        result = search(body(), remote_settings(), client)

    assert [item["entry_id"] for item in result["items"]] == ["zhihu_1"]


def test_empty_remote_result_is_not_degradation():
    def handler(request):
        return httpx.Response(200, json=payload([]))

    with client_for(handler) as client:
        result = search(body(), remote_settings(), client)

    assert result["items"] == []
    assert result["query_status"] == "NO_MATCH"
    assert result["degradation"]["is_degraded"] is False


def test_malformed_response_degrades():
    def handler(request):
        return httpx.Response(200, json={"Code": 0, "Data": "not-an-object"})

    with client_for(handler) as client:
        result = search(body(), remote_settings(), client)

    assert result["degradation"]["reason"] == "ZHIHU_BAD_RESPONSE"


def test_endpoint_returns_degradation_without_secret(tmp_path):
    settings = Settings(_env_file=None, database_url=f"sqlite:///{(tmp_path / 'zhihu.db').as_posix()}", seed_demo_data=True)
    with TestClient(create_app(settings)) as client:
        response = client.post("/api/experience/search", json={"query": "德国客户沟通时段偏好", "country_code": "DE", "limit": 5})

    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["items"]
    assert data["degradation"]["reason"] == "ZHIHU_NOT_CONFIGURED"
    assert data["cache"]["enabled"] is False


def test_ttl_cache_expires(monkeypatch):
    clock = {"now": 1000.0}
    monkeypatch.setattr("app.experience.cache.time.monotonic", lambda: clock["now"])
    cache = TTLCache(ttl_seconds=60)
    cache.set("key", [{"title": "经验"}])
    assert cache.get("key") == ([{"title": "经验"}], 0)

    clock["now"] += 61
    assert cache.get("key") == (None, None)
    assert len(cache) == 0
