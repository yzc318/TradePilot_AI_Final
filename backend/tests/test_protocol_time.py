from datetime import datetime, timezone

import pytest
import tzdata
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import Settings
from app.core.models import JudgmentHistory
from app.main import create_app


@pytest.fixture
def settings(tmp_path):
    return Settings(_env_file=None, database_url=f"sqlite:///{(tmp_path / 'protocol_time.db').as_posix()}", seed_demo_data=True)


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings)) as instance:
        yield instance


def convert_payload(**changes):
    return {"local_datetime": "2026-11-22T14:30:00", "source_timezone": "Asia/Shanghai", "customer_timezone": "America/New_York"} | changes


def check_payload(**changes):
    return {"customer_id": "cus_001", "scheduled_at": "2026-11-22T14:30:00+08:00", "source_timezone": "Asia/Shanghai", "customer_timezone": "America/New_York"} | changes


def assert_error(response, code, field=None):
    assert response.status_code == 422
    body = response.json()
    assert set(body) == {"success", "data", "error", "request_id", "timestamp"}
    assert body["success"] is False and body["data"] is None
    assert body["error"]["code"] == code
    assert body["error"]["retryable"] is False
    assert body["request_id"] == response.headers["X-Request-ID"]
    assert body["timestamp"].endswith("Z")
    if field:
        assert body["error"]["details"]["field"] == field
    return body["error"]


def test_pdf_time_convert_example(client):
    response = client.post("/api/time/convert", json=convert_payload(), headers={"X-Request-ID": "convert_pdf"})
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"success", "data", "error", "request_id", "timestamp"}
    assert body["success"] is True and body["error"] is None
    assert body["request_id"] == "convert_pdf"
    result = body["data"]
    assert result["scheduled_at"] == "2026-11-22T14:30:00+08:00"
    assert result["customer_local_datetime"] == "2026-11-22T01:30:00-05:00"
    assert result["china_local_datetime"] == "2026-11-22T14:30:00+08:00"
    assert result["utc_datetime"] == "2026-11-22T06:30:00Z"
    assert result["day_offset"] == 0
    assert result["tzdata_version"] == tzdata.__version__
    assert "status" not in result


@pytest.mark.parametrize("zone,wall", [("America/New_York", "2026-03-08T02:30:00"), ("Europe/Berlin", "2026-03-29T02:30:00")])
@pytest.mark.parametrize("offset", [None, "+00:00"])
def test_nonexistent_time_never_corrected(client, zone, wall, offset):
    response = client.post("/api/time/convert", json=convert_payload(source_timezone=zone, local_datetime=wall, selected_utc_offset=offset))
    assert_error(response, "DST_NONEXISTENT_TIME", "local_datetime")


@pytest.mark.parametrize("zone,wall,offsets", [("America/New_York", "2026-11-01T01:30:00", ["-04:00", "-05:00"]), ("Europe/Berlin", "2026-10-25T02:30:00", ["+02:00", "+01:00"])])
def test_ambiguous_time_returns_candidates_and_requires_selection(client, zone, wall, offsets):
    payload = convert_payload(source_timezone=zone, customer_timezone=zone, local_datetime=wall)
    error = assert_error(client.post("/api/time/convert", json=payload), "DST_AMBIGUOUS_TIME", "selected_utc_offset")
    assert error["details"]["candidate_offsets"] == offsets
    results = []
    for fold, offset in enumerate(offsets):
        response = client.post("/api/time/convert", json=payload | {"selected_utc_offset": offset})
        assert response.status_code == 200
        result = response.json()["data"]
        assert result["scheduled_at"] == wall + offset
        assert result["customer_local_time_fold"] == fold
        results.append(datetime.fromisoformat(result["utc_datetime"]))
    assert (results[1] - results[0]).total_seconds() == 3600
    assert_error(client.post("/api/time/convert", json=payload | {"selected_utc_offset": "+00:00"}), "OFFSET_MISMATCH", "selected_utc_offset")


@pytest.mark.parametrize("changes,code,field", [
    ({"local_datetime": "2026-02-30T14:30:00"}, "INVALID_DATETIME", "local_datetime"),
    ({"local_datetime": "2026-11-22T14:30:00+08:00"}, "INVALID_DATETIME", "local_datetime"),
    ({"local_datetime": "2026-11-22T14:30"}, "INVALID_DATETIME", "local_datetime"),
    ({"customer_timezone": "../UTC"}, "INVALID_TIMEZONE", "customer_timezone"),
    ({"source_timezone": "Unknown/Zone"}, "INVALID_TIMEZONE", "source_timezone"),
    ({"selected_utc_offset": "-00:00"}, "INVALID_DATETIME", "selected_utc_offset"),
    ({"selected_utc_offset": "+24:00"}, "INVALID_DATETIME", "selected_utc_offset"),
    ({"selected_utc_offset": "08:00"}, "INVALID_DATETIME", "selected_utc_offset"),
    ({"selected_utc_offset": "+09:00"}, "OFFSET_MISMATCH", "selected_utc_offset"),
    ({"local_datetime": "0001-01-01T00:00:00", "source_timezone": "Asia/Shanghai"}, "INVALID_DATETIME", "local_datetime"),
    ({"local_datetime": "9999-12-31T23:30:00", "source_timezone": "UTC", "customer_timezone": "Asia/Tokyo"}, "INVALID_DATETIME", "local_datetime"),
])
def test_convert_invalid_inputs(client, changes, code, field):
    assert_error(client.post("/api/time/convert", json=convert_payload(**changes)), code, field)


@pytest.mark.parametrize("zone,wall,expected,day_offset", [
    ("America/New_York", "2026-01-01T00:30:00", "2025-12-31T11:30:00-05:00", -1),
    ("Asia/Tokyo", "2026-12-31T23:30:00", "2027-01-01T00:30:00+09:00", 1),
    ("Europe/Berlin", "2026-07-01T14:30:00", "2026-07-01T08:30:00+02:00", 0),
])
def test_cross_year_and_country_cases(client, zone, wall, expected, day_offset):
    response = client.post("/api/time/convert", json=convert_payload(local_datetime=wall, customer_timezone=zone))
    assert response.status_code == 200
    result = response.json()["data"]
    assert result["customer_local_datetime"] == expected
    assert result["day_offset"] == day_offset
    assert datetime.fromisoformat(result["scheduled_at"]).astimezone(timezone.utc) == datetime.fromisoformat(result["utc_datetime"])


def test_day_offset_relative_to_input_not_china_date(client):
    result = client.post("/api/time/convert", json=convert_payload(local_datetime="2026-11-22T23:30:00", source_timezone="America/New_York", customer_timezone="Asia/Tokyo")).json()["data"]
    assert result["day_offset"] == 1
    assert result["china_local_datetime"].startswith("2026-11-23")


def test_convert_microseconds_round_trip(client):
    result = client.post("/api/time/convert", json=convert_payload(local_datetime="2026-11-22T14:30:45.123456")).json()["data"]
    assert result["scheduled_at"].endswith("45.123456+08:00")
    assert result["customer_local_datetime"].endswith("45.123456-05:00")


def test_convert_then_check_and_history(client):
    converted = client.post("/api/time/convert", json=convert_payload()).json()["data"]
    response = client.post("/api/customer/time-check", json=check_payload(scheduled_at=converted["scheduled_at"]))
    assert response.status_code == 200
    result = response.json()["data"]
    assert result["customer_local_datetime"] == converted["customer_local_datetime"]
    assert result["china_local_datetime"] == converted["china_local_datetime"]
    assert result["check_id"].startswith("chk_")
    assert result["engine_ready"] is True and result["status"] == "UNKNOWN"
    assert result["evaluation_stage"] == "FULL_RULES"
    assert result["data_sources"][0]["tzdata_version"] == tzdata.__version__
    assert {"reasons", "reason_codes", "missing_data", "degradation", "country_code", "region_code", "city_code"} <= result.keys()
    assert not {"timezone", "local_datetime", "concern", "checked_at"} & result.keys()
    history = client.get("/api/customer/history", params={"customer_id": "cus_001"}).json()["data"]
    assert history["total"] == 1 and history["items"][0] == result


def test_history_immutable_and_restart(settings):
    with TestClient(create_app(settings)) as first:
        old = first.post("/api/customer/time-check", json=check_payload()).json()["data"]
        first.patch("/api/customer/cus_001", json={"name": "改变后的姓名", "customer_notes": "未经核实的备注"})
        new = first.post("/api/customer/time-check", json=check_payload()).json()["data"]
        assert old["check_id"] != new["check_id"]
        with first.app.state.database.session_factory() as session:
            row = session.get(JudgmentHistory, old["check_id"])
            assert row.customer_snapshot["name"] == "Michael Brown"
            assert row.source_versions["tzdata_version"] == tzdata.__version__
            assert row.source_versions["holiday_calendar_version"] == "2026.2"
            assert row.source_versions["holiday_calendars"]
    with TestClient(create_app(settings)) as second:
        history = second.get("/api/customer/history", params={"customer_id": "cus_001", "page_size": 1}).json()["data"]
        assert history["total"] == 2 and history["items"] == [new]
        page2 = second.get("/api/customer/history", params={"customer_id": "cus_001", "page": 2, "page_size": 1}).json()["data"]
        assert page2["items"] == [old]


def test_delete_customer_preserves_snapshot(client):
    result = client.post("/api/customer/time-check", json=check_payload()).json()["data"]
    assert client.delete("/api/customer/cus_001").status_code == 200
    with client.app.state.database.session_factory() as session:
        row = session.get(JudgmentHistory, result["check_id"])
        assert row.customer_id is None
        assert row.customer_snapshot["customer_id"] == "cus_001"
        assert row.result_snapshot == result


@pytest.mark.parametrize("risk", ["AVOID_DISTURBANCE", "AVOID_DELAY"])
def test_context_never_changes_time_or_status(client, risk):
    result = client.post("/api/customer/time-check", json=check_payload(context={"channel": "EMAIL", "purpose": "FOLLOW_UP", "risk_mode": risk}, deadline_at="2026-11-23T12:00:00+08:00")).json()["data"]
    assert result["context"]["risk_mode"] == risk
    assert result["status"] == "UNKNOWN"
    assert result["customer_local_datetime"] == "2026-11-22T01:30:00-05:00"


@pytest.mark.parametrize("extra", [{"status": "BLUE"}, {"tenant_id": "attacker"}, {"evidence": [{"verified": True}]}, {"working_hours": {"start": "09:00"}}])
def test_client_cannot_submit_trusted_facts(client, extra):
    assert_error(client.post("/api/customer/time-check", json=check_payload(**extra)), "VALIDATION_ERROR")


def test_bad_context_with_legacy_concern_not_500(client):
    assert_error(client.post("/api/customer/time-check", json=check_payload(context=42, concern="avoid_delay")), "VALIDATION_ERROR")


def test_invalid_request_not_saved(client):
    assert_error(client.post("/api/customer/time-check", json=check_payload(source_timezone="America/New_York")), "OFFSET_MISMATCH", "scheduled_at")
    history = client.get("/api/customer/history", params={"customer_id": "cus_001"}).json()["data"]
    assert history["total"] == 0


def test_protocol_openapi_is_canonical(client):
    schema = client.get("/openapi.json").json()
    assert {"/api/time/convert", "/api/customer/time-check", "/api/customer/history"} <= schema["paths"].keys()
    request = schema["components"]["schemas"]["TimeCheckRequest"]["properties"]
    assert {"customer_timezone", "deadline_at", "context"} <= request.keys()
    assert "timezone" not in request and "concern" not in request
    for path, method in [("/api/time/convert", "post"), ("/api/customer/time-check", "post"), ("/api/customer/list", "get")]:
        name = schema["paths"][path][method]["responses"]["200"]["content"]["application/json"]["schema"]["$ref"].split("/")[-1]
        assert set(schema["components"]["schemas"][name]["properties"]) == {"success", "data", "error", "request_id", "timestamp"}
    assert {"/api/advice/generate", "/api/experience/search", "/api/experience/feedback", "/api/customer/memory"} <= schema["paths"].keys()
