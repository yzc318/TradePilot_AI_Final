from datetime import datetime, timedelta, timezone

import pytest
import tzdata
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import Settings
from app.core.timezones import load_timezone
from app.main import create_app
from app.timing.schemas import TimeCheckRequest
from app.timing.timezone import to_local


TRANSITIONS = [
    ("America/New_York", "2026-03-08T14:59:59+08:00", "2026-03-08T01:59:59-05:00", False, 0),
    ("America/New_York", "2026-03-08T15:00:00+08:00", "2026-03-08T03:00:00-04:00", True, 0),
    ("America/New_York", "2026-11-01T13:59:59+08:00", "2026-11-01T01:59:59-04:00", True, 0),
    ("America/New_York", "2026-11-01T14:00:00+08:00", "2026-11-01T01:00:00-05:00", False, 1),
    ("Europe/Berlin", "2026-03-29T08:59:59+08:00", "2026-03-29T01:59:59+01:00", False, 0),
    ("Europe/Berlin", "2026-03-29T09:00:00+08:00", "2026-03-29T03:00:00+02:00", True, 0),
    ("Europe/Berlin", "2026-10-25T08:59:59+08:00", "2026-10-25T02:59:59+02:00", True, 0),
    ("Europe/Berlin", "2026-10-25T09:00:00+08:00", "2026-10-25T02:00:00+01:00", False, 1),
]


@pytest.mark.parametrize("zone,scheduled_at,expected,dst,fold", TRANSITIONS)
def test_dst_exact_transition(zone, scheduled_at, expected, dst, fold):
    instant = datetime.fromisoformat(scheduled_at)
    result = to_local(instant, zone)
    assert result["datetime"] == expected
    assert result["is_daylight_saving"] is dst
    assert result["fold"] == fold
    assert datetime.fromisoformat(result["datetime"]).astimezone(timezone.utc) == instant.astimezone(timezone.utc)


@pytest.mark.parametrize(
    "zone,scheduled_at,expected,weekday",
    [
        ("America/New_York", "2026-01-01T00:30:00+08:00", "2025-12-31T11:30:00-05:00", 3),
        ("Asia/Tokyo", "2026-12-31T23:30:00+08:00", "2027-01-01T00:30:00+09:00", 5),
        ("America/New_York", "2028-02-29T00:30:00+08:00", "2028-02-28T11:30:00-05:00", 1),
        ("Asia/Tokyo", "2026-07-01T14:30:00+08:00", "2026-07-01T15:30:00+09:00", 3),
    ],
)
def test_cross_date_year_leap_and_no_dst(zone, scheduled_at, expected, weekday):
    result = to_local(datetime.fromisoformat(scheduled_at), zone)
    assert result["datetime"] == expected
    assert result["date"] == expected.split("T")[0]
    assert result["weekday"] == weekday
    assert result["is_daylight_saving"] is False


def test_seconds_and_microseconds_preserved():
    instant = datetime.fromisoformat("2026-11-20T14:30:45.123456+08:00")
    result = to_local(instant, "America/New_York")
    assert result["datetime"] == "2026-11-20T01:30:45.123456-05:00"
    assert result["time"] == "01:30:45.123456"
    assert result["utc_datetime"] == "2026-11-20T06:30:45.123456+00:00"


def test_naive_datetime_rejected_in_standalone_service():
    with pytest.raises(ValueError, match="明确 UTC 偏移"):
        to_local(datetime(2026, 11, 20, 14, 30), "America/New_York")


def test_historical_subminute_offset_not_rounded():
    result = to_local(datetime(1800, 1, 1, tzinfo=timezone.utc), "America/New_York")
    assert result["utc_offset_seconds"] == -17762
    assert result["utc_offset_minutes"] == -17762 / 60


@pytest.mark.parametrize("zone", ["not-a-zone", "../UTC", "/UTC", "America/../UTC", "America//New_York", "C:/Windows", "America\\New_York", ""])
def test_invalid_zone_keys_rejected(zone):
    with pytest.raises(ValueError):
        load_timezone(zone)


def test_zone_loader_uses_packaged_data_and_cache():
    load_timezone.cache_clear()
    first = load_timezone("America/New_York")
    assert first.key == "America/New_York"
    assert load_timezone("America/New_York") is first
    assert load_timezone.cache_info().hits >= 1


@pytest.mark.parametrize(
    "scheduled_at,source_timezone",
    [
        ("2026-03-08T02:30:00-05:00", "America/New_York"),
        ("2026-03-08T02:30:00-04:00", "America/New_York"),
        ("2026-03-29T02:30:00+01:00", "Europe/Berlin"),
        ("2026-03-29T02:30:00+02:00", "Europe/Berlin"),
        ("2026-07-01T14:30:00-05:00", "America/New_York"),
        ("2026-11-20T14:30:00Z", "Asia/Shanghai"),
        ("2026-11-20T06:30:00-00:00", "UTC"),
    ],
)
def test_nonexistent_source_wall_times_and_bad_offsets_rejected(scheduled_at, source_timezone):
    with pytest.raises(ValidationError):
        TimeCheckRequest(customer_id="cus_001", scheduled_at=scheduled_at, timezone="America/New_York", source_timezone=source_timezone)


@pytest.mark.parametrize("offset,expected_utc", [("-04:00", "2026-11-01T05:30:00+00:00"), ("-05:00", "2026-11-01T06:30:00+00:00")])
def test_repeated_source_hour_disambiguated_by_explicit_offset(offset, expected_utc):
    request = TimeCheckRequest(customer_id="cus_001", scheduled_at="2026-11-01T01:30:00" + offset, timezone="America/New_York", source_timezone="America/New_York")
    result = to_local(request.scheduled_at, request.customer_timezone)
    assert result["utc_datetime"] == expected_utc
    assert result["fold"] == (0 if offset == "-04:00" else 1)


@pytest.mark.parametrize("source_timezone,scheduled_at", [("UTC", "2026-11-20T06:30:00Z"), ("Asia/Shanghai", "2026-11-20T14:30:00+08:00")])
def test_equivalent_source_instants_have_same_destination(source_timezone, scheduled_at):
    request = TimeCheckRequest(customer_id="cus_001", scheduled_at=scheduled_at, timezone="America/New_York", source_timezone=source_timezone)
    assert to_local(request.scheduled_at, request.customer_timezone)["datetime"] == "2026-11-20T01:30:00-05:00"


@pytest.fixture
def time_client(tmp_path):
    settings = Settings(_env_file=None, database_url=f"sqlite:///{(tmp_path / 'time.db').as_posix()}", seed_demo_data=True)
    with TestClient(create_app(settings)) as client:
        yield client


@pytest.mark.parametrize("zone,scheduled_at,expected,dst,fold", TRANSITIONS)
def test_dst_contract_through_api(time_client, zone, scheduled_at, expected, dst, fold):
    customer = "cus_001" if zone == "America/New_York" else "cus_002"
    payload = {"customer_id": customer, "scheduled_at": scheduled_at, "timezone": zone, "source_timezone": "Asia/Shanghai"}
    response = time_client.post("/api/customer/time-check", json=payload)
    assert response.status_code == 200
    assert response.json()["request_id"] == response.headers["X-Request-ID"]
    result = response.json()["data"]
    assert result["customer_local_datetime"] == expected
    assert result["facts"]["is_daylight_saving"] is dst
    assert result["facts"]["local_time_fold"] == fold
    assert result["facts"]["time_data_source"] == "tzdata"
    assert result["facts"]["tzdata_version"] == tzdata.__version__
    assert result["facts"]["iana_version"] == tzdata.IANA_VERSION
    assert result["facts"]["utc_datetime"].endswith("Z")
    assert "+00:00" not in result["facts"]["utc_datetime"]
    assert result["evidence"][0]["evidence_type"] == "TIMEZONE_DATABASE"
    assert result["evidence"][0]["source_id"] == tzdata.__version__
    assert result["evidence"][0]["iana_version"] == tzdata.IANA_VERSION
    assert result["status"] in {"BLUE", "YELLOW", "RED", "UNKNOWN"}
    assert result["engine_ready"] is True
    # 本用例只验 DST 换算契约，不约束窗口内容；UNKNOWN 场景也会附候选窗口。
    assert isinstance(result["recommended_windows"], list)
    assert result["advice"] is None
    assert result["facts"]["is_weekend"] is not None
    assert result["facts"]["working_hours"] is not None
    assert result["facts"]["holiday_status"] in {"holiday", "not_holiday"}
    assert "local_time_conversion" not in result["missing_data"]


@pytest.mark.parametrize(
    "scheduled_at,source_timezone,customer,zone,expected_code",
    [
        ("0001-01-01T00:00:00+00:00", "UTC", "cus_001", "America/New_York", "INVALID_DATETIME"),
        ("9999-12-31T23:30:00+00:00", "UTC", "cus_003", "Asia/Tokyo", "INVALID_DATETIME"),
        ("0001-01-01T00:00:00+08:00", "Asia/Shanghai", "cus_001", "America/New_York", "INVALID_DATETIME"),
        ("2026-03-08T02:30:00-05:00", "America/New_York", "cus_001", "America/New_York", "OFFSET_MISMATCH"),
    ],
)
def test_invalid_time_errors_are_422_not_500(time_client, scheduled_at, source_timezone, customer, zone, expected_code):
    response = time_client.post("/api/customer/time-check", json={"customer_id": customer, "scheduled_at": scheduled_at, "source_timezone": source_timezone, "timezone": zone})
    assert response.status_code == 422
    body = response.json()
    assert body["success"] is False
    assert body["data"] is None
    assert body["error"]["code"] == expected_code
    assert body["request_id"] == response.headers["X-Request-ID"]


def test_openapi_facts_and_readiness_flags(time_client):
    schema = time_client.get("/openapi.json").json()
    assert schema["info"]["version"] == "1.0.0"
    facts = schema["components"]["schemas"]["TimeFacts"]["properties"]
    assert {"local_time_fold", "tzdata_version", "iana_version", "utc_datetime", "local_weekday_iso", "coverage_scope"} <= facts.keys()
    for path in ("/health", "/ready"):
        result = time_client.get(path).json()["data"]
        assert result["time_conversion_ready"] is True
        assert result["rule_engine_ready"] is True


def test_half_hour_offset_and_non_dst_round_trip():
    instant = datetime(2026, 11, 20, 6, 30, tzinfo=timezone.utc)
    result = to_local(instant, "Asia/Kolkata")
    assert result["datetime"] == "2026-11-20T12:00:00+05:30"
    assert result["utc_offset_minutes"] == 330
    assert datetime.fromisoformat(result["datetime"]).astimezone(timezone.utc) == instant


def test_negative_dst_is_still_dst_state():
    instant = datetime(2026, 11, 20, 6, 30, tzinfo=timezone.utc)
    zone = load_timezone("Europe/Dublin")
    assert instant.astimezone(zone).dst() == timedelta(hours=-1)
    assert to_local(instant, "Europe/Dublin")["is_daylight_saving"] is True
