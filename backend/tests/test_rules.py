from fastapi.testclient import TestClient
import pytest

from app.core.config import Settings
from app.main import create_app
from app.rules.reason_codes import ALL_REASON_CODES


@pytest.fixture
def client(tmp_path):
    settings = Settings(_env_file=None, database_url=f"sqlite:///{(tmp_path / 'rules.db').as_posix()}", seed_demo_data=True)
    with TestClient(create_app(settings)) as instance:
        yield instance


def check(client, customer_id, scheduled_at, timezone, **extra):
    payload = {"customer_id": customer_id, "scheduled_at": scheduled_at, "source_timezone": "Asia/Shanghai", "customer_timezone": timezone} | extra
    response = client.post("/api/customer/time-check", json=payload)
    assert response.status_code == 200, response.text
    return response.json()["data"]


def trusted_country_fixture(client):
    from sqlalchemy import select
    from app.core.models import HolidayCalendar, RegionConfig

    with client.app.state.database.session_factory() as session:
        config = session.scalar(select(RegionConfig).where(RegionConfig.region_code == "US"))
        config.data_version = "test-verified-1"
        config.coverage = {"scope": "COUNTRY"}
        config.verified_at = "2026-11-23T00:00:00Z"
        calendar = session.scalar(select(HolidayCalendar).where(HolidayCalendar.country_code == "US", HolidayCalendar.region_code.is_(None), HolidayCalendar.year == 2026))
        calendar.data_source = "test_verified_fixture"
        calendar.coverage = {"scope": "COUNTRY", "jurisdiction": "US", "is_complete": True}
        calendar.verified_at = "2026-11-23T00:00:00Z"
        session.commit()


def test_official_holiday_is_red(client):
    result = check(client, "cus_001", "2026-11-26T23:00:00+08:00", "America/New_York")
    assert result["status"] == "RED"
    assert "OFFICIAL_PUBLIC_HOLIDAY" in result["reason_codes"]
    assert result["data_quality"] == "partial"
    assert "DEMO_DATA_NOT_VERIFIED" in result["missing_data"]
    assert result["facts"]["holiday_status"] == "holiday"
    assert result["recommended_windows"]
    assert result["window_unavailable_reason"] is None


def test_confirmed_leave_is_red(client):
    result = check(client, "cus_002", "2026-11-24T17:00:00+08:00", "Europe/Berlin")
    assert result["status"] == "RED"
    assert "CUSTOMER_CONFIRMED_LEAVE" in result["reason_codes"]
    assert any(item["evidence_type"] == "CUSTOMER_NOTE" for item in result["evidence"])


def test_bridge_day_is_yellow_with_windows(client):
    result = check(client, "cus_002", "2026-12-24T17:00:00+08:00", "Europe/Berlin")
    assert result["status"] == "YELLOW"
    assert "BRIDGE_DAY_UNCONFIRMED_LEAVE" in result["reason_codes"]
    assert result["recommended_windows"]
    first = result["recommended_windows"][0]
    assert first["status"] == "BLUE"
    assert first["customer_local_start"].startswith("2026-12-28T09:00:00")


def test_business_hours_is_blue(client):
    result = check(client, "cus_003", "2026-11-25T09:00:00+08:00", "Asia/Tokyo")
    assert result["status"] == "BLUE"
    assert "INSIDE_BUSINESS_HOURS" in result["reason_codes"]
    assert result["recommended_windows"] == []
    assert result["data_quality"] == "partial"
    assert "DEMO_DATA_NOT_VERIFIED" in result["missing_data"]


def test_weekend_note_allows_contact_is_blue(client):
    result = check(client, "cus_003", "2026-11-28T09:00:00+08:00", "Asia/Tokyo")
    assert result["status"] == "BLUE"
    assert "CUSTOMER_NOTE_ALLOWS_CONTACT" in result["reason_codes"]
    assert "LOCAL_WEEKEND" in result["reason_codes"]


def test_weekend_without_note_is_unknown(client):
    result = check(client, "cus_001", "2026-11-22T14:30:00+08:00", "America/New_York")
    assert result["status"] == "UNKNOWN"
    assert "CUSTOMER_NOTE_MISSING" in result["reason_codes"]
    assert "LOCAL_WEEKEND" in result["reason_codes"]
    # UNKNOWN 不再只给一句“无法判断”：仍要给出可执行的工作日候选窗口。
    assert result["recommended_windows"]
    for window in result["recommended_windows"]:
        assert window["status"] == "BLUE"
        assert not window["customer_local_start"].startswith("2026-11-22")


def test_region_falls_back_to_country_and_records_scope(client):
    trusted_country_fixture(client)
    payload = {"name": "无州客户", "company": "Fallback Co", "country": "美国", "country_code": "US", "customer_timezone": "America/New_York"}
    customer_id = client.post("/api/customer", json=payload).json()["data"]["customer_id"]
    result = check(client, customer_id, "2026-11-25T23:00:00+08:00", "America/New_York")
    assert result["facts"]["coverage_scope"] == "COUNTRY"
    assert result["status"] == "BLUE"


def test_missing_region_config_returns_unknown(client):
    with client.app.state.database.session_factory() as session:
        from sqlalchemy import delete
        from app.core.models import RegionConfig
        session.execute(delete(RegionConfig))
        session.commit()
    result = check(client, "cus_001", "2026-11-25T23:00:00+08:00", "America/New_York")
    assert result["status"] == "UNKNOWN"
    assert "REGION_MAPPING_INCOMPLETE" in result["reason_codes"]
    assert "REGION_CONFIG_MISSING" in result["missing_data"]


def test_red_keeps_partial_quality_when_city_data_missing(client):
    trusted_country_fixture(client)
    payload = {"name": "缺城市客户", "company": "Partial Co", "country": "美国", "country_code": "US", "city_code": "US-NY-NYC", "customer_timezone": "America/New_York"}
    customer_id = client.post("/api/customer", json=payload).json()["data"]["customer_id"]
    client.post("/api/customer/memory", params={"customer_id": customer_id}, json={"note_text": "客户明确要求该时段不要联系", "note_scope": "ALL", "note_outcome": "DO_NOT_CONTACT", "verified": True})
    result = check(client, customer_id, "2026-11-25T23:00:00+08:00", "America/New_York")
    assert result["status"] == "RED"
    assert result["data_quality"] == "partial"
    assert "CITY_HOLIDAY_DATA" in result["missing_data"]
    assert "RED_PARTIAL" != result["status"]


def test_unknown_calendar_year_is_not_blue(client):
    result = check(client, "cus_001", "2028-11-23T23:00:00+08:00", "America/New_York")
    assert result["status"] == "UNKNOWN"
    assert "HOLIDAY_DATA_MISSING" in result["reason_codes"]
    assert "HOLIDAY_DATA_MISSING" in result["missing_data"]


def test_all_reason_codes_are_registered(client):
    cases = [
        ("cus_001", "2026-11-26T23:00:00+08:00", "America/New_York"),
        ("cus_002", "2026-11-24T17:00:00+08:00", "Europe/Berlin"),
        ("cus_002", "2026-12-24T17:00:00+08:00", "Europe/Berlin"),
        ("cus_003", "2026-11-25T09:00:00+08:00", "Asia/Tokyo"),
        ("cus_001", "2026-11-22T14:30:00+08:00", "America/New_York"),
    ]
    for customer_id, scheduled_at, timezone in cases:
        result = check(client, customer_id, scheduled_at, timezone)
        assert set(result["reason_codes"]) <= ALL_REASON_CODES
        assert result["reason_codes"]
        assert result["reasons"]


def test_advice_reads_server_snapshot_without_changing_status(client):
    result = check(client, "cus_001", "2026-11-26T23:00:00+08:00", "America/New_York")
    response = client.post("/api/advice/generate", json={"customer_id": "cus_001", "check_id": result["check_id"], "language": "zh-CN", "channel": "EMAIL", "purpose": "FOLLOW_UP"})
    assert response.status_code == 200
    advice = response.json()["data"]
    assert advice["status"] == "RED"
    assert advice["opening_message"] is None
    assert advice["generation_source"] == "TEMPLATE"
    assert advice["degradation"]["is_degraded"] is True
    assert advice["degradation"]["services_unavailable"] == ["AI_SERVICE"]
    assert client.post("/api/advice/generate", json={"customer_id": "cus_001", "check_id": "chk_missing"}).status_code == 404


def test_advice_blue_gets_template_opening(client):
    result = check(client, "cus_003", "2026-11-25T09:00:00+08:00", "Asia/Tokyo")
    advice = client.post("/api/advice/generate", json={"customer_id": "cus_003", "check_id": result["check_id"], "language": "zh-CN"}).json()["data"]
    assert advice["status"] == "BLUE"
    assert advice["opening_message"]
    assert "田中健太" in advice["opening_message"]


def test_experience_search_never_claims_official_evidence(client):
    response = client.post("/api/experience/search", json={"query": "德国客户沟通时段偏好", "country_code": "DE", "limit": 5})
    assert response.status_code == 200
    body = response.json()["data"]
    assert body["items"]
    assert all(item["source_type"] == "DEMO_REFERENCE" and item["is_demo"] is True and item["source_url"] is None and item["reliability"] == "UNVERIFIED" for item in body["items"])
    assert body["degradation"]["is_degraded"] is True
    assert body["degradation"]["services_unavailable"] == ["ZHIHU_SEARCH"]
    assert body["degradation"]["reason"] == "ZHIHU_NOT_CONFIGURED"


def test_feedback_is_stored_without_touching_history(client):
    result = check(client, "cus_003", "2026-11-25T09:00:00+08:00", "Asia/Tokyo")
    response = client.post("/api/experience/feedback", json={"check_id": result["check_id"], "customer_id": "cus_003", "feedback_type": "CONTACT_RESULT", "rating": "HELPFUL", "comment": "演示反馈", "occurred_at": "2026-11-25T10:00:00+08:00"})
    assert response.status_code == 200
    body = response.json()["data"]
    assert body["saved"] is True and body["feedback_id"].startswith("fb_")
    history = client.get("/api/customer/history", params={"customer_id": "cus_003"}).json()["data"]
    assert history["items"][0]["status"] == result["status"]


def test_memory_endpoint_exposes_structured_notes(client):
    body = client.get("/api/customer/memory", params={"customer_id": "cus_002"}).json()["data"]
    assert body["customer_notes"][0]["note_outcome"] == "CONFIRMED_LEAVE"
    assert body["working_hours"] == [{"start": "09:00", "end": "17:00"}]
    assert body["weekend_days"] == ["SATURDAY", "SUNDAY"]
    assert body["data_quality"] == "partial"
    assert "DEMO_DATA_NOT_VERIFIED" in body["missing_data"]


def test_memory_write_validates_scope(client):
    response = client.post("/api/customer/memory", params={"customer_id": "cus_001"}, json={"note_text": "备注", "note_scope": "SOMETIMES", "note_outcome": "ALLOWS_CONTACT"})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
