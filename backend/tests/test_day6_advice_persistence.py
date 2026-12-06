"""11/25（项目第 6 天）后端验收：AI 输出落库、可追溯且不改写历史。"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.config import Settings
from app.main import create_app


@pytest.fixture
def settings(tmp_path):
    return Settings(_env_file=None, database_url=f"sqlite:///{(tmp_path / 'day6.db').as_posix()}", seed_demo_data=True)


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings)) as instance:
        yield instance


def _check(client, scheduled_at: str, customer_id: str = "cus_001", timezone: str = "America/New_York") -> dict:
    response = client.post(
        "/api/customer/time-check",
        json={
            "customer_id": customer_id,
            "scheduled_at": scheduled_at,
            "customer_timezone": timezone,
            "source_timezone": "Asia/Shanghai",
        },
    )
    assert response.status_code == 200, response.text
    return response.json()["data"]


def test_advice_output_is_persisted_and_repeatable(client):
    check = _check(client, "2026-11-26T23:00:00+08:00")
    assert check["status"] == "RED"

    body = {"customer_id": "cus_001", "check_id": check["check_id"], "language": "zh-CN"}
    first = client.post("/api/advice/generate", json=body).json()["data"]
    second = client.post("/api/advice/generate", json=body).json()["data"]

    # 首次生成有 advice_id，重复调用返回同一条，内容不被改写
    assert first["advice_id"]
    assert second["advice_id"] == first["advice_id"]
    assert second["explanation"] == first["explanation"]
    assert second["opening_message"] == first["opening_message"]
    assert first["status"] == "RED"
    assert first["generation_source"] == "TEMPLATE"
    assert first["read_only"] is True

    # 数据库里同一 check 只落一条，且快照与规则结论一致
    with client.app.state.database.engine.connect() as connection:
        rows = connection.execute(
            text("SELECT check_id, generation_source, read_only FROM advice_records WHERE check_id = :cid"),
            {"cid": check["check_id"]},
        ).all()
    assert len(rows) == 1
    assert rows[0].generation_source == "TEMPLATE"
    assert bool(rows[0].read_only) is True


def test_advice_does_not_mutate_history_snapshot(client):
    check = _check(client, "2026-11-26T23:00:00+08:00")
    client.post("/api/advice/generate", json={"customer_id": "cus_001", "check_id": check["check_id"]})

    history = client.get("/api/customer/history", params={"customer_id": "cus_001"}).json()["data"]["items"]
    stored = next(item for item in history if item["check_id"] == check["check_id"])
    # AI 输出不进入历史快照，规则结论与替代窗口保持原样
    assert stored["status"] == "RED"
    assert stored["reason_codes"] == check["reason_codes"]
    assert stored["recommended_windows"] == check["recommended_windows"]
    assert stored["evaluated_at"] == check["evaluated_at"]


def test_history_survives_first_read_preference_save_and_restart(settings):
    with TestClient(create_app(settings)) as client:
        first = _check(client, "2026-11-26T23:00:00+08:00")
        second = _check(client, "2026-11-22T14:30:00+08:00")
        expected = {first["check_id"]: first, second["check_id"]: second}
        params = {"customer_id": "cus_001"}
        history = client.get("/api/customer/history", params=params)
        assert history.status_code == 200
        assert history.json()["data"]["total"] == 2
        saved = client.post("/api/customer/memory", params=params, json={
            "note_text": "请先确认回访时段",
            "note_scope": "ALL",
            "note_outcome": "UNCLEAR",
            "source_type": "SALES_CONFIRMED",
            "verified": False,
        })
        assert saved.status_code in (200, 201), saved.text
        client.post("/api/advice/generate", json={"customer_id": "cus_001", "check_id": first["check_id"]})

    with TestClient(create_app(settings)) as client:
        history = client.get("/api/customer/history", params=params).json()["data"]
        assert history["total"] == 2
        assert {record["check_id"]: record for record in history["items"]} == expected


def test_advice_rejects_unknown_check(client):
    response = client.post("/api/advice/generate", json={"customer_id": "cus_001", "check_id": "chk_missing"})
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "CHECK_NOT_FOUND"


def test_advice_records_are_isolated_per_check(client):
    first_check = _check(client, "2026-11-26T23:00:00+08:00")
    second_check = _check(client, "2026-11-22T14:30:00+08:00")
    assert first_check["status"] == "RED"
    assert second_check["status"] == "UNKNOWN"

    first = client.post("/api/advice/generate", json={"customer_id": "cus_001", "check_id": first_check["check_id"]}).json()["data"]
    second = client.post("/api/advice/generate", json={"customer_id": "cus_001", "check_id": second_check["check_id"]}).json()["data"]

    assert first["advice_id"] != second["advice_id"]
    assert first["status"] == "RED" and second["status"] == "UNKNOWN"
    # RED / UNKNOWN 都不给联系开场白
    assert first["opening_message"] is None
    assert second["opening_message"] is None

    with client.app.state.database.engine.connect() as connection:
        count = connection.execute(text("SELECT COUNT(*) FROM advice_records")).scalar_one()
    assert count == 2
