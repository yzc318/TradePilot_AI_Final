import re
from copy import deepcopy

import pytest
from fastapi.testclient import TestClient

from app.advice.service import validate_output
from app.core.config import Settings
from app.experience.service import INDEX_VERSION, tokenize
from app.main import create_app

ITEM_FIELDS = {
    "entry_id", "title", "snippet", "scope", "relevance", "matched_terms",
    "source_name", "source_type", "source_url", "published_at", "retrieved_at", "reliability", "is_demo",
}
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


@pytest.fixture
def client(tmp_path):
    settings = Settings(_env_file=None, database_url=f"sqlite:///{(tmp_path / 'day3.db').as_posix()}", seed_demo_data=True)
    with TestClient(create_app(settings)) as instance:
        yield instance


def check(client, customer="cus_001", scheduled="2026-11-25T23:00:00+08:00", zone="America/New_York"):
    response = client.post("/api/customer/time-check", json={"customer_id": customer, "scheduled_at": scheduled, "source_timezone": "Asia/Shanghai", "customer_timezone": zone})
    assert response.status_code == 200, response.text
    return response.json()["data"]


def search(client, **payload):
    body = {"query": "德国客户沟通时段偏好"} | payload
    response = client.post("/api/experience/search", json=body)
    assert response.status_code == 200, response.text
    return response.json()["data"]


def advice(client, customer, result, **extra):
    response = client.post("/api/advice/generate", json={"customer_id": customer, "check_id": result["check_id"]} | extra)
    assert response.status_code == 200, response.text
    return response.json()["data"]


def test_tokenize_builds_cjk_bigrams():
    assert tokenize("德国客户") == ["德国", "国客", "客户"]
    assert tokenize("Email 回复") == ["email", "回复"]


def test_experience_items_carry_full_provenance(client):
    body = search(client, country_code="DE", limit=5)
    assert body["items"]
    for item in body["items"]:
        assert set(item) == ITEM_FIELDS
        assert item["source_type"] == "DEMO_REFERENCE"
        assert item["is_demo"] is True and item["source_url"] is None
        assert item["reliability"] == "UNVERIFIED"
        assert item["retrieved_at"].endswith("Z")
        assert 0.0 <= item["relevance"] <= 1.0
    assert body["degradation"] == {"is_degraded": True, "services_unavailable": ["ZHIHU_SEARCH"], "reason": "ZHIHU_NOT_CONFIGURED"}


def test_experience_never_returns_verdict_terms(client):
    body = search(client, country_code="DE")
    serialized = str(body["items"])
    for term in ("BLUE", "YELLOW", "RED", "UNKNOWN"):
        assert term not in serialized


def test_experience_ranks_country_entry_first(client):
    body = search(client, country_code="DE")
    assert body["items"][0]["entry_id"] == "exp_de_001"
    assert body["items"][0]["scope"] == "COUNTRY"
    assert body["items"][0]["relevance"] > body["items"][-1]["relevance"]


def test_experience_country_filter_excludes_other_countries(client):
    body = search(client, query="客户", country_code="JP")
    titles = [item["title"] for item in body["items"]]
    assert any("日本" in title for title in titles)
    assert not any("德国" in title or "美国" in title for title in titles)


def test_experience_includes_global_entry_as_scope_global(client):
    body = search(client, query="跨时区工作日", country_code="US")
    scopes = {item["entry_id"]: item["scope"] for item in body["items"]}
    assert scopes.get("exp_global_001") == "GLOBAL"


def test_experience_respects_limit_and_reports_counts(client):
    body = search(client, query="客户", limit=2)
    assert body["returned"] == 2
    assert len(body["items"]) == 2
    assert body["total_candidates"] == 4


def test_experience_dedupes_by_title(client):
    body = search(client, query="客户", limit=20)
    titles = [item["title"] for item in body["items"]]
    assert len(titles) == len(set(titles))


def test_experience_falls_back_to_country_entries_with_zero_relevance(client):
    body = search(client, query="关税税率", country_code="DE")
    assert body["query_status"] == "FALLBACK"
    assert body["items"]
    assert all(item["relevance"] == 0.0 for item in body["items"])
    assert all(item["scope"] == "COUNTRY" for item in body["items"])


def test_experience_falls_back_to_global_when_country_absent(client):
    body = search(client, query="完全不相关的内容 zzz")
    assert body["query_status"] == "FALLBACK"
    assert body["items"]
    assert all(item["scope"] == "GLOBAL" for item in body["items"])


def test_experience_index_metadata_is_stable(client):
    body = search(client, country_code="DE")
    assert body["index"] == {
        "index_version": INDEX_VERSION,
        "strategy": "COUNTRY_FILTER+KEYWORD_BIGRAM",
        "is_demo_index": True,
        "entry_count": 4,
    }


@pytest.mark.parametrize("payload", [{"query": "   "}, {"query": "x", "country_code": "FR"}, {"query": "x", "limit": 0}, {"query": "x", "unexpected": 1}])
def test_experience_rejects_invalid_requests(client, payload):
    assert client.post("/api/experience/search", json=payload).status_code == 422


def test_advice_blue_is_structured_and_actionable(client):
    result = check(client)
    assert result["status"] == "BLUE"
    body = advice(client, "cus_001", result)
    assert body["status"] == "BLUE"
    assert body["read_only"] is True
    assert body["opening_message"]
    assert body["blocked_actions"] == []
    assert body["structured_explanation"]["verdict"] == "可以联系"
    assert body["structured_explanation"]["next_step"]
    assert body["fact_refs"] == result["reason_codes"]


def test_advice_red_blocks_contact_actions(client):
    result = check(client, scheduled="2026-11-26T23:00:00+08:00")
    assert result["status"] == "RED"
    body = advice(client, "cus_001", result)
    assert body["opening_message"] is None
    assert body["blocked_actions"] == ["CONTACT_NOW", "SCHEDULE_CALL"]
    assert body["structured_explanation"]["verdict"] == "不宜联系"


def test_advice_unknown_blocks_contact_and_explains_gap(client):
    result = check(client, scheduled="2026-11-22T14:30:00+08:00")
    assert result["status"] == "UNKNOWN"
    body = advice(client, "cus_001", result)
    assert body["opening_message"] is None
    assert body["blocked_actions"] == ["CONTACT_NOW"]
    assert body["structured_explanation"]["verdict"] == "无法判断"
    assert body["structured_explanation"]["data_limits"]


def test_advice_yellow_offers_reschedule_opening(client):
    result = check(client, "cus_002", "2026-12-24T17:00:00+08:00", "Europe/Berlin")
    assert result["status"] == "YELLOW"
    body = advice(client, "cus_002", result)
    assert body["opening_message"]
    assert body["structured_explanation"]["verdict"] == "建议改期"


def test_advice_snapshot_echo_matches_history(client):
    result = check(client)
    body = advice(client, "cus_001", result)
    assert body["snapshot"]["rule_version"] == result["rule_version"]
    assert body["snapshot"]["evaluated_at"] == result["evaluated_at"]
    assert body["snapshot"]["data_quality"] == result["data_quality"]
    assert body["snapshot"]["is_demo"] == result["is_demo"]


def test_advice_degradation_names_ai_service(client):
    result = check(client)
    body = advice(client, "cus_001", result)
    assert body["generation_source"] == "TEMPLATE"
    assert body["degradation"]["is_degraded"] is True
    assert body["degradation"]["services_unavailable"] == ["AI_SERVICE"]
    assert body["degradation"]["reason"] == "AI_SERVICE_UNAVAILABLE"


def test_advice_never_rewrites_history(client):
    result = check(client)
    before = client.get("/api/customer/history", params={"customer_id": "cus_001"}).json()["data"]
    advice(client, "cus_001", result)
    after = client.get("/api/customer/history", params={"customer_id": "cus_001"}).json()["data"]
    assert before == after


def test_advice_explanation_dates_stay_inside_snapshot(client):
    result = check(client)
    body = advice(client, "cus_001", result)
    allowed = {result["scheduled_at"][:10], result["customer_local_datetime"][:10], result["china_local_datetime"][:10]}
    assert set(DATE.findall(body["explanation"])) <= allowed


@pytest.mark.parametrize("extra", [{"status": "BLUE"}, {"facts": {"holiday_status": "not_holiday"}}, {"reason_codes": []}, {"opening_message": "hi"}])
def test_advice_rejects_client_supplied_output_fields(client, extra):
    result = check(client)
    assert client.post("/api/advice/generate", json={"customer_id": "cus_001", "check_id": result["check_id"]} | extra).status_code == 422


def test_advice_missing_check_returns_404(client):
    assert client.post("/api/advice/generate", json={"customer_id": "cus_001", "check_id": "chk_missing"}).status_code == 404


def test_advice_cross_customer_check_returns_404(client):
    result = check(client)
    assert client.post("/api/advice/generate", json={"customer_id": "cus_002", "check_id": result["check_id"]}).status_code == 404


def _facts(**overrides):
    base = {
        "status": "BLUE",
        "scheduled_at": "2026-11-25T15:00:00+00:00",
        "customer_local_datetime": "2026-11-25T10:00:00-05:00",
        "china_local_datetime": "2026-11-25T23:00:00+08:00",
        "reasons": [],
        "reason_codes": [],
        "data_quality": "partial",
        "is_demo": True,
    }
    return base | overrides


def test_output_guard_rejects_status_change():
    assert "STATUS_CHANGED" in validate_output({"status": "RED", "explanation": "ok", "opening_message": None}, _facts())


def test_output_guard_rejects_invented_date():
    problems = validate_output({"status": "BLUE", "explanation": "请在 2027-01-01 联系", "opening_message": None}, _facts())
    assert problems == ["UNKNOWN_DATE_IN_TEXT"]


def test_output_guard_rejects_opening_for_blocked_status():
    problems = validate_output({"status": "RED", "explanation": "ok", "opening_message": "hi"}, _facts(status="RED"))
    assert problems == ["OPENING_FOR_BLOCKED_STATUS"]


def test_output_guard_accepts_clean_output():
    assert validate_output({"status": "BLUE", "explanation": "2026-11-25 上午可以联系", "opening_message": "hi"}, _facts()) == []


def test_feedback_is_evidence_only_and_echoes_status(client):
    result = check(client)
    body = client.post("/api/experience/feedback", json={"check_id": result["check_id"], "customer_id": "cus_001", "feedback_type": "TIMING_ACCURACY", "rating": "HELPFUL"}).json()["data"]
    assert body["evidence_only"] is True
    assert body["affects_history"] is False
    assert body["linked_status"] == result["status"]


def test_feedback_rejects_unknown_customer(client):
    response = client.post("/api/experience/feedback", json={"customer_id": "cus_missing", "feedback_type": "DATA_ISSUE", "rating": "NEUTRAL"})
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "CUSTOMER_NOT_FOUND"


def test_feedback_rejects_cross_customer_check(client):
    result = check(client)
    response = client.post("/api/experience/feedback", json={"check_id": result["check_id"], "customer_id": "cus_002", "feedback_type": "DATA_ISSUE", "rating": "NEUTRAL"})
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "CHECK_NOT_FOUND"


def test_feedback_does_not_mutate_snapshot(client):
    result = check(client)
    before = deepcopy(client.get("/api/customer/history", params={"customer_id": "cus_001"}).json()["data"])
    client.post("/api/experience/feedback", json={"check_id": result["check_id"], "customer_id": "cus_001", "feedback_type": "CONTACT_RESULT", "rating": "NOT_HELPFUL", "comment": "客户实际未回复"})
    after = client.get("/api/customer/history", params={"customer_id": "cus_001"}).json()["data"]
    assert before == after


@pytest.mark.parametrize("payload", [
    {"feedback_type": "CONTACT_RESULT", "rating": "HELPFUL", "extra": 1},
    {"feedback_type": "UNKNOWN_TYPE", "rating": "HELPFUL"},
    {"feedback_type": "CONTACT_RESULT", "rating": "GREAT"},
    {"check_id": "bad id!", "feedback_type": "CONTACT_RESULT", "rating": "HELPFUL"},
])
def test_feedback_rejects_invalid_requests(client, payload):
    assert client.post("/api/experience/feedback", json=payload).status_code == 422
