from collections.abc import Callable
from datetime import datetime

import httpx
import pytest
from app.api.v1.telemetry import get_prometheus_client
from app.core.config import settings
from app.main import app
from fastapi.testclient import TestClient

PrometheusHandler = Callable[[httpx.Request], httpx.Response]


@pytest.fixture
def api_client_factory():
    clients: list[TestClient] = []

    def create(handler: PrometheusHandler) -> TestClient:
        async def override_prometheus_client():
            transport = httpx.MockTransport(handler)
            async with httpx.AsyncClient(
                transport=transport,
                base_url="http://prometheus.test/",
                timeout=httpx.Timeout(0.5),
            ) as client:
                yield client

        app.dependency_overrides[get_prometheus_client] = override_prometheus_client
        client = TestClient(app)
        clients.append(client)
        return client

    yield create

    app.dependency_overrides.pop(get_prometheus_client, None)
    for client in clients:
        client.close()


def _target_response(targets: list[dict[str, object]]) -> httpx.Response:
    return httpx.Response(
        200,
        json={"status": "success", "data": {"activeTargets": targets}},
    )


def _healthy_status_handler(targets: list[dict[str, object]]) -> PrometheusHandler:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path in {"/-/healthy", "/-/ready"}:
            return httpx.Response(200, text="Prometheus is ready")
        if request.url.path == "/api/v1/targets":
            assert request.url.params["state"] == "active"
            return _target_response(targets)
        raise AssertionError(f"Unexpected Prometheus request: {request.url}")

    return handler


def test_telemetry_status_reports_prometheus_and_healthy_target(api_client_factory) -> None:
    target = {
        "labels": {"job": "inferscope"},
        "health": "up",
        "lastScrape": "2026-12-22T06:00:00Z",
        "lastError": "",
    }
    client = api_client_factory(_healthy_status_handler([target]))

    response = client.get("/api/v1/telemetry/status")

    assert response.status_code == 200
    assert response.json() == {
        "connectivity": "connected",
        "readiness": "ready",
        "target": {
            "job": "inferscope",
            "state": "healthy",
            "target_count": 1,
            "last_scrape_at": "2026-12-22T06:00:00Z",
            "last_successful_scrape_at": "2026-12-22T06:00:00Z",
            "scrape_error": None,
        },
    }


def test_telemetry_status_reports_unhealthy_target_and_safe_error(api_client_factory) -> None:
    target = {
        "labels": {"job": "inferscope"},
        "health": "down",
        "lastScrape": "2026-12-22T06:00:00Z",
        "lastError": "Get http://user:secret@private-host/metrics: connection refused",
    }
    client = api_client_factory(_healthy_status_handler([target]))

    response = client.get("/api/v1/telemetry/status")

    target_status = response.json()["target"]
    assert target_status["state"] == "unhealthy"
    assert target_status["last_scrape_at"] == "2026-12-22T06:00:00Z"
    assert target_status["last_successful_scrape_at"] is None
    assert target_status["scrape_error"] == "Target connection was refused."
    assert "secret" not in response.text
    assert "private-host" not in response.text


def test_telemetry_status_reports_missing_target(api_client_factory) -> None:
    client = api_client_factory(_healthy_status_handler([]))

    response = client.get("/api/v1/telemetry/status")

    assert response.status_code == 200
    assert response.json()["target"]["state"] == "missing"
    assert response.json()["target"]["target_count"] == 0


def test_telemetry_status_reports_not_configured(monkeypatch) -> None:
    monkeypatch.setattr(settings, "prometheus_url", None)
    client = TestClient(app)

    response = client.get("/api/v1/telemetry/status")

    assert response.status_code == 200
    assert response.json()["connectivity"] == "not_configured"
    assert response.json()["readiness"] == "not_configured"
    assert response.json()["target"]["state"] == "not_configured"
    client.close()


def test_telemetry_status_reports_prometheus_timeout(api_client_factory) -> None:
    def timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("private connection detail", request=request)

    client = api_client_factory(timeout_handler)

    response = client.get("/api/v1/telemetry/status")

    assert response.status_code == 200
    assert response.json()["connectivity"] == "unavailable"
    assert response.json()["readiness"] == "unavailable"
    assert response.json()["target"]["state"] == "unavailable"
    assert "private connection detail" not in response.text


def test_telemetry_status_reports_prometheus_http_failure(api_client_factory) -> None:
    def failed_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, text="private server detail")

    client = api_client_factory(failed_handler)

    response = client.get("/api/v1/telemetry/status")

    assert response.status_code == 200
    assert response.json()["connectivity"] == "connected"
    assert response.json()["readiness"] == "not_ready"
    assert response.json()["target"]["state"] == "unavailable"
    assert "private server detail" not in response.text


def test_telemetry_overview_reports_query_error_safely(api_client_factory) -> None:
    def query_error_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"status": "error", "error": "private PromQL or server detail"},
        )

    client = api_client_factory(query_error_handler)

    response = client.get("/api/v1/telemetry/overview?range=15m")

    assert response.status_code == 200
    measurement = response.json()["measurements"][0]
    assert measurement["status"] == "query_failed"
    assert measurement["error"] == "Prometheus query failed."
    assert "private PromQL" not in response.text


def test_telemetry_overview_reports_prometheus_server_error_as_unavailable(
    api_client_factory,
) -> None:
    def failed_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, text="private server detail")

    client = api_client_factory(failed_handler)

    response = client.get("/api/v1/telemetry/overview?range=15m")

    assert response.status_code == 200
    measurement = response.json()["measurements"][0]
    assert measurement["status"] == "unavailable"
    assert measurement["error"] == "Prometheus returned HTTP 503."
    assert "private server detail" not in response.text


def test_telemetry_overview_reports_empty_series_as_no_samples(api_client_factory) -> None:
    def empty_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"status": "success", "data": {"resultType": "matrix", "result": []}},
        )

    client = api_client_factory(empty_handler)

    response = client.get("/api/v1/telemetry/overview?range=1h")

    assert response.status_code == 200
    assert all(item["status"] == "no_samples" for item in response.json()["measurements"])
    assert all(item["series"] == [] for item in response.json()["measurements"])


def test_telemetry_overview_parses_samples_and_queries_bounded_range(
    api_client_factory,
) -> None:
    requests: list[httpx.Request] = []

    def sample_handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        query = request.url.params["query"]
        if query == "sum(rate(http_requests_total[5m]))":
            result = [
                {
                    "metric": {},
                    "values": [[1797919200, "2.5"], [1797919320, "3.0"]],
                }
            ]
        elif query == "sum(rate(http_requests_total[5m])) by (status)":
            result = [{"metric": {"status": "200"}, "values": [[1797919200, "2.0"]]}]
        else:
            result = []
        return httpx.Response(
            200,
            json={"status": "success", "data": {"resultType": "matrix", "result": result}},
        )

    client = api_client_factory(sample_handler)

    response = client.get("/api/v1/telemetry/overview?range=24h")

    assert response.status_code == 200
    overview = response.json()
    request_rate = next(
        item for item in overview["measurements"] if item["name"] == "http_request_rate"
    )
    assert request_rate["status"] == "success"
    assert request_rate["series"][0]["samples"] == [
        {"timestamp": "2026-12-22T06:00:00Z", "value": 2.5},
        {"timestamp": "2026-12-22T06:02:00Z", "value": 3.0},
    ]
    status_breakdown = next(
        item for item in overview["measurements"] if item["name"] == "http_status_breakdown"
    )
    assert status_breakdown["series"][0]["labels"] == {"status": "200"}
    assert len(requests) == 19
    query_request = next(
        request
        for request in requests
        if request.url.params["query"] == "sum(rate(http_requests_total[5m]))"
    )
    assert query_request.url.path == "/api/v1/query_range"
    assert query_request.url.params["step"] == "120"
    range_start = datetime.fromisoformat(query_request.url.params["start"])
    range_end = datetime.fromisoformat(query_request.url.params["end"])
    assert (range_end - range_start).total_seconds() == 24 * 60 * 60
    assert all(request.url.params["query"] != "1" for request in requests)
    assert any(
        "histogram_quantile(0.95" in request.url.params["query"]
        and "by (le, provider, execution_type)" in request.url.params["query"]
        for request in requests
    )


def test_telemetry_overview_rejects_unsupported_range(api_client_factory) -> None:
    def unexpected_handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("Invalid range should not call Prometheus")

    client = api_client_factory(unexpected_handler)

    response = client.get("/api/v1/telemetry/overview?range=30d")

    assert response.status_code == 422
