from app.database.base import Base
from app.main import app
from fastapi.testclient import TestClient


def test_application_startup_does_not_mutate_database_schema(monkeypatch) -> None:
    def fail_schema_creation(*_args, **_kwargs) -> None:
        raise AssertionError("application startup must not create database tables")

    monkeypatch.setattr(Base.metadata, "create_all", fail_schema_creation)
    with TestClient(app) as client:
        response = client.get("/")

        assert response.status_code == 200
