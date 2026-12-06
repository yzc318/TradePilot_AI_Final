from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from fastapi.testclient import TestClient
from sqlalchemy import func, inspect, select, text

from app.core.config import ROOT, Settings
from app.core.database import Database
from app.core.models import Base, Customer, HolidayCalendar, HolidayRecord, JudgmentHistory, RegionConfig
from app.main import create_app


@pytest.fixture
def settings(tmp_path):
    return Settings(_env_file=None, database_url=f"sqlite:///{(tmp_path / 'test.db').as_posix()}", seed_demo_data=True)


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings)) as instance:
        yield instance


@pytest.fixture
def customer_payload():
    return {"name": "测试客户", "company": "测试公司", "country": "美国 · 纽约", "country_code": "US", "region_code": "US-NY", "timezone": "America/New_York"}


@pytest.fixture
def timing_payload():
    return {"customer_id": "cus_001", "scheduled_at": "2026-11-20T14:30:00+08:00", "timezone": "America/New_York", "source_timezone": "Asia/Shanghai"}


def test_health_and_ready(client):
    assert client.get("/health").json()["data"]["status"] == "ok"
    assert client.get("/health").json()["data"]["rule_version"].startswith("ruleset-")
    assert client.get("/ready").json()["data"]["migration"] == "0010"
    assert client.get("/ready").json()["data"]["rule_engine_ready"] is True


def test_customer_list_wrapped_and_demo(client):
    response = client.get("/api/customer/list")
    body = response.json()
    assert body["success"] is True
    assert body["error"] is None
    assert body["request_id"] == response.headers["X-Request-ID"]
    items = body["data"]["items"]
    assert {row["customer_id"] for row in items} == {"cus_001", "cus_002", "cus_003"}
    assert all(row["is_demo"] and row["data_source"] == "frontend_demo" for row in items)
    assert all(row["customer_notes"] == "" for row in items)


def test_customer_crud(client, customer_payload):
    response = client.post("/api/customer", json=customer_payload)
    assert response.status_code == 200
    row = response.json()["data"]
    assert response.json()["success"] is True
    assert row["customer_id"].startswith("cus_")
    assert row["is_demo"] is False
    url = f"/api/customer/{row['customer_id']}"
    assert client.get(url).json()["data"]["name"] == "测试客户"
    response = client.patch(url, json={"name": "修改名称", "customer_notes": "周末是否可联系待确认"})
    assert response.json()["data"]["note_updated_at"] is not None
    assert response.json()["data"]["name"] == "修改名称"
    replacement = customer_payload | {"name": "完整替换"}
    assert client.put(url, json=replacement).json()["data"]["customer_notes"] == ""
    assert client.delete(url).json()["data"]["deleted"] is True
    assert client.get(url).status_code == 404


@pytest.mark.parametrize("patch", [{"name": ""}, {"name": "   "}, {"country_code": "GB"}, {"timezone": "not-a-zone"}, {"timezone": "Europe/Berlin"}, {"country_code": "DE"}, {"id": "attacker"}, {"is_demo": False}, {"working_hours": {}}])
def test_invalid_create(client, customer_payload, patch):
    response = client.post("/api/customer", json=customer_payload | patch)
    assert response.status_code == 422
    body = response.json()
    assert body["success"] is False
    assert body["data"] is None
    expected_code = "INVALID_TIMEZONE" if patch.get("timezone") == "not-a-zone" else "VALIDATION_ERROR"
    assert body["error"]["code"] == expected_code
    assert body["request_id"] == response.headers["X-Request-ID"]


@pytest.mark.parametrize("patch", [{},  {"name": None}, {"customer_notes": None}, {"timezone": "Asia/Tokyo"}, {"country_code": "DE"}, {"is_demo": False}, {"name": " "}])
def test_invalid_patch(client, patch):
    response = client.patch("/api/customer/cus_001", json=patch)
    assert response.status_code == 422


def test_partial_region_clear_and_valid_country_update(client):
    response = client.patch("/api/customer/cus_001", json={"country": "德国", "country_code": "DE", "timezone": "Europe/Berlin", "region_code": None})
    assert response.status_code == 200
    assert response.json()["data"]["region_code"] is None


def test_missing_customer_is_404(client, timing_payload):
    for response in [client.get("/api/customer/no_such_id"), client.delete("/api/customer/no_such_id"), client.post("/api/customer/time-check", json=timing_payload | {"customer_id": "no_such_id"})]:
        assert response.status_code == 404
        body = response.json()
        assert body["success"] is False
        assert body["data"] is None
        assert body["error"]["code"] == "CUSTOMER_NOT_FOUND"
        assert body["request_id"] == response.headers["X-Request-ID"]


def test_outside_business_hours_is_yellow(client, timing_payload):
    response = client.post("/api/customer/time-check", json=timing_payload)
    assert response.status_code == 200
    result = response.json()["data"]
    assert result["status"] == "YELLOW"
    assert result["engine_ready"] is True
    assert result["evaluation_stage"] == "FULL_RULES"
    assert result["customer_local_datetime"] == "2026-11-20T01:30:00-05:00"
    assert "OUTSIDE_BUSINESS_HOURS" in result["reason_codes"]
    assert "CUSTOMER_NOTE_MISSING" not in result["reason_codes"]
    assert "CUSTOMER_NOTE_POLICY" not in result["missing_data"]
    assert result["data_quality"] == "partial"
    assert result["recommended_windows"]
    assert result["window_unavailable_reason"] is None
    assert result["evidence"][0]["evidence_type"] == "TIMEZONE_DATABASE"
    assert result["evidence"][0]["source_priority"] == "IANA_TZDATA"
    assert result["evidence"][0]["source_id"]
    assert result["evidence"][0]["iana_version"]
    assert any(item["evidence_type"] == "HOLIDAY_CALENDAR" for item in result["evidence"])
    assert result["advice"] is None
    assert result["facts"]["holiday_status"] == "not_holiday"
    assert result["facts"]["working_hours"] == {"start": "09:00", "end": "17:00"}
    assert result["facts"]["is_weekend"] is False
    assert result["facts"]["utc_offset_minutes"] == -300
    assert result["facts"]["is_daylight_saving"] is False
    assert result["facts"]["tzdata_version"]
    assert result["facts"]["utc_datetime"].endswith("Z")
    assert "+00:00" not in result["facts"]["utc_datetime"]
    assert result["context"] is None


@pytest.mark.parametrize(
    "patch,expected_code",
    [
        ({"scheduled_at": "2026-11-20T14:30:00"}, "INVALID_DATETIME"),
        ({"scheduled_at": "2026-11-20"}, "INVALID_DATETIME"),
        ({"scheduled_at": 1795156200}, "INVALID_DATETIME"),
        ({"scheduled_at": "2026-02-30T14:30:00+08:00"}, "INVALID_DATETIME"),
        ({"scheduled_at": "2026-11-20T14:30:00Z"}, "OFFSET_MISMATCH"),
        ({"timezone": "Asia/Tokyo"}, "TIMEZONE_CONFLICT"),
        ({"timezone": "America/Unknown"}, "INVALID_TIMEZONE"),
        ({"source_timezone": "Bad/Zone"}, "INVALID_TIMEZONE"),
        ({"concern": "urgent"}, "VALIDATION_ERROR"),
        ({"unexpected": 1}, "VALIDATION_ERROR"),
    ],
)
def test_invalid_time_is_422_not_unknown(client, timing_payload, patch, expected_code):
    response = client.post("/api/customer/time-check", json=timing_payload | patch)
    assert response.status_code == 422
    body = response.json()
    assert body["success"] is False
    assert body["data"] is None
    assert body["error"]["code"] == expected_code
    assert body["request_id"] == response.headers["X-Request-ID"]
    if expected_code == "TIMEZONE_CONFLICT":
        assert "errors" not in body["error"]["details"]
        assert body["error"]["details"]["field"] == "customer_timezone"
    else:
        assert body["error"]["details"]["errors"]


@pytest.mark.parametrize(
    "concern,risk_mode",
    [("avoid_disturbance", "AVOID_DISTURBANCE"), ("avoid_delay", "AVOID_DELAY")],
)
def test_concern_does_not_override_scaffold(client, timing_payload, concern, risk_mode):
    result = client.post("/api/customer/time-check", json=timing_payload | {"concern": concern}).json()["data"]
    assert result["status"] == "YELLOW"
    assert result["context"]["risk_mode"] == risk_mode


def test_restart_persists_updates_and_deletion(settings, customer_payload):
    with TestClient(create_app(settings)) as first:
        customer_id = first.post("/api/customer", json=customer_payload).json()["data"]["customer_id"]
        first.patch(f"/api/customer/{customer_id}", json={"name": "持久化名称"})
        first.delete("/api/customer/cus_002")
    with TestClient(create_app(settings)) as second:
        assert second.get(f"/api/customer/{customer_id}").json()["data"]["name"] == "持久化名称"
        assert second.get("/api/customer/cus_002").status_code == 404
        assert len(second.get("/api/customer/list").json()["data"]["items"]) == 3


def test_seeded_official_data_is_labeled_demo(client):
    with client.app.state.database.session_factory() as session:
        assert session.scalar(select(func.count()).select_from(JudgmentHistory)) == 0
        calendars = session.scalars(select(HolidayCalendar)).all()
        assert calendars
        assert {row.data_source for row in calendars} == {"demo_seed"}
        assert all(row.verified_at is None and row.source_url for row in calendars)
        assert session.scalar(select(func.count()).select_from(HolidayRecord)) > 0
        assert session.scalar(select(func.count()).select_from(RegionConfig)) > 0


def test_cors_origin_and_preflight(client):
    headers = {"Origin": "http://localhost:5173", "Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "content-type"}
    response = client.options("/api/customer/time-check", headers=headers)
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
    response = client.get("/api/customer/list", headers={"Origin": "https://untrusted.example"})
    assert "access-control-allow-origin" not in response.headers


def test_request_id_and_no_sensitive_error_input(client, customer_payload):
    response = client.get("/health", headers={"X-Request-ID": "test_request_1"})
    assert response.headers["X-Request-ID"] == "test_request_1"
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    response = client.post("/api/customer", json=customer_payload | {"private_secret": "do-not-echo"})
    assert "do-not-echo" not in response.text
    body = response.json()
    assert body["success"] is False
    assert body["data"] is None
    assert body["request_id"] == response.headers["X-Request-ID"]


def test_openapi_has_wrapped_customer_schema(client):
    spec = client.get("/openapi.json").json()
    assert "/api/customer/time-check" in spec["paths"]
    schema = spec["paths"]["/api/customer/list"]["get"]["responses"]["200"]["content"]["application/json"]["schema"]
    assert "$ref" in schema


def test_no_seed_when_disabled(settings):
    settings.seed_demo_data = False
    with TestClient(create_app(settings)) as client:
        assert client.get("/api/customer/list").json()["data"]["items"] == []


def test_optional_api_key_and_cors_preflight(settings):
    settings.api_key = "test-key-with-at-least-24-characters"
    with TestClient(create_app(settings)) as client:
        assert client.get("/health").status_code == 200
        assert client.get("/api/customer/list").status_code == 401
        assert client.get("/api/customer/list", headers={"X-API-Key": settings.api_key.get_secret_value()}).status_code == 200
        assert client.options("/api/customer/list", headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"}).status_code == 200


def test_non_ascii_api_key_rejected_without_internal_error(settings):
    settings.api_key = "test-key-with-at-least-24-characters"
    with TestClient(create_app(settings)) as client:
        response = client.get("/api/customer/list", headers=[(b"X-API-Key", b"\xff")])
        assert response.status_code == 401


def test_database_path_works_from_different_directory(settings, monkeypatch, tmp_path):
    from sqlalchemy.engine import make_url
    database_path = Path(make_url(settings.database_url).database)
    other = tmp_path / "other-directory"
    other.mkdir()
    monkeypatch.chdir(other)
    with TestClient(create_app(settings)) as client:
        assert client.get("/ready").status_code == 200
        with client.app.state.database.engine.connect() as connection:
            rows = connection.execute(text("PRAGMA database_list")).all()
            actual = next(row[2] for row in rows if row[1] == "main")
        assert Path(actual).resolve() == database_path.resolve()
        assert database_path.exists()


def test_settings_fail_fast(tmp_path):
    for values in [{"database_url": "sqlite:///:memory:"}, {"database_url": "postgresql://example/db"}, {"cors_origins": ["*"]}, {"app_env": "production"}, {"host": "8.8.8.8"}]:
        with pytest.raises(ValueError):
            Settings(_env_file=None, **values)


def test_migration_matches_models_and_is_reversible(tmp_path):
    database = Database(f"sqlite:///{(tmp_path / 'migration.db').as_posix()}")
    cfg = Config(str(ROOT / "alembic.ini"))
    try:
        with database.engine.begin() as connection:
            cfg.attributes["connection"] = connection
            command.upgrade(cfg, "head")
            assert connection.execute(text("PRAGMA foreign_keys")).scalar_one() == 1
            context = MigrationContext.configure(connection)
            assert compare_metadata(context, Base.metadata) == []
            inspector = inspect(connection)
            for table in Base.metadata.sorted_tables:
                expected = {constraint.name for constraint in table.constraints if constraint.__class__.__name__ == "CheckConstraint"}
                actual = {constraint["name"] for constraint in inspector.get_check_constraints(table.name)}
                assert actual == expected
            command.downgrade(cfg, "base")
            assert not inspect(connection).has_table("customers")
            command.upgrade(cfg, "head")
            assert inspect(connection).has_table("customers")
    finally:
        database.dispose()


def test_time_conversion_summer_dst(client, timing_payload):
    result = client.post(
        "/api/customer/time-check",
        json=timing_payload | {"scheduled_at": "2026-07-01T14:30:00+08:00"},
    ).json()["data"]
    assert result["status"] == "YELLOW"
    assert result["customer_local_datetime"] == "2026-07-01T02:30:00-04:00"
    assert result["facts"]["is_daylight_saving"] is True
    assert result["facts"]["utc_offset_minutes"] == -240
    assert result["facts"]["tz_abbreviation"] == "EDT"


def test_dst_transition_boundary_new_york(client, timing_payload):
    before = client.post(
        "/api/customer/time-check",
        json=timing_payload | {"scheduled_at": "2026-11-01T13:30:00+08:00"},
    ).json()["data"]
    after = client.post(
        "/api/customer/time-check",
        json=timing_payload | {"scheduled_at": "2026-11-01T14:30:00+08:00"},
    ).json()["data"]
    assert before["customer_local_datetime"] == "2026-11-01T01:30:00-04:00"
    assert before["facts"]["is_daylight_saving"] is True
    assert after["customer_local_datetime"] == "2026-11-01T01:30:00-05:00"
    assert after["facts"]["is_daylight_saving"] is False
    assert before["facts"]["utc_datetime"] != after["facts"]["utc_datetime"]


def test_time_conversion_berlin_dst_and_timezone(client, timing_payload):
    result = client.post(
        "/api/customer/time-check",
        json=timing_payload
        | {"customer_id": "cus_002", "timezone": "Europe/Berlin", "scheduled_at": "2026-07-01T14:30:00+08:00"},
    ).json()["data"]
    assert result["customer_local_datetime"] == "2026-07-01T08:30:00+02:00"
    assert result["facts"]["is_daylight_saving"] is True
    assert result["facts"]["utc_offset_minutes"] == 120


@pytest.mark.parametrize(
    "timezone,expected,offset,dst",
    [
        ("America/New_York", "2026-11-20T01:30:00-05:00", -300, False),
        ("Europe/Berlin", "2026-11-20T07:30:00+01:00", 60, False),
        ("Asia/Tokyo", "2026-11-20T15:30:00+09:00", 540, False),
    ],
)
def test_all_demo_customer_timezones(client, timing_payload, timezone, expected, offset, dst):
    customer = {"America/New_York": "cus_001", "Europe/Berlin": "cus_002", "Asia/Tokyo": "cus_003"}[timezone]
    result = client.post(
        "/api/customer/time-check",
        json=timing_payload | {"customer_id": customer, "timezone": timezone},
    ).json()["data"]
    assert result["customer_local_datetime"] == expected
    assert result["facts"]["utc_offset_minutes"] == offset
    assert result["facts"]["is_daylight_saving"] is dst
    assert result["facts"]["local_weekday_iso"] == 5


def test_source_offset_mismatch_rejected(client, timing_payload):
    response = client.post(
        "/api/customer/time-check",
        json=timing_payload | {"source_timezone": "America/New_York"},
    )
    assert response.status_code == 422
    body = response.json()
    assert body["success"] is False
    assert body["data"] is None
    assert body["error"]["code"] == "OFFSET_MISMATCH"
    assert body["request_id"] == response.headers["X-Request-ID"]


def test_time_check_returns_rule_explanation_not_client_facts(client, timing_payload):
    result = client.post("/api/customer/time-check", json=timing_payload).json()["data"]
    assert result["status"] == "YELLOW"
    assert result["facts"]["working_hours"] == {"start": "09:00", "end": "17:00"}
    assert result["facts"]["holiday_status"] == "not_holiday"
    assert result["facts"]["is_weekend"] is False
    assert result["advice"] is None
    assert "工作时间" in result["explanation"]
