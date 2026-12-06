import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core import responses
from app.core.config import ROOT, Settings
from app.core.database import Database
from app.customers import router as customer_router
from app.main import create_app


@pytest.fixture
def settings(tmp_path):
    return Settings(_env_file=None, database_url=f"sqlite:///{(tmp_path / 'protocol.db').as_posix()}", seed_demo_data=True)


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings)) as instance:
        yield instance


def canonical_payload(**overrides):
    payload = {
        "name": "协议客户",
        "company": "协议公司",
        "country": "美国 · 纽约",
        "country_code": "US",
        "region_code": "US-NY",
        "city_code": "NYC",
        "city": "纽约",
        "customer_timezone": "America/New_York",
        "customer_notes": "",
    }
    return payload | overrides


def test_list_pagination_and_filter(client):
    first = client.get("/api/customer/list", params={"page": 1, "page_size": 2}).json()
    assert first["success"] is True
    assert first["error"] is None
    assert first["data"]["page"] == 1
    assert first["data"]["page_size"] == 2
    assert first["data"]["total"] == 3
    assert len(first["data"]["items"]) == 2

    second = client.get("/api/customer/list", params={"page": 2, "page_size": 2}).json()["data"]
    assert second["page"] == 2
    assert second["total"] == 3
    assert len(second["items"]) == 1
    assert {row["customer_id"] for row in first["data"]["items"]}.isdisjoint(
        {row["customer_id"] for row in second["items"]}
    )

    de = client.get("/api/customer/list", params={"country_code": "DE"}).json()["data"]
    assert de["total"] == 1
    assert [row["customer_id"] for row in de["items"]] == ["cus_002"]

    keyword = client.get("/api/customer/list", params={"keyword": "Weber"}).json()["data"]
    assert keyword["total"] == 1
    assert keyword["items"][0]["customer_id"] == "cus_002"


@pytest.mark.parametrize(
    "params",
    [{"page": 0}, {"page_size": 0}, {"page_size": 101}, {"keyword": "x" * 101}, {"country_code": "GB"}],
)
def test_invalid_list_query_returns_422(client, params):
    response = client.get("/api/customer/list", params=params)
    assert response.status_code == 422
    body = response.json()
    assert body["success"] is False
    assert body["data"] is None
    assert body["error"]["code"] == "VALIDATION_ERROR"
    assert body["request_id"] == response.headers["X-Request-ID"]


def test_canonical_output_has_no_legacy_keys(client):
    assert isinstance(client.get("/api/customer/list").json()["data"], dict)
    item = client.get("/api/customer/list").json()["data"]["items"][0]
    assert {"customer_id", "customer_timezone", "city"} <= item.keys()
    assert "id" not in item and "timezone" not in item

    one = client.get("/api/customer/cus_001").json()["data"]
    assert {"customer_id", "customer_timezone", "is_demo", "data_source"} <= one.keys()
    assert "id" not in one and "timezone" not in one
    assert one["customer_id"] == "cus_001"
    assert one["customer_timezone"] == "America/New_York"


def test_legacy_timezone_input_compat_and_conflict(client):
    legacy = {key: value for key, value in canonical_payload().items() if key != "customer_timezone"}
    legacy["timezone"] = "America/New_York"
    created = client.post("/api/customer", json=legacy)
    assert created.status_code == 200
    assert created.json()["data"]["customer_timezone"] == "America/New_York"
    assert "timezone" not in created.json()["data"]

    conflict = legacy | {"customer_timezone": "America/Chicago"}
    response = client.post("/api/customer", json=conflict)
    assert response.status_code == 422
    body = response.json()
    assert body["success"] is False
    assert body["data"] is None
    assert body["error"]["code"] == "TIMEZONE_CONFLICT"
    assert body["request_id"] == response.headers["X-Request-ID"]
    assert any(error["type"] == "TIMEZONE_CONFLICT" for error in body["error"]["details"]["errors"])


@pytest.mark.parametrize("field", ["region_code", "city_code"])
@pytest.mark.parametrize("value", ["bad code!", "../etc", "US/!!", "东京"])
def test_invalid_region_code_returns_422(client, field, value):
    response = client.post("/api/customer", json=canonical_payload(**{field: value}))
    assert response.status_code == 422
    body = response.json()
    assert body["success"] is False
    assert body["data"] is None
    assert body["request_id"] == response.headers["X-Request-ID"]
    assert any(error["type"] == "INVALID_REGION" for error in body["error"]["details"]["errors"])


def test_cross_country_timezone_returns_422(client):
    create = client.post("/api/customer", json=canonical_payload(country_code="DE"))
    assert create.status_code == 422
    body = create.json()
    assert body["success"] is False
    assert body["data"] is None
    assert body["error"]["code"] == "VALIDATION_ERROR"
    assert any(error["type"] == "INVALID_COUNTRY_TIMEZONE" for error in body["error"]["details"]["errors"])

    patch = client.patch("/api/customer/cus_001", json={"country_code": "DE"})
    assert patch.status_code == 422
    assert patch.json()["data"] is None


def test_post_returns_200_and_city_persists_across_restart(settings):
    with TestClient(create_app(settings)) as first:
        response = first.post("/api/customer", json=canonical_payload(city="波士顿"))
        assert response.status_code == 200
        assert response.json()["success"] is True
        assert response.json()["error"] is None
        assert response.json()["request_id"] == response.headers["X-Request-ID"]
        created = response.json()["data"]
        customer_id = created["customer_id"]
        assert customer_id.startswith("cus_")
        assert created["city"] == "波士顿"
        assert created["customer_timezone"] == "America/New_York"
        assert created["is_demo"] is False
        assert created["data_source"] == "user_input"

    with TestClient(create_app(settings)) as second:
        again = second.get(f"/api/customer/{customer_id}").json()["data"]
        assert again["customer_id"] == customer_id
        assert again["city"] == "波士顿"


def test_demo_customers_have_frozen_cities(client):
    items = client.get("/api/customer/list", params={"page_size": 100}).json()["data"]["items"]
    assert {row["customer_id"]: row["city"] for row in items} == {
        "cus_001": "纽约",
        "cus_002": "柏林",
        "cus_003": "东京",
    }
    assert all(row["is_demo"] and row["data_source"] == "frontend_demo" for row in items)


def test_delete_returns_customer_id(client):
    customer_id = client.post("/api/customer", json=canonical_payload()).json()["data"]["customer_id"]
    response = client.delete(f"/api/customer/{customer_id}")
    assert response.status_code == 200
    assert response.json()["data"] == {"customer_id": customer_id, "deleted": True}
    assert client.get(f"/api/customer/{customer_id}").status_code == 404


def test_openapi_only_exposes_canonical_fields(client):
    spec = client.get("/openapi.json").json()
    create = spec["components"]["schemas"]["CustomerCreate"]["properties"]
    assert "customer_timezone" in create and "city" in create
    assert "timezone" not in create and "id" not in create
    out = spec["components"]["schemas"]["CustomerOut"]["properties"]
    assert "customer_id" in out and "customer_timezone" in out
    assert "id" not in out and "timezone" not in out


def test_all_customer_routes_pass_request_id(client, monkeypatch):
    seen = []
    original = responses.success

    def spy(data, **kwargs):
        seen.append(kwargs["request_id"])
        return original(data, request_id=kwargs["request_id"])

    monkeypatch.setattr(customer_router, "success", spy)
    headers = {"X-Request-ID": "protocol_request"}

    client.get("/api/customer/list", headers=headers)
    client.post("/api/customer", json=canonical_payload(), headers=headers)
    client.get("/api/customer/cus_001", headers=headers)
    client.put("/api/customer/cus_001", json=canonical_payload(), headers=headers)
    client.patch("/api/customer/cus_001", json={"name": "改名"}, headers=headers)
    client.delete("/api/customer/cus_001", headers=headers)

    assert seen == ["protocol_request"] * 6


def test_0002_migration_preserves_legacy_rows_and_is_reversible(tmp_path):
    database = Database(f"sqlite:///{(tmp_path / 'legacy.db').as_posix()}")
    config = Config(str(ROOT / "alembic.ini"))
    try:
        with database.engine.begin() as connection:
            config.attributes["connection"] = connection
            command.upgrade(config, "0001")
            connection.execute(
                text(
                    "INSERT INTO customers "
                    "(id, name, company, country, country_code, region_code, city_code, timezone, "
                    "customer_notes, note_scope, is_demo, data_source, created_at, updated_at) "
                    "VALUES ('legacy_1', '旧客户', '旧公司', '美国', 'US', NULL, NULL, 'America/New_York', "
                    "'', '{}', 0, 'user_input', '2026-01-01T00:00:00+00:00', '2026-01-01T00:00:00+00:00')"
                )
            )

        with database.engine.begin() as connection:
            config.attributes["connection"] = connection
            command.upgrade(config, "head")

        with database.engine.connect() as connection:
            assert "city" in {row[1] for row in connection.execute(text("PRAGMA table_info(customers)"))}
            assert connection.execute(text("SELECT city FROM customers WHERE id='legacy_1'")).scalar_one() is None
            assert connection.execute(text("SELECT timezone FROM customers WHERE id='legacy_1'")).scalar_one() == "America/New_York"

        with database.engine.begin() as connection:
            config.attributes["connection"] = connection
            command.downgrade(config, "0001")

        with database.engine.connect() as connection:
            assert connection.execute(text("SELECT COUNT(*) FROM customers WHERE id='legacy_1'")).scalar_one() == 1

        with database.engine.begin() as connection:
            config.attributes["connection"] = connection
            command.upgrade(config, "head")

        with database.engine.connect() as connection:
            assert connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "0010"
            assert connection.execute(text("SELECT COUNT(*) FROM customers WHERE id='legacy_1'")).scalar_one() == 1
    finally:
        database.dispose()


def test_legacy_row_readable_via_canonical_api(tmp_path):
    settings = Settings(_env_file=None, database_url=f"sqlite:///{(tmp_path / 'legacy_api.db').as_posix()}", seed_demo_data=True)
    database = Database(settings.database_url)
    config = Config(str(ROOT / "alembic.ini"))
    try:
        with database.engine.begin() as connection:
            config.attributes["connection"] = connection
            command.upgrade(config, "0001")
            connection.execute(
                text(
                    "INSERT INTO customers "
                    "(id, name, company, country, country_code, timezone, customer_notes, note_scope, "
                    "is_demo, data_source, created_at, updated_at) "
                    "VALUES ('legacy_1', '旧客户', '旧公司', '美国', 'US', 'America/New_York', "
                    "'', '{}', 0, 'user_input', '2026-01-01T00:00:00+00:00', '2026-01-01T00:00:00+00:00')"
                )
            )
            command.upgrade(config, "head")
    finally:
        database.dispose()

    with TestClient(create_app(settings)) as client:
        row = client.get("/api/customer/legacy_1").json()["data"]
        assert row["customer_id"] == "legacy_1"
        assert row["customer_timezone"] == "America/New_York"
        assert row["city"] is None
        assert "id" not in row and "timezone" not in row
