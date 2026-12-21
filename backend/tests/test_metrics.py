import pytest
from app.main import app
from app.metrics import PROMETHEUS_AVAILABLE, http_requests_total
from fastapi.testclient import TestClient


def _http_requests_value(method: str, route: str, status: str) -> float:
    return float(http_requests_total.labels(method=method, route=route, status=status)._value.get())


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


@pytest.mark.skipif(not PROMETHEUS_AVAILABLE, reason="prometheus_client not installed")
def test_http_requests_total_counts_successful_requests() -> None:
    with TestClient(app) as client:
        before = _http_requests_value("GET", "/", "200")
        response = client.get("/")
        after = _http_requests_value("GET", "/", "200")

    assert response.status_code == 200
    assert after - before == 1


@pytest.mark.skipif(not PROMETHEUS_AVAILABLE, reason="prometheus_client not installed")
def test_http_requests_total_counts_failed_responses() -> None:
    with TestClient(app) as client:
        before = _http_requests_value("GET", "unmatched", "404")
        response = client.get("/definitely-not-a-route")
        after = _http_requests_value("GET", "unmatched", "404")

    assert response.status_code == 404
    assert after - before == 1

    with TestClient(app) as client:
        before = _http_requests_value("POST", "/api/v1/inference", "422")
        response = client.post("/api/v1/inference", json={})
        after = _http_requests_value("POST", "/api/v1/inference", "422")

    assert response.status_code == 422
    assert after - before == 1


@pytest.mark.skipif(not PROMETHEUS_AVAILABLE, reason="prometheus_client not installed")
def test_http_requests_total_distinguishes_methods() -> None:
    with TestClient(app) as client:
        get_before = _http_requests_value("GET", "/", "200")
        post_before = _http_requests_value("POST", "/", "405")
        client.get("/")
        client.post("/")
        get_after = _http_requests_value("GET", "/", "200")
        post_after = _http_requests_value("POST", "/", "405")

    assert get_after - get_before == 1
    assert post_after - post_before == 1


@pytest.mark.skipif(not PROMETHEUS_AVAILABLE, reason="prometheus_client not installed")
def test_http_requests_total_uses_route_template_not_raw_path() -> None:
    with TestClient(app) as client:
        before = _http_requests_value("POST", "/api/v1/inference/{inference_id}", "405")
        response = client.post("/api/v1/inference/123")
        after = _http_requests_value("POST", "/api/v1/inference/{inference_id}", "405")

    assert response.status_code == 405
    assert after - before == 1


@pytest.mark.skipif(not PROMETHEUS_AVAILABLE, reason="prometheus_client not installed")
def test_metrics_endpoint_is_not_counted() -> None:
    with TestClient(app) as client:
        before = _http_requests_value("GET", "/metrics", "200")
        response = client.get("/metrics")
        after = _http_requests_value("GET", "/metrics", "200")

    assert response.status_code == 200
    assert after - before == 0


@pytest.mark.skipif(not PROMETHEUS_AVAILABLE, reason="prometheus_client not installed")
def test_http_requests_total_counts_repeated_requests() -> None:
    with TestClient(app) as client:
        before = _http_requests_value("GET", "/", "200")
        for _ in range(3):
            client.get("/")
        after = _http_requests_value("GET", "/", "200")

    assert after - before == 3
