import json
import re
from threading import Event, Lock, Thread
from time import sleep

import httpx
import pytest
from app.database.base import Base
from app.database.session import SessionLocal
from app.main import app
from app.metrics import PROMETHEUS_AVAILABLE
from app.models import BenchmarkRun
from app.providers import benchmark as provider_module
from app.providers.benchmark import BenchmarkProviderError, BenchmarkResponse
from app.schemas.benchmark import BenchmarkCreate
from app.services.benchmark_engine import (
    calculate_percentile,
    execute_benchmark,
    run_benchmark,
)
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError
from sqlalchemy import select


def test_benchmark_schema_validation() -> None:
    request = BenchmarkCreate(request_count=4, concurrency=2)
    assert request.provider == "simulated"
    assert request.execution_type == "SIMULATED"

    with pytest.raises(ValidationError):
        BenchmarkCreate(request_count=0)

    with pytest.raises(ValidationError):
        BenchmarkCreate(concurrency=65)

    real_request = BenchmarkCreate(
        provider="vllm",
        execution_type="REAL",
        server_url="http://localhost:8000/v1",
        model_name="real-model",
    )
    assert str(real_request.server_url) == "http://localhost:8000/v1"
    with pytest.raises(ValidationError):
        BenchmarkCreate(provider="vllm")
    with pytest.raises(ValidationError):
        BenchmarkCreate(
            provider="vllm",
            execution_type="SIMULATED",
            server_url="http://localhost:8000/v1",
        )
    with pytest.raises(ValidationError):
        BenchmarkCreate(
            provider="vllm",
            execution_type="REAL",
            server_url="http://user:password@localhost:8000/v1",
        )


def test_benchmark_model_registration() -> None:
    assert BenchmarkRun.__tablename__ == "benchmark_runs"
    assert BenchmarkRun.__tablename__ in Base.metadata.tables


def test_percentile_interpolation() -> None:
    assert calculate_percentile([10, 20, 30, 40], 50) == 25
    assert calculate_percentile([10, 20, 30, 40], 95) == pytest.approx(38.5)
    assert calculate_percentile([], 95) is None


def test_execution_respects_concurrency_and_calculates_throughput() -> None:
    active = 0
    max_active = 0
    lock = Lock()

    class ControlledProvider:
        def execute(self, _request: object) -> BenchmarkResponse:
            nonlocal active, max_active
            with lock:
                active += 1
                max_active = max(max_active, active)
            sleep(0.01)
            with lock:
                active -= 1
            return BenchmarkResponse(time_to_first_token_ms=5)

    run = BenchmarkRun(
        id=1,
        request_count=4,
        concurrency=2,
        input_tokens=10,
        output_tokens=20,
        simulated_latency_ms=10,
    )
    results = execute_benchmark(run, ControlledProvider())

    assert results.successful_requests == 4
    assert results.failed_requests == 0
    assert max_active == 2
    assert results.input_tokens_per_second == pytest.approx(40 / results.execution_duration_seconds)
    assert results.output_tokens_per_second == pytest.approx(
        80 / results.execution_duration_seconds
    )
    assert results.time_to_first_token_ms == 5


def test_execution_uses_actual_provider_token_usage() -> None:
    class UsageProvider:
        def execute(self, _request: object) -> BenchmarkResponse:
            return BenchmarkResponse(
                time_to_first_token_ms=5,
                input_tokens=7,
                output_tokens=3,
                token_usage_available=True,
            )

    run = BenchmarkRun(
        id=1,
        request_count=2,
        concurrency=1,
        input_tokens=10,
        output_tokens=20,
        simulated_latency_ms=0,
    )
    results = execute_benchmark(run, UsageProvider())
    assert results.input_tokens_per_second == pytest.approx(14 / results.execution_duration_seconds)
    assert results.output_tokens_per_second == pytest.approx(6 / results.execution_duration_seconds)


def test_execution_does_not_estimate_missing_real_token_usage() -> None:
    class UsageMissingProvider:
        def execute(self, _request: object) -> BenchmarkResponse:
            return BenchmarkResponse(
                time_to_first_token_ms=5,
                token_usage_available=False,
            )

    run = BenchmarkRun(
        id=1,
        request_count=1,
        concurrency=1,
        input_tokens=10,
        output_tokens=20,
        simulated_latency_ms=0,
    )
    results = execute_benchmark(run, UsageMissingProvider())
    assert results.input_tokens_per_second is None
    assert results.output_tokens_per_second is None
    assert results.tokens_per_second is None


def test_create_benchmark_persists_results_and_lists_history() -> None:
    payload = {
        "benchmark_name": "API benchmark test",
        "model_name": "test-model",
        "request_count": 2,
        "concurrency": 2,
        "input_tokens": 10,
        "output_tokens": 20,
        "simulated_latency_ms": 0,
    }

    with TestClient(app) as client:
        response = client.post("/api/v1/benchmarks", json=payload)

        assert response.status_code == 202
        benchmark_id = response.json()["id"]

        try:
            detail = client.get(f"/api/v1/benchmarks/{benchmark_id}")
            results = client.get(f"/api/v1/benchmarks/{benchmark_id}/results")
            status_response = client.get(f"/api/v1/benchmarks/{benchmark_id}/status")
            history = client.get("/api/v1/benchmarks?limit=10&offset=0")

            assert detail.status_code == results.status_code == 200
            assert status_response.json()["status"] == "completed"
            assert results.json()["successful_requests"] == 2
            assert results.json()["execution_type"] == "SIMULATED"
            assert detail.json()["provider"] == "simulated"
            assert detail.json()["server_url"] is None
            assert results.json()["requests_per_second"] > 0
            assert any(item["id"] == benchmark_id for item in history.json())

            db = SessionLocal()
            try:
                saved_run = db.scalar(select(BenchmarkRun).where(BenchmarkRun.id == benchmark_id))
                assert saved_run is not None
                assert saved_run.status == "completed"
                assert saved_run.successful_requests == 2
            finally:
                db.close()
        finally:
            db = SessionLocal()
            try:
                saved_run = db.get(BenchmarkRun, benchmark_id)
                if saved_run is not None:
                    db.delete(saved_run)
                    db.commit()
            finally:
                db.close()


def test_vllm_benchmark_persists_provider_and_measured_usage(monkeypatch) -> None:
    event_chunks = [
        {"choices": [{"delta": {"content": "ok"}}]},
        {"choices": [], "usage": {"prompt_tokens": 11, "completion_tokens": 2}},
    ]
    body = "".join(f"data: {json.dumps(chunk)}\n\n" for chunk in event_chunks)
    body += "data: [DONE]\n\n"
    actual_client = httpx.Client

    def create_client(*, timeout):
        return actual_client(
            transport=httpx.MockTransport(lambda _request: httpx.Response(200, text=body)),
            timeout=timeout,
        )

    monkeypatch.setattr(provider_module.httpx, "Client", create_client)
    payload = {
        "provider": "vllm",
        "execution_type": "REAL",
        "server_url": "http://localhost:8000/v1",
        "model_name": "measured-model",
        "request_count": 1,
        "input_tokens": 4,
        "output_tokens": 3,
    }

    with TestClient(app) as client:
        response = client.post("/api/v1/benchmarks", json=payload)
        benchmark_id = response.json()["id"]
        status_response = client.get(f"/api/v1/benchmarks/{benchmark_id}/status")
        details = client.get(f"/api/v1/benchmarks/{benchmark_id}")

    assert response.status_code == 202
    try:
        assert status_response.json()["status"] == "completed"
        assert details.json()["provider"] == "vllm"
        assert details.json()["execution_type"] == "REAL"
        assert details.json()["server_url"] == "http://localhost:8000/v1"
        assert details.json()["input_tokens_per_second"] > 0
        db = SessionLocal()
        try:
            saved_run = db.get(BenchmarkRun, benchmark_id)
            assert saved_run is not None
            assert saved_run.provider == "vllm"
            assert saved_run.execution_type == "REAL"
            assert saved_run.server_url == "http://localhost:8000/v1"
            assert saved_run.input_tokens_per_second == pytest.approx(
                11 / saved_run.execution_duration_seconds
            )
            assert saved_run.output_tokens_per_second == pytest.approx(
                2 / saved_run.execution_duration_seconds
            )
        finally:
            db.close()
    finally:
        db = SessionLocal()
        try:
            saved_run = db.get(BenchmarkRun, benchmark_id)
            if saved_run is not None:
                db.delete(saved_run)
                db.commit()
        finally:
            db.close()


def test_unreachable_vllm_endpoint_persists_sanitized_diagnostics(monkeypatch) -> None:
    monkeypatch.setattr(
        provider_module.settings, "vllm_api_key", SecretStr("private-benchmark-key")
    )
    actual_client = httpx.Client

    def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == "http://127.0.0.1:59999/v1/chat/completions"
        raise httpx.ConnectError("[Errno 10061] Connection refused", request=request)

    def create_client(*, timeout):
        return actual_client(transport=httpx.MockTransport(handler), timeout=timeout)

    monkeypatch.setattr(provider_module.httpx, "Client", create_client)
    payload = {
        "provider": "vllm",
        "execution_type": "REAL",
        "server_url": "http://127.0.0.1:59999/v1",
        "model_name": "unreachable-model",
        "request_count": 3,
        "concurrency": 3,
        "input_tokens": 1,
        "output_tokens": 1,
    }

    with TestClient(app) as client:
        response = client.post("/api/v1/benchmarks", json=payload)
        benchmark_id = response.json()["id"]
        details = client.get(f"/api/v1/benchmarks/{benchmark_id}")
        results = client.get(f"/api/v1/benchmarks/{benchmark_id}/results")

    try:
        assert response.status_code == 202
        assert details.status_code == results.status_code == 200
        assert details.json()["status"] == "failed"
        error_message = details.json()["error_message"]
        assert error_message == results.json()["error_message"]
        assert "3 request(s) failed." in error_message
        assert "Connection refused" in error_message
        assert "(3)" in error_message
        assert "private-benchmark-key" not in error_message

        db = SessionLocal()
        try:
            saved_run = db.get(BenchmarkRun, benchmark_id)
            assert saved_run is not None
            assert saved_run.error_message == error_message
            assert len(saved_run.error_message) <= 500
        finally:
            db.close()
    finally:
        db = SessionLocal()
        try:
            saved_run = db.get(BenchmarkRun, benchmark_id)
            if saved_run is not None:
                db.delete(saved_run)
                db.commit()
        finally:
            db.close()


def test_partially_successful_benchmark_keeps_completed_status_and_diagnostics() -> None:
    class PartiallyFailingProvider:
        calls = 0

        def execute(self, _request: object) -> BenchmarkResponse:
            self.calls += 1
            if self.calls == 1:
                return BenchmarkResponse(time_to_first_token_ms=2)
            raise BenchmarkProviderError("vLLM returned HTTP 429. Response: busy")

    db = SessionLocal()
    try:
        run = BenchmarkRun(
            benchmark_name="Partial failure test",
            provider="vllm",
            model_name="test-model",
            execution_type="REAL",
            status="queued",
            request_count=2,
            concurrency=1,
            input_tokens=1,
            output_tokens=1,
            simulated_latency_ms=0,
        )
        db.add(run)
        db.commit()
        db.refresh(run)
        benchmark_id = run.id
    finally:
        db.close()

    try:
        run_benchmark(benchmark_id, provider_factory=PartiallyFailingProvider)
        db = SessionLocal()
        try:
            saved_run = db.get(BenchmarkRun, benchmark_id)
            assert saved_run is not None
            assert saved_run.status == "completed"
            assert saved_run.successful_requests == 1
            assert saved_run.failed_requests == 1
            assert "HTTP 429" in (saved_run.error_message or "")
        finally:
            db.close()
    finally:
        db = SessionLocal()
        try:
            saved_run = db.get(BenchmarkRun, benchmark_id)
            if saved_run is not None:
                db.delete(saved_run)
                db.commit()
        finally:
            db.close()


def test_failed_provider_execution_is_persisted() -> None:
    class FailingProvider:
        def execute(self, _request: object) -> BenchmarkResponse:
            raise RuntimeError("private provider details must not be exposed")

    db = SessionLocal()
    try:
        run = BenchmarkRun(
            benchmark_name="Failure test",
            provider="simulated",
            model_name="test-model",
            execution_type="SIMULATED",
            status="queued",
            request_count=2,
            concurrency=2,
            input_tokens=10,
            output_tokens=10,
            simulated_latency_ms=0,
        )
        db.add(run)
        db.commit()
        db.refresh(run)
        benchmark_id = run.id
    finally:
        db.close()

    try:
        run_benchmark(benchmark_id, provider_factory=FailingProvider)
        db = SessionLocal()
        try:
            saved_run = db.get(BenchmarkRun, benchmark_id)
            assert saved_run is not None
            assert saved_run.status == "failed"
            assert saved_run.failed_requests == 2
            assert "private provider details" not in (saved_run.error_message or "")
        finally:
            db.close()
    finally:
        db = SessionLocal()
        try:
            saved_run = db.get(BenchmarkRun, benchmark_id)
            if saved_run is not None:
                db.delete(saved_run)
                db.commit()
        finally:
            db.close()


def test_execution_status_transitions_are_persisted() -> None:
    started = Event()
    release = Event()

    class PausingProvider:
        def execute(self, _request: object) -> BenchmarkResponse:
            started.set()
            assert release.wait(timeout=3)
            return BenchmarkResponse(time_to_first_token_ms=1)

    db = SessionLocal()
    try:
        run = BenchmarkRun(
            benchmark_name="Transition test",
            provider="simulated",
            model_name="test-model",
            execution_type="SIMULATED",
            status="queued",
            request_count=1,
            concurrency=1,
            input_tokens=1,
            output_tokens=1,
            simulated_latency_ms=0,
        )
        db.add(run)
        db.commit()
        db.refresh(run)
        benchmark_id = run.id
        assert run.status == "queued"
    finally:
        db.close()

    worker = Thread(
        target=run_benchmark,
        kwargs={"benchmark_id": benchmark_id, "provider_factory": PausingProvider},
    )
    try:
        worker.start()
        assert started.wait(timeout=3)
        db = SessionLocal()
        try:
            running = db.get(BenchmarkRun, benchmark_id)
            assert running is not None
            assert running.status == "running"
        finally:
            db.close()
    finally:
        release.set()
        worker.join(timeout=3)

    assert not worker.is_alive()
    db = SessionLocal()
    try:
        completed = db.get(BenchmarkRun, benchmark_id)
        assert completed is not None
        assert completed.status == "completed"
    finally:
        db.close()
        db = SessionLocal()
        try:
            run = db.get(BenchmarkRun, benchmark_id)
            if run is not None:
                db.delete(run)
                db.commit()
        finally:
            db.close()


@pytest.mark.parametrize(
    "endpoint",
    [
        "/api/v1/benchmarks/999999999",
        "/api/v1/benchmarks/999999999/results",
        "/api/v1/benchmarks/999999999/status",
    ],
)
def test_missing_benchmark_endpoints_return_404(endpoint: str) -> None:
    with TestClient(app) as client:
        response = client.get(endpoint)

    assert response.status_code == 404
    assert response.json()["detail"] == "Benchmark not found"


@pytest.mark.skipif(not PROMETHEUS_AVAILABLE, reason="prometheus_client not installed")
def test_benchmark_metrics_are_exported() -> None:
    payload = {"request_count": 1, "simulated_latency_ms": 0}
    with TestClient(app) as client:
        create = client.post("/api/v1/benchmarks", json=payload)
        assert create.status_code == 202
        benchmark_id = create.json()["id"]
        metrics = client.get("/metrics")

    try:
        assert metrics.status_code == 200
        assert "benchmark_executions_total" in metrics.text
        assert "benchmark_requests_processed_total" in metrics.text
        processed_metric = re.search(
            r"^benchmark_requests_processed_total\{[^}]*\}\s+([0-9.eE+-]+)$",
            metrics.text,
            re.MULTILINE,
        )
        assert processed_metric is not None
        assert float(processed_metric.group(1)) > 0
    finally:
        db = SessionLocal()
        try:
            run = db.get(BenchmarkRun, benchmark_id)
            if run is not None:
                db.delete(run)
                db.commit()
        finally:
            db.close()
