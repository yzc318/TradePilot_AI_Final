"""第 8 天（11/27）集中测试：T01–T18 联合验收的后端补充场景。

本文件只补现有测试尚未覆盖的验收点：
- T09 桥假「随后确认休假」状态迁移与历史不可变
- T11 YELLOW/RED 时 14 天无可用替代窗口的原因说明
- T16/T18 规则版本与假日版本可追溯、数据缺失不判无假日
- 历史、反馈、客户偏好与规则判断的一致性与可追溯性
"""

from copy import deepcopy
from datetime import date

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import select

from app.core.config import Settings
from app.core.models import HolidayCalendar, HolidayRecord, JudgmentHistory
from app.main import create_app


@pytest.fixture
def client(tmp_path):
    settings = Settings(_env_file=None, database_url=f"sqlite:///{(tmp_path / 'day8.db').as_posix()}", seed_demo_data=True)
    with TestClient(create_app(settings)) as instance:
        yield instance


def check(client, customer="cus_001", scheduled="2026-11-26T23:00:00+08:00", zone="America/New_York", **extra):
    response = client.post("/api/customer/time-check", json={
        "customer_id": customer, "scheduled_at": scheduled,
        "source_timezone": "Asia/Shanghai", "customer_timezone": zone,
    } | extra)
    assert response.status_code == 200, response.text
    return response.json()["data"]


def add_note(client, outcome, scope="ALL", verified=True, customer="cus_002", text="第8天验收备注"):
    response = client.post("/api/customer/memory", params={"customer_id": customer}, json={
        "note_text": text, "note_scope": scope, "note_outcome": outcome, "verified": verified,
    })
    assert response.status_code == 200, response.text
    return response.json()["data"]


# ---------- T09 桥假随后确认：YELLOW -> RED，且旧快照不可变 ----------

def test_t09_bridge_day_then_confirmed_leave_turns_red(client):
    bridge_time = "2026-12-24T17:00:00+08:00"
    before = check(client, "cus_002", bridge_time, "Europe/Berlin")
    assert before["status"] == "YELLOW"
    assert "BRIDGE_DAY_UNCONFIRMED_LEAVE" in before["reason_codes"]

    add_note(client, "CONFIRMED_LEAVE", scope="DATE_RANGE:2026-12-24:2026-12-24", customer="cus_002")

    after = check(client, "cus_002", bridge_time, "Europe/Berlin")
    assert after["status"] == "RED"
    assert "CUSTOMER_CONFIRMED_LEAVE" in after["reason_codes"]

    with client.app.state.database.session_factory() as session:
        assert session.get(JudgmentHistory, before["check_id"]).result_snapshot["status"] == "YELLOW"
        assert session.get(JudgmentHistory, after["check_id"]).result_snapshot["status"] == "RED"


# ---------- T11 无可用替代窗口：reason 必须明确，AI 不得编造 ----------

def test_t11_red_with_incomplete_holiday_has_empty_windows_and_reason(client):
    with client.app.state.database.session_factory() as session:
        calendars = session.scalars(select(HolidayCalendar).where(
            HolidayCalendar.country_code == "US", HolidayCalendar.year == 2026
        )).all()
        assert calendars
        for calendar in calendars:
            coverage = dict(calendar.coverage or {})
            coverage["is_complete"] = False
            calendar.coverage = coverage
        session.commit()

    result = check(client)
    assert result["status"] == "RED"
    assert result["recommended_windows"] == []
    assert result["window_unavailable_reason"]
    assert "HOLIDAY_DATA_MISSING" in result["missing_data"]

    advice = client.post("/api/advice/generate", json={
        "customer_id": "cus_001", "check_id": result["check_id"],
    })
    assert advice.status_code == 200, advice.text
    body = advice.json()["data"]
    assert body["status"] == "RED"
    assert body["opening_message"] is None
    assert "CONTACT_NOW" in body["blocked_actions"]


def test_t11_yellow_window_reason_is_none_when_windows_exist(client):
    result = check(client, "cus_002", "2026-12-24T17:00:00+08:00", "Europe/Berlin")
    assert result["status"] == "YELLOW"
    assert result["recommended_windows"]
    assert result["window_unavailable_reason"] is None
    for window in result["recommended_windows"]:
        assert window["status"] == "BLUE"
        assert window["start_at"] < window["end_at"]
        assert window["customer_local_start"] < window["customer_local_end"]
        assert "reason_codes" in window and "evidence" in window


# ---------- T18 假日数据缺失不解释为「没有节假日」 ----------

def test_t18_missing_holiday_calendar_is_not_no_holiday(client):
    with client.app.state.database.session_factory() as session:
        calendars = session.scalars(select(HolidayCalendar).where(
            HolidayCalendar.country_code == "US", HolidayCalendar.year == 2028
        )).all()
        for calendar in calendars:
            session.delete(calendar)
        session.commit()

    result = check(client, scheduled="2028-11-23T23:00:00+08:00")
    assert result["status"] == "UNKNOWN"
    assert result["facts"]["holiday_status"] == "unknown"
    assert "HOLIDAY_DATA_MISSING" in result["missing_data"]
    assert "INSUFFICIENT_EVIDENCE" in result["reason_codes"]


# ---------- T16 版本可追溯：规则版本 / 假日版本 / 判断时间 ----------

def test_t16_history_snapshot_keeps_rule_and_calendar_versions(client):
    result = check(client)
    calendar = next(item for item in result["evidence"] if item["evidence_type"] == "HOLIDAY_CALENDAR")
    assert result["rule_version"]
    assert result["business_spec_version"]
    assert result["evaluated_at"].endswith("Z")
    assert result["facts"]["tzdata_version"]

    with client.app.state.database.session_factory() as session:
        row = session.get(JudgmentHistory, result["check_id"])
        assert row.result_snapshot == result
        assert row.rule_version == result["rule_version"]
        assert row.source_versions["holiday_calendar_version"] == calendar["version"]
        assert row.source_versions["tzdata_version"] == result["facts"]["tzdata_version"]
        assert row.evaluated_at == result["evaluated_at"]


# ---------- 历史 / 反馈 / 偏好 一致性与可追溯性 ----------

def test_history_page_matches_time_check_snapshot(client):
    first = check(client)
    second = check(client, scheduled="2026-11-25T23:00:00+08:00")
    page = client.get("/api/customer/history", params={"customer_id": "cus_001"}).json()["data"]
    assert page["total"] >= 2
    statuses = {item["check_id"]: item["status"] for item in page["items"]}
    assert statuses[first["check_id"]] == first["status"]
    assert statuses[second["check_id"]] == second["status"]

    paged = client.get("/api/customer/history", params={
        "customer_id": "cus_001", "page": 2, "page_size": 1,
    }).json()["data"]
    assert paged["page"] == 2 and paged["page_size"] == 1
    assert len(paged["items"]) <= 1


def test_feedback_links_status_without_mutating_history(client):
    result = check(client)
    before = deepcopy(result)
    response = client.post("/api/experience/feedback", json={
        "customer_id": "cus_001", "check_id": result["check_id"],
        "feedback_type": "TIMING_ACCURACY", "rating": "NOT_HELPFUL",
        "comment": "第8天验收反馈",
    })
    assert response.status_code == 200, response.text
    body = response.json()["data"]
    assert body["saved"] is True
    assert body["evidence_only"] is True
    assert body["affects_history"] is False
    assert body["linked_status"] == before["status"]

    with client.app.state.database.session_factory() as session:
        assert session.get(JudgmentHistory, result["check_id"]).result_snapshot == before


def test_verified_memory_note_is_traceable_in_evidence(client):
    note = add_note(client, "DO_NOT_CONTACT", scope="ALL", customer="cus_001")
    result = check(client)
    assert result["status"] == "RED"

    note_evidence = [item for item in result["evidence"] if item["evidence_type"] == "CUSTOMER_NOTE"]
    assert note_evidence
    assert note_evidence[0]["source_id"] == note["note_id"]
    assert note_evidence[0]["note_outcome"] == "DO_NOT_CONTACT"
    assert note_evidence[0]["verified_at"]

    sources = [item for item in result["data_sources"] if item["source_type"] == "CUSTOMER_NOTE"]
    assert sources and sources[0]["coverage_scope"] == "CUSTOMER"

    memory = client.get("/api/customer/memory", params={"customer_id": "cus_001"}).json()["data"]
    assert any(item["note_id"] == note["note_id"] for item in memory["customer_notes"])


def test_unverified_restriction_note_is_not_evidence_and_stays_unknown(client):
    normal_time = "2026-11-25T23:00:00+08:00"
    baseline = check(client, scheduled=normal_time)
    assert baseline["status"] == "BLUE"

    add_note(client, "DO_NOT_CONTACT", scope="ALL", verified=False, customer="cus_001")
    after = check(client, scheduled=normal_time)

    # 未核实的限制性备注不能当作强事实，也不能推断可联系，只能保守判 UNKNOWN
    assert after["status"] == "UNKNOWN"
    assert "CUSTOMER_NOTE_POLICY" in after["missing_data"]
    assert "CUSTOMER_DO_NOT_CONTACT" not in after["reason_codes"]
    assert not any(item["evidence_type"] == "CUSTOMER_NOTE" for item in after["evidence"])


# ---------- 错误可定位：日志带 error_code / path / request_id ----------

def test_failed_request_log_has_error_code_path_and_request_id(client, caplog):
    import logging

    with caplog.at_level(logging.WARNING, logger="tradepilot"):
        response = client.post("/api/customer/time-check", json={
            "customer_id": "cus_001",
            "scheduled_at": "not-a-time",
            "source_timezone": "Asia/Shanghai",
            "customer_timezone": "America/New_York",
        })

    assert response.status_code == 422
    request_id = response.headers["X-Request-ID"]
    assert response.json()["request_id"] == request_id

    matched = [
        record for record in caplog.records
        if record.getMessage() == "request_failed"
        and getattr(record, "request_id", None) == request_id
    ]
    assert matched, "失败请求应记录带同一 request_id 的 request_failed 日志"
    assert matched[0].error_code == "INVALID_DATETIME"
    assert matched[0].path == "/api/customer/time-check"
    assert matched[0].status_code == 422


def test_successful_request_log_has_path_and_request_id(client, caplog):
    import logging

    with caplog.at_level(logging.INFO, logger="tradepilot"):
        response = client.get("/api/customer/list")

    assert response.status_code == 200
    request_id = response.headers["X-Request-ID"]
    completed = [
        record for record in caplog.records
        if record.getMessage() == "request_completed"
        and getattr(record, "request_id", None) == request_id
    ]
    assert completed
    assert completed[0].path == "/api/customer/list"
    assert completed[0].status_code == 200


# ---------- 主流程四态可稳定演示 ----------

@pytest.mark.parametrize("customer,scheduled,zone,expected", [
    ("cus_001", "2026-11-25T23:00:00+08:00", "America/New_York", "BLUE"),
    ("cus_002", "2026-12-24T17:00:00+08:00", "Europe/Berlin", "YELLOW"),
    ("cus_001", "2026-11-26T23:00:00+08:00", "America/New_York", "RED"),
    ("cus_001", "2026-11-22T14:30:00+08:00", "America/New_York", "UNKNOWN"),
])
def test_four_status_demo_flow(client, customer, scheduled, zone, expected):
    result = check(client, customer, scheduled, zone)
    assert result["status"] == expected

    advice = client.post("/api/advice/generate", json={
        "customer_id": customer, "check_id": result["check_id"],
    })
    assert advice.status_code == 200, advice.text
    assert advice.json()["data"]["status"] == expected

    search = client.post("/api/experience/search", json={
        "query": "跨时区沟通时段", "limit": 5,
    })
    assert search.status_code == 200, search.text
    assert search.json()["data"]["degradation"]["is_degraded"] in (True, False)
