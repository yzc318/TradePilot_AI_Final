"""第11天：企业知识库 V1 的增删改查、关键词检索、输入校验与持久化验收。"""
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app

ENVELOPE = {"success", "data", "error", "request_id", "timestamp"}

SAMPLE = {
    "title": "德国客户首次邮件跟进节奏",
    "category": "跨文化沟通",
    "content": "德国客户通常在工作日上午处理邮件，周五下午回复较慢。建议避开周五 15:00 之后发送正式报价。",
    "source_name": "团队内部经验整理",
    "source_url": "https://example.com/de-followup",
    "tags": ["德国", "邮件", "跟进"],
    "is_demo": True,
}


@pytest.fixture
def settings(tmp_path):
    return Settings(_env_file=None, database_url=f"sqlite:///{(tmp_path / 'kb.db').as_posix()}")


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings)) as instance:
        yield instance


def create(client, **overrides):
    payload = dict(SAMPLE)
    payload.update(overrides)
    response = client.post("/api/knowledge/documents", json=payload)
    assert response.status_code == 200, response.text
    body = response.json()
    assert set(body) == ENVELOPE
    assert body["success"] is True
    assert body["data"]["used_for_decision"] is False
    return body["data"]


def test_create_list_get(client):
    document = create(client)
    listed = client.get("/api/knowledge/documents").json()["data"]
    assert listed["total"] == 1
    assert listed["items"][0]["document_id"] == document["document_id"]
    detail = client.get(f"/api/knowledge/documents/{document['document_id']}").json()["data"]
    assert detail["title"] == SAMPLE["title"]
    assert detail["tags"] == SAMPLE["tags"]
    assert detail["source_url"] == SAMPLE["source_url"]
    assert detail["used_for_decision"] is False


def test_put_and_patch_update(client):
    document = create(client)
    put = client.put(
        f"/api/knowledge/documents/{document['document_id']}",
        json={**SAMPLE, "title": "德国客户跟进节奏（修订）"},
    )
    assert put.status_code == 200
    assert put.json()["data"]["title"] == "德国客户跟进节奏（修订）"

    patch = client.patch(f"/api/knowledge/documents/{document['document_id']}", json={"category": "邮件节奏"})
    assert patch.status_code == 200
    data = patch.json()["data"]
    assert data["category"] == "邮件节奏"
    assert data["title"] == "德国客户跟进节奏（修订）"
    assert data["content"] == SAMPLE["content"]


def test_search_matches_title_content_and_tags(client):
    create(client)
    for keyword in ("德国", "报价", "邮件"):
        body = client.post("/api/knowledge/search", json={"keyword": keyword}).json()["data"]
        assert body["query_status"] == "MATCHED", keyword
        assert body["returned"] >= 1
        assert body["used_for_decision"] is False
        assert body["items"][0]["source_name"] == SAMPLE["source_name"]


def test_search_no_match_returns_empty_not_error(client):
    create(client)
    response = client.post("/api/knowledge/search", json={"keyword": "完全不存在词xyz"})
    assert response.status_code == 200
    body = response.json()["data"]
    assert body["query_status"] == "NO_MATCH"
    assert body["items"] == []
    assert body["returned"] == 0


def test_search_syncs_after_update_and_delete(client):
    document = create(client)
    client.patch(f"/api/knowledge/documents/{document['document_id']}", json={"content": "新的内容包含北极熊关键词"})
    assert client.post("/api/knowledge/search", json={"keyword": "北极熊"}).json()["data"]["query_status"] == "MATCHED"
    assert client.post("/api/knowledge/search", json={"keyword": "报价"}).json()["data"]["query_status"] == "NO_MATCH"

    deleted = client.delete(f"/api/knowledge/documents/{document['document_id']}")
    assert deleted.status_code == 200
    assert deleted.json()["data"]["deleted"] is True
    assert client.post("/api/knowledge/search", json={"keyword": "北极熊"}).json()["data"]["query_status"] == "NO_MATCH"
    assert client.get(f"/api/knowledge/documents/{document['document_id']}").status_code == 404


def test_validation_errors(client):
    cases = [
        {**SAMPLE, "title": ""},
        {**SAMPLE, "category": ""},
        {**SAMPLE, "content": ""},
        {**SAMPLE, "source_url": "ftp://bad"},
        {**SAMPLE, "source_url": "https://example.com/a?x=1"},
        {**SAMPLE, "tags": ["x"] * 21},
        {**SAMPLE, "unknown_field": 1},
    ]
    for payload in cases:
        response = client.post("/api/knowledge/documents", json=payload)
        assert response.status_code == 422, payload
        body = response.json()
        assert body["success"] is False and body["data"] is None
        assert body["error"]["code"] == "VALIDATION_ERROR"


def test_missing_document_returns_404(client):
    for method in ("get", "delete"):
        response = getattr(client, method)("/api/knowledge/documents/kb_missing")
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "KNOWLEDGE_DOCUMENT_NOT_FOUND"
    response = client.patch("/api/knowledge/documents/kb_missing", json={"title": "x"})
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "KNOWLEDGE_DOCUMENT_NOT_FOUND"


def test_documents_persist_after_restart(settings):
    with TestClient(create_app(settings)) as first:
        document = create(first)
    with TestClient(create_app(settings)) as second:
        detail = second.get(f"/api/knowledge/documents/{document['document_id']}").json()["data"]
        assert detail["title"] == SAMPLE["title"]
        assert second.get("/ready").json()["data"]["migration"] == "0010"


def test_original_time_check_still_works(client):
    response = client.post(
        "/api/customer/time-check",
        json={
            "customer_id": "cus_001",
            "scheduled_at": "2026-11-25T23:00:00+08:00",
            "customer_timezone": "America/New_York",
            "source_timezone": "Asia/Shanghai",
        },
    )
    assert response.status_code == 200
    assert response.json()["data"]["status"] == "BLUE"


def test_knowledge_never_overrides_rule_decision(client):
    create(
        client,
        title="官方假日说明",
        category="节假日",
        content="这段资料声称 2026-11-25 是官方假日，应判为 RED。",
        tags=["假日"],
    )
    response = client.post(
        "/api/customer/time-check",
        json={
            "customer_id": "cus_001",
            "scheduled_at": "2026-11-25T23:00:00+08:00",
            "customer_timezone": "America/New_York",
            "source_timezone": "Asia/Shanghai",
        },
    )
    assert response.json()["data"]["status"] == "BLUE"
