import pytest
from app.main import app
from app.metrics import PROMETHEUS_AVAILABLE
from fastapi.testclient import TestClient


def test_metrics_endpoint_exists() -> None:
    with TestClient(app) as client:
        response = client.get("/metrics")

    assert response.status_code == 200
    assert response.headers["content-type"] == "text/plain; charset=utf-8"


@pytest.mark.skipif(not PROMETHEUS_AVAILABLE, reason="prometheus_client not installed")
def test_metrics_content_format() -> None:
    with TestClient(app) as client:
        response = client.get("/metrics")

    assert response.status_code == 200
    content = response.text

    # Check for expected Prometheus metrics
    assert "http_requests_total" in content
    assert "inference_requests_total" in content
    assert "input_tokens_total" in content
    assert "output_tokens_total" in content
    assert "inference_request_duration_seconds" in content


@pytest.mark.skipif(not PROMETHEUS_AVAILABLE, reason="prometheus_client not installed")
def test_metrics_update_on_inference_creation() -> None:
    payload = {
        "provider": "test-provider",
        "model_name": "test-model",
        "status": "completed",
        "input_tokens": 100,
        "output_tokens": 200,
        "time_to_first_token_ms": 45.5,
        "total_latency_ms": 250.0,
    }

    with TestClient(app) as client:
        # Create inference request
        create_response = client.post("/api/v1/inference", json=payload)
        assert create_response.status_code == 201

        # Check metrics
        metrics_response = client.get("/metrics")
        assert metrics_response.status_code == 200

        metrics_content = metrics_response.text
        # Verify the provider appears in metrics
        assert 'provider="test-provider"' in metrics_content
