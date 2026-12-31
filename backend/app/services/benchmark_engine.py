import logging
import time
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session, sessionmaker

from app.database.session import SessionLocal
from app.metrics import (
    benchmark_execution_duration_seconds,
    benchmark_executions_total,
    benchmark_failed_requests_total,
    benchmark_input_tokens_per_second,
    benchmark_output_tokens_per_second,
    benchmark_request_latency_seconds,
    benchmark_requests_processed_total,
)
from app.models.benchmark import BenchmarkRun
from app.providers.benchmark import (
    BenchmarkProvider,
    BenchmarkProviderError,
    BenchmarkRequest,
    BenchmarkResponse,
    SimulatedBenchmarkProvider,
    VLLMBenchmarkProvider,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class BenchmarkMeasurements:
    successful_requests: int
    failed_requests: int
    average_latency_ms: float | None
    minimum_latency_ms: float | None
    maximum_latency_ms: float | None
    p50_latency_ms: float | None
    p95_latency_ms: float | None
    p99_latency_ms: float | None
    requests_per_second: float
    input_tokens_per_second: float | None
    output_tokens_per_second: float | None
    tokens_per_second: float | None
    time_to_first_token_ms: float | None
    execution_duration_seconds: float
    request_latencies_ms: list[float]
    failure_diagnostics: dict[str, int]


def calculate_percentile(values: list[float], percentile: float) -> float | None:
    """Return a linearly interpolated percentile (0-100) of observed timings."""
    if not values:
        return None
    if not 0 <= percentile <= 100:
        raise ValueError("percentile must be between 0 and 100")

    ordered = sorted(values)
    position = (len(ordered) - 1) * percentile / 100
    lower_index = int(position)
    upper_index = min(lower_index + 1, len(ordered) - 1)
    fraction = position - lower_index
    return ordered[lower_index] + (ordered[upper_index] - ordered[lower_index]) * fraction


def execute_benchmark(
    run: BenchmarkRun,
    provider: BenchmarkProvider,
) -> BenchmarkMeasurements:
    request = BenchmarkRequest(
        input_tokens=run.input_tokens,
        output_tokens=run.output_tokens,
        simulated_latency_ms=run.simulated_latency_ms,
    )
    latencies: list[float] = []
    first_token_latencies: list[float] = []
    successful = 0
    failed = 0
    input_token_total = 0
    output_token_total = 0
    token_usage_known = True
    failure_diagnostics: Counter[str] = Counter()
    started = time.perf_counter()

    def execute_one() -> tuple[float, BenchmarkResponse]:
        request_started = time.perf_counter()
        response = provider.execute(request)
        elapsed_ms = (time.perf_counter() - request_started) * 1000
        return elapsed_ms, response

    with ThreadPoolExecutor(max_workers=run.concurrency) as executor:
        futures = [executor.submit(execute_one) for _ in range(run.request_count)]
        for future in as_completed(futures):
            try:
                latency_ms, response = future.result()
            except BenchmarkProviderError as exc:
                failed += 1
                if len(failure_diagnostics) < 10 or exc.diagnostic in failure_diagnostics:
                    failure_diagnostics[exc.diagnostic] += 1
                else:
                    failure_diagnostics["Additional provider errors omitted"] += 1
                logger.warning("Benchmark request failed for run %s", run.id)
            except Exception:
                failed += 1
                logger.warning("Benchmark request failed for run %s", run.id)
            else:
                successful += 1
                latencies.append(latency_ms)
                first_token_ms = response.time_to_first_token_ms
                if first_token_ms is not None:
                    first_token_latencies.append(first_token_ms)
                if response.token_usage_available is False:
                    token_usage_known = False
                elif response.input_tokens is not None and response.output_tokens is not None:
                    input_token_total += response.input_tokens
                    output_token_total += response.output_tokens
                else:
                    input_token_total += run.input_tokens
                    output_token_total += run.output_tokens

    duration = max(time.perf_counter() - started, 1e-12)
    input_tokens_per_second = input_token_total / duration if token_usage_known else None
    output_tokens_per_second = output_token_total / duration if token_usage_known else None
    return BenchmarkMeasurements(
        successful_requests=successful,
        failed_requests=failed,
        average_latency_ms=sum(latencies) / len(latencies) if latencies else None,
        minimum_latency_ms=min(latencies) if latencies else None,
        maximum_latency_ms=max(latencies) if latencies else None,
        p50_latency_ms=calculate_percentile(latencies, 50),
        p95_latency_ms=calculate_percentile(latencies, 95),
        p99_latency_ms=calculate_percentile(latencies, 99),
        requests_per_second=successful / duration,
        input_tokens_per_second=input_tokens_per_second,
        output_tokens_per_second=output_tokens_per_second,
        tokens_per_second=(
            input_tokens_per_second + output_tokens_per_second
            if input_tokens_per_second is not None and output_tokens_per_second is not None
            else None
        ),
        time_to_first_token_ms=(
            sum(first_token_latencies) / len(first_token_latencies)
            if first_token_latencies
            else None
        ),
        execution_duration_seconds=duration,
        request_latencies_ms=latencies,
        failure_diagnostics=dict(failure_diagnostics),
    )


def _update_metrics(run: BenchmarkRun, request_latencies_ms: list[float]) -> None:
    benchmark_executions_total.labels(
        status=run.status,
        provider=run.provider,
        execution_type=run.execution_type,
    ).inc()
    if run.execution_duration_seconds is not None:
        benchmark_execution_duration_seconds.labels(
            provider=run.provider,
            execution_type=run.execution_type,
        ).observe(run.execution_duration_seconds)
    provider_labels = {
        "provider": run.provider,
        "execution_type": run.execution_type,
    }
    benchmark_requests_processed_total.labels(**provider_labels).inc(
        run.successful_requests + run.failed_requests
    )
    benchmark_failed_requests_total.labels(**provider_labels).inc(run.failed_requests)
    if run.status == "completed" and run.requests_per_second is not None:
        if run.input_tokens_per_second is not None:
            benchmark_input_tokens_per_second.labels(**provider_labels).set(
                run.input_tokens_per_second
            )
        if run.output_tokens_per_second is not None:
            benchmark_output_tokens_per_second.labels(**provider_labels).set(
                run.output_tokens_per_second
            )
    for latency_ms in request_latencies_ms:
        benchmark_request_latency_seconds.labels(**provider_labels).observe(latency_ms / 1000)


def execute_claimed_benchmark(
    benchmark_id: int,
    worker_id: str,
    lease_token: str,
    session_factory: sessionmaker[Session] = SessionLocal,
    provider_factory: Callable[[], BenchmarkProvider] | None = None,
) -> None:
    """Execute a claimed benchmark and conditionally persist only the owning lease result."""
    snapshot: BenchmarkRun | None = None
    with session_factory() as db:
        run = db.scalar(
            select(BenchmarkRun).where(
                BenchmarkRun.id == benchmark_id,
                BenchmarkRun.status == "running",
                BenchmarkRun.worker_id == worker_id,
                BenchmarkRun.lease_token == lease_token,
            )
        )
        if run is None:
            return

        snapshot = BenchmarkRun(
            id=run.id,
            benchmark_name=run.benchmark_name,
            provider=run.provider,
            model_name=run.model_name,
            execution_type=run.execution_type,
            server_url=run.server_url,
            status=run.status,
            request_count=run.request_count,
            concurrency=run.concurrency,
            input_tokens=run.input_tokens,
            output_tokens=run.output_tokens,
            simulated_latency_ms=run.simulated_latency_ms,
            successful_requests=run.successful_requests,
            failed_requests=run.failed_requests,
            attempt_count=run.attempt_count,
            max_attempts=run.max_attempts,
            worker_id=run.worker_id,
            lease_token=run.lease_token,
        )

    measurements: BenchmarkMeasurements | None = None
    request_latencies_ms: list[float] = []
    try:
        provider = (
            provider_factory() if provider_factory is not None else _provider_for_run(snapshot)
        )
        measurements = execute_benchmark(snapshot, provider)
    except ValueError:
        logger.warning("Benchmark provider configuration failed for run %s", benchmark_id)
    except Exception:
        logger.exception("Benchmark execution failed for run %s", benchmark_id)

    now = datetime.now(UTC)
    measurement_update: dict[str, object] = {}
    with session_factory.begin() as db:
        owned_run = db.scalar(
            select(BenchmarkRun)
            .where(
                BenchmarkRun.id == benchmark_id,
                BenchmarkRun.status == "running",
                BenchmarkRun.worker_id == worker_id,
                BenchmarkRun.lease_token == lease_token,
            )
            .with_for_update()
        )
        if owned_run is None:
            return

        if measurements is not None:
            measurement_values = asdict(measurements)
            request_latencies_ms = measurement_values.pop("request_latencies_ms")
            failure_diagnostics = measurement_values.pop("failure_diagnostics")
            for field, value in measurement_values.items():
                setattr(owned_run, field, value)
                setattr(snapshot, field, value)
                measurement_update[field] = value

            if measurements.successful_requests == 0:
                if owned_run.attempt_count < owned_run.max_attempts:
                    result_status = "retrying"
                    from app.core.config import settings

                    delay = _retry_delay_seconds(
                        owned_run.attempt_count,
                        settings.benchmark_retry_base_seconds,
                        settings.benchmark_retry_max_seconds,
                    )
                    next_retry_at = now + timedelta(seconds=delay)
                    completed_at = None
                    error_message = _format_failure_summary(
                        measurements.failed_requests,
                        failure_diagnostics,
                    )
                else:
                    result_status = "failed"
                    next_retry_at = None
                    completed_at = now
                    error_message = _format_failure_summary(
                        measurements.failed_requests,
                        failure_diagnostics,
                    )
            else:
                result_status = "completed"
                next_retry_at = None
                completed_at = now
                error_message = (
                    _format_failure_summary(
                        measurements.failed_requests,
                        failure_diagnostics,
                    )
                    if measurements.failed_requests
                    else None
                )
        else:
            owned_run.successful_requests = 0
            owned_run.failed_requests = owned_run.request_count
            owned_run.average_latency_ms = None
            owned_run.minimum_latency_ms = None
            owned_run.maximum_latency_ms = None
            owned_run.p50_latency_ms = None
            owned_run.p95_latency_ms = None
            owned_run.p99_latency_ms = None
            owned_run.requests_per_second = 0
            owned_run.execution_duration_seconds = None
            snapshot.successful_requests = 0
            snapshot.failed_requests = owned_run.request_count
            snapshot.requests_per_second = 0
            snapshot.execution_duration_seconds = None
            measurement_update.update(
                {
                    "successful_requests": 0,
                    "failed_requests": owned_run.request_count,
                    "average_latency_ms": None,
                    "minimum_latency_ms": None,
                    "maximum_latency_ms": None,
                    "p50_latency_ms": None,
                    "p95_latency_ms": None,
                    "p99_latency_ms": None,
                    "requests_per_second": 0,
                    "execution_duration_seconds": None,
                }
            )
            if owned_run.attempt_count < owned_run.max_attempts:
                result_status = "retrying"
                from app.core.config import settings

                delay = _retry_delay_seconds(
                    owned_run.attempt_count,
                    settings.benchmark_retry_base_seconds,
                    settings.benchmark_retry_max_seconds,
                )
                next_retry_at = now + timedelta(seconds=delay)
                completed_at = None
                error_message = "Benchmark execution failed; the job will be retried."
            else:
                result_status = "failed"
                next_retry_at = None
                completed_at = now
                error_message = "Benchmark execution failed after the maximum execution attempts."

        conditional = update(BenchmarkRun).where(
            BenchmarkRun.id == benchmark_id,
            BenchmarkRun.status == "running",
            BenchmarkRun.worker_id == worker_id,
            BenchmarkRun.lease_token == lease_token,
        )
        result_values: dict[str, object] = {
            **measurement_update,
            "status": result_status,
            "completed_at": completed_at,
            "next_retry_at": next_retry_at,
            "heartbeat_at": None,
            "worker_id": None,
            "lease_token": None,
            "error_message": error_message,
        }
        result = db.execute(conditional.values(**result_values))
        if result.rowcount != 1:
            return

        snapshot.status = result_status
        snapshot.completed_at = completed_at
        snapshot.next_retry_at = next_retry_at
        snapshot.error_message = error_message
        snapshot.worker_id = None
        snapshot.lease_token = None

    _update_metrics(snapshot, request_latencies_ms)


def _retry_delay_seconds(attempt_count: int, base_seconds: float, maximum_seconds: float) -> float:
    return min(base_seconds * (2 ** max(attempt_count - 1, 0)), maximum_seconds)


def run_benchmark(
    benchmark_id: int,
    session_factory: sessionmaker[Session] = SessionLocal,
    provider_factory: Callable[[], BenchmarkProvider] | None = None,
) -> None:
    """Run one in-process job; queued work is lost if the API process stops."""
    db = session_factory()
    try:
        run = db.get(BenchmarkRun, benchmark_id)
        if run is None or run.status != "queued":
            return

        run.status = "running"
        run.started_at = datetime.now(UTC)
        db.commit()
        db.refresh(run)

        request_latencies_ms: list[float] = []
        try:
            provider = (
                provider_factory() if provider_factory is not None else _provider_for_run(run)
            )
            measurements = execute_benchmark(run, provider)
        except Exception:
            logger.error("Benchmark execution failed for run %s", benchmark_id)
            run.status = "failed"
            run.error_message = "Benchmark execution failed."
        else:
            measurement_values = asdict(measurements)
            request_latencies_ms = measurement_values.pop("request_latencies_ms")
            failure_diagnostics = measurement_values.pop("failure_diagnostics")
            for field, value in measurement_values.items():
                setattr(run, field, value)
            run.status = "failed" if measurements.successful_requests == 0 else "completed"
            if measurements.failed_requests:
                run.error_message = _format_failure_summary(
                    measurements.failed_requests, failure_diagnostics
                )

        run.completed_at = datetime.now(UTC)
        if run.status == "failed" and run.successful_requests == 0:
            run.failed_requests = run.request_count
        db.commit()
        db.refresh(run)
        _update_metrics(run, request_latencies_ms)
    finally:
        db.close()


def _provider_for_run(run: BenchmarkRun) -> BenchmarkProvider:
    if run.provider == "simulated" and run.execution_type == "SIMULATED":
        return SimulatedBenchmarkProvider()
    if run.provider == "vllm" and run.execution_type == "REAL" and run.server_url:
        return VLLMBenchmarkProvider(server_url=run.server_url, model_name=run.model_name)
    raise ValueError("Unsupported benchmark provider configuration")


def _format_failure_summary(failed_requests: int, diagnostics: dict[str, int]) -> str:
    summary = f"{failed_requests} request(s) failed."
    if not diagnostics:
        return summary

    details = sorted(diagnostics.items(), key=lambda item: (-item[1], item[0]))
    shown = [f"{message} ({count})" for message, count in details[:3]]
    omitted = sum(count for _, count in details[3:])
    if omitted:
        shown.append(f"{omitted} additional provider error(s)")
    unclassified = failed_requests - sum(diagnostics.values())
    if unclassified:
        shown.append(f"{unclassified} other request(s) failed")
    detail_text = "; ".join(shown)
    remaining = 500 - len(summary) - len(" Details: ") - 1
    summary += f" Details: {detail_text[:remaining]}."
    return summary
