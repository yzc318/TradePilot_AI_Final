"""第9天：8 个核心接口的统一信封、错误码与 request_id/timestamp 一致性。"""
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app

ENVELOPE = {"success", "data", "error", "request_id", "timestamp"}
ERROR_FIELDS = {"code", "message", "details", "retryable"}


@pytest.fixture
def client(tmp_path):
    settings = Settings(_env_file=None, database_url=f"sqlite:///{(tmp_path / 'day9.db').as_posix()}")
    with TestClient(create_app(settings)) as instance:
        yield instance


def call(client, method, url, payload, request_id):
    headers = {"X-Request-ID": request_id}
    if method == "GET":
        return client.get(url, headers=headers)
    return client.post(url, json=payload, headers=headers)


def assert_envelope(response, *, ok, request_id):
    body = response.json()
    assert set(body) == ENVELOPE, body
    assert body["success"] is ok
    assert body["timestamp"].endswith("Z")
    assert body["request_id"] == response.headers["X-Request-ID"] == request_id
    if ok:
        assert body["data"] is not None
        assert body["error"] is None
    else:
        assert body["data"] is None
        assert set(body["error"]) == ERROR_FIELDS
        assert body["error"]["code"]
        assert body["error"]["message"]
        assert isinstance(body["error"]["retryable"], bool)
    return body


def create_check(client):
    response = client.post(
        "/api/customer/time-check",
        json={
            "customer_id": "cus_001",
            "scheduled_at": "2026-11-24T22:30:00+08:00",
            "customer_timezone": "America/New_York",
            "source_timezone": "Asia/Shanghai",
        },
    )
    assert response.status_code == 200, response.text
    return response.json()["data"]["check_id"]


def test_eight_core_endpoints_share_success_envelope(client):
    check_id = create_check(client)
    cases = [
        ("GET", "/api/customer/list", None),
        (
            "POST",
            "/api/customer/time-check",
            {
                "customer_id": "cus_002",
                "scheduled_at": "2026-12-24T16:00:00+08:00",
                "customer_timezone": "Europe/Berlin",
                "source_timezone": "Asia/Shanghai",
            },
        ),
        (
            "POST",
            "/api/time/convert",
            {
                "local_datetime": "2026-11-22T14:30:00",
                "source_timezone": "Asia/Shanghai",
                "customer_timezone": "America/New_York",
            },
        ),
        ("POST", "/api/advice/generate", {"customer_id": "cus_001", "check_id": check_id}),
        ("POST", "/api/experience/search", {"query": "德国客户 联系时间", "country_code": "DE", "limit": 3}),
        (
            "POST",
            "/api/experience/feedback",
            {"customer_id": "cus_001", "feedback_type": "TIMING_ACCURACY", "rating": "HELPFUL"},
        ),
        ("GET", "/api/customer/history?customer_id=cus_001", None),
        ("GET", "/api/customer/memory?customer_id=cus_001", None),
    ]
    for method, url, payload in cases:
        response = call(client, method, url, payload, "day9_ok")
        assert response.status_code == 200, (url, response.text)
        assert_envelope(response, ok=True, request_id="day9_ok")
        assert response.headers["Cache-Control"] == "no-store"


def test_eight_core_endpoints_share_error_envelope(client):
    create_check(client)
    cases = [
        ("GET", "/api/customer/absent", None, 404, "CUSTOMER_NOT_FOUND"),
        ("POST", "/api/customer/time-check", {"customer_id": "cus_001"}, 422, "VALIDATION_ERROR"),
        (
            "POST",
            "/api/time/convert",
            {
                "local_datetime": "2026-11-22T14:30:00",
                "source_timezone": "Mars/Olympus",
                "customer_timezone": "America/New_York",
            },
            422,
            "INVALID_TIMEZONE",
        ),
        ("POST", "/api/advice/generate", {"customer_id": "cus_001", "check_id": "chk_missing"}, 404, "CHECK_NOT_FOUND"),
        ("POST", "/api/experience/search", {"query": "   "}, 422, "VALIDATION_ERROR"),
        (
            "POST",
            "/api/experience/feedback",
            {"customer_id": "cus_001", "feedback_type": "BAD", "rating": "HELPFUL"},
            422,
            "VALIDATION_ERROR",
        ),
        ("GET", "/api/customer/history", None, 422, "VALIDATION_ERROR"),
        ("GET", "/api/customer/memory?customer_id=absent", None, 404, "CUSTOMER_NOT_FOUND"),
    ]
    for method, url, payload, status, code in cases:
        response = call(client, method, url, payload, "day9_err")
        assert response.status_code == status, (url, response.text)
        body = assert_envelope(response, ok=False, request_id="day9_err")
        assert body["error"]["code"] == code, (url, body["error"])


def test_error_response_never_leaks_private_input(client):
    response = client.post(
        "/api/customer/time-check",
        json={"customer_id": "cus_001", "scheduled_at": "SECRET_TOKEN_abc"},
    )
    assert response.status_code == 422
    assert "SECRET_TOKEN_abc" not in response.text
