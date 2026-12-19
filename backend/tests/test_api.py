from unittest.mock import patch

from app.main import app
from fastapi.testclient import TestClient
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
