from unittest.mock import patch

import pytest
from app.core.config import settings
from app.main import app
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy.exc import SQLAlchemyError

client = TestClient(app)


def test_root_endpoint() -> None:
    response = client.get("/")

    assert response.status_code == 200
    assert response.json() == {
        "name": "InferScope",
        "version": "0.1.0",
        "status": "running",
    }


def test_health_endpoint() -> None:
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "healthy",
        "service": "InferScope API",
        "database": "healthy",
    }


def test_health_endpoint_database_unavailable() -> None:
    with patch(
        "app.api.v1.health.engine.connect",
        side_effect=SQLAlchemyError("Database unavailable"),
    ):
        response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "degraded",
        "service": "InferScope API",
        "database": "unhealthy",
    }


def test_settings_endpoint_exposes_allowlisted_values_only(monkeypatch) -> None:
    monkeypatch.setattr(settings, "postgres_password", "private-db-password")
    monkeypatch.setattr(settings, "vllm_api_key", SecretStr("private-api-key"))
    monkeypatch.setattr(settings, "app_environment", "test")
    monkeypatch.setattr(settings, "vllm_request_timeout_seconds", 8.5)

    response = client.get("/api/v1/settings")

    assert response.status_code == 200
    data = response.json()

    assert set(data) == {
        "app_name",
        "app_version",
        "app_description",
        "environment",
        "supported_providers",
        "vllm_request_timeout_seconds",
        "vllm_api_key_configured",
        "prometheus_client_available",
        "metrics_endpoint",
    }
    assert data["environment"] == "test"
    assert data["vllm_request_timeout_seconds"] == 8.5
    assert data["vllm_api_key_configured"] is True
    assert "private-db-password" not in response.text
    assert "private-api-key" not in response.text


@pytest.mark.parametrize("api_key", [None, SecretStr("")])
def test_settings_endpoint_reports_empty_api_key_as_not_configured(
    monkeypatch, api_key: SecretStr | None
) -> None:
    monkeypatch.setattr(settings, "vllm_api_key", api_key)

    response = client.get("/api/v1/settings")

    assert response.status_code == 200
    assert response.json()["vllm_api_key_configured"] is False
