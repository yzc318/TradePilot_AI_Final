import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from fastapi.testclient import TestClient

from app.core.config import ROOT, Settings
from app.core.database import Database
from app.core.models import Base
from app.main import create_app


@pytest.fixture
def settings(tmp_path):
    return Settings(_env_file=None, database_url=f"sqlite:///{(tmp_path / 'platform.db').as_posix()}")


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings)) as instance:
        yield instance


@pytest.mark.parametrize("url", ["/health", "/ready", "/api/customer/list", "/api/customer/cus_001"])
def test_success_envelope_and_headers(client, url):
    response = client.get(url, headers={"X-Request-ID": "platform_test"})
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"success", "data", "error", "request_id", "timestamp"}
    assert body["success"] is True and body["data"] is not None and body["error"] is None
    assert body["request_id"] == response.headers["X-Request-ID"] == "platform_test"
    assert body["timestamp"].endswith("Z")
    assert response.headers["Cache-Control"] == "no-store"
    assert response.headers["X-Content-Type-Options"] == "nosniff"


def test_unauthorized_and_cors_preflight(settings):
    settings.api_key = "test-key-with-at-least-24-characters"
    with TestClient(create_app(settings)) as client:
        response = client.get("/api/customer/list")
        assert response.status_code == 401
        body = response.json()
        assert body["success"] is False and body["data"] is None
        assert body["error"]["code"] == "UNAUTHORIZED"
        assert body["request_id"] == response.headers["X-Request-ID"]
        assert client.get("/api/customer/list", headers={"X-API-Key": settings.api_key.get_secret_value()}).status_code == 200
        preflight = client.options("/api/customer/list", headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"})
        assert preflight.status_code == 200
        assert preflight.headers["Access-Control-Allow-Origin"] == "http://localhost:5173"


def test_errors_do_not_echo_input(client):
    response = client.post("/api/customer", json={"tenant_id": "DO_NOT_ECHO_PRIVATE_DATA"})
    assert response.status_code == 422
    assert "DO_NOT_ECHO_PRIVATE_DATA" not in response.text
    assert response.json()["data"] is None
    assert response.json()["error"]["details"]["field"]
    missing = client.get("/api/customer/absent")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "CUSTOMER_NOT_FOUND"


def test_migration_matches_models_and_round_trip(tmp_path):
    database = Database(f"sqlite:///{(tmp_path / 'migration.db').as_posix()}")
    config = Config(str(ROOT / "alembic.ini"))
    try:
        with database.engine.begin() as connection:
            config.attributes["connection"] = connection
            command.upgrade(config, "head")
            assert compare_metadata(MigrationContext.configure(connection), Base.metadata) == []
            command.downgrade(config, "base")
            command.upgrade(config, "head")
            assert compare_metadata(MigrationContext.configure(connection), Base.metadata) == []
    finally:
        database.dispose()
