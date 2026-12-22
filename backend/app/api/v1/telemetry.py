import asyncio
import math
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

import httpx
from fastapi import APIRouter, Depends, Query

from app.core.config import settings
from app.schemas.telemetry import (
    InferScopeTargetStatus,
    MeasurementCategory,
    MeasurementStatus,
    RangePreset,
    ReadinessState,
    TelemetryMeasurement,
    TelemetryOverviewResponse,
    TelemetrySample,
    TelemetrySeries,
    TelemetryStatusResponse,
)

router = APIRouter(prefix="/telemetry", tags=["Telemetry"])

_RANGE_SECONDS: dict[RangePreset, int] = {
    "15m": 15 * 60,
    "1h": 60 * 60,
    "6h": 6 * 60 * 60,
    "24h": 24 * 60 * 60,
    "7d": 7 * 24 * 60 * 60,
}
_RATE_WINDOWS: dict[RangePreset, str] = {
    "15m": "1m",
    "1h": "2m",
    "6h": "5m",
    "24h": "5m",
    "7d": "15m",
}
_QUERY_STEPS: dict[RangePreset, int] = {
    "15m": 15,
    "1h": 30,
    "6h": 60,
    "24h": 120,
    "7d": 600,
}

_QUERY_FAILED = "Prometheus query failed."
_INVALID_RESPONSE = "Prometheus returned an invalid response."
_UNAVAILABLE = "Prometheus is unavailable."


@dataclass(frozen=True)
class _ApiResult:
    response: httpx.Response | None
    data: dict[str, object] | None
    error: str | None


@dataclass(frozen=True)
class _QueryDefinition:
    name: str
    category: MeasurementCategory
    description: str
    expression: str


async def get_prometheus_client() -> AsyncIterator[httpx.AsyncClient | None]:
    if settings.prometheus_url is None:
        yield None
        return

    base_url = f"{str(settings.prometheus_url).rstrip('/')}/"
    timeout = httpx.Timeout(settings.prometheus_request_timeout_seconds)
    async with httpx.AsyncClient(base_url=base_url, timeout=timeout) as client:
        yield client


async def _get_json(
    client: httpx.AsyncClient,
    path: str,
    params: dict[str, str] | None = None,
) -> _ApiResult:
    response, error = await _get_response(client, path, params)
    if error or response is None:
        return _ApiResult(response=response, data=None, error=error or _UNAVAILABLE)
    if not response.is_success:
        return _ApiResult(
            response=response,
            data=None,
            error=f"Prometheus returned HTTP {response.status_code}.",
        )

    try:
        payload = response.json()
    except ValueError:
        return _ApiResult(response=response, data=None, error=_INVALID_RESPONSE)

    if not isinstance(payload, dict):
        return _ApiResult(response=response, data=None, error=_INVALID_RESPONSE)
    if payload.get("status") != "success":
        return _ApiResult(response=response, data=None, error=_QUERY_FAILED)
    return _ApiResult(response=response, data=payload, error=None)


async def _get_response(
    client: httpx.AsyncClient,
    path: str,
    params: dict[str, str] | None = None,
) -> tuple[httpx.Response | None, str | None]:
    try:
        response = await client.get(path, params=params)
    except httpx.TimeoutException:
        return None, "Prometheus request timed out."
    except httpx.HTTPError:
        return None, _UNAVAILABLE
    return response, None


def _prometheus_timestamp(value: object) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        timestamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if timestamp.tzinfo is None:
        return timestamp.replace(tzinfo=UTC)
    return timestamp.astimezone(UTC)


def _safe_scrape_error(value: object) -> str | None:
    if not isinstance(value, str) or not value:
        return None
    lowered = value.lower()
    if "timeout" in lowered or "deadline exceeded" in lowered:
        return "Target scrape timed out."
    if "connection refused" in lowered:
        return "Target connection was refused."
    if "no such host" in lowered or "name or service not known" in lowered:
        return "Target hostname could not be resolved."
    if "x509" in lowered or "certificate" in lowered:
        return "Target TLS certificate validation failed."
    return "Prometheus reports a target scrape error."


def _parse_target_status(
    result: _ApiResult,
) -> InferScopeTargetStatus:
    if result.error or result.data is None:
        return InferScopeTargetStatus(
            state="unavailable",
            target_count=0,
            last_scrape_at=None,
            last_successful_scrape_at=None,
            scrape_error=result.error or _INVALID_RESPONSE,
        )

    data = result.data.get("data")
    if not isinstance(data, dict) or not isinstance(data.get("activeTargets"), list):
        return InferScopeTargetStatus(
            state="unavailable",
            target_count=0,
            last_scrape_at=None,
            last_successful_scrape_at=None,
            scrape_error=_INVALID_RESPONSE,
        )

    targets = []
    for target in data["activeTargets"]:
        if not isinstance(target, dict) or not isinstance(target.get("labels"), dict):
            return InferScopeTargetStatus(
                state="unavailable",
                target_count=0,
                last_scrape_at=None,
                last_successful_scrape_at=None,
                scrape_error=_INVALID_RESPONSE,
            )
        labels = target.get("labels")
        if labels.get("job") == "inferscope":
            targets.append(target)

    if not targets:
        return InferScopeTargetStatus(
            state="missing",
            target_count=0,
            last_scrape_at=None,
            last_successful_scrape_at=None,
            scrape_error=None,
        )

    health = [target.get("health") for target in targets]
    state: Literal["healthy", "unhealthy"] = (
        "healthy" if all(value == "up" for value in health) else "unhealthy"
    )
    scrape_times = [
        timestamp
        for target in targets
        if (timestamp := _prometheus_timestamp(target.get("lastScrape"))) is not None
    ]
    successful_times = [
        timestamp
        for target in targets
        if target.get("health") == "up"
        and (timestamp := _prometheus_timestamp(target.get("lastScrape"))) is not None
    ]
    scrape_errors = [
        summary
        for target in targets
        if (summary := _safe_scrape_error(target.get("lastError"))) is not None
    ]
    return InferScopeTargetStatus(
        state=state,
        target_count=len(targets),
        last_scrape_at=max(scrape_times) if scrape_times else None,
        last_successful_scrape_at=max(successful_times) if successful_times else None,
        scrape_error=scrape_errors[0] if scrape_errors else None,
    )


@router.get("/status", response_model=TelemetryStatusResponse)
async def get_telemetry_status(
    client: Annotated[httpx.AsyncClient | None, Depends(get_prometheus_client)],
) -> TelemetryStatusResponse:
    if client is None:
        return TelemetryStatusResponse(
            connectivity="not_configured",
            readiness="not_configured",
            target=InferScopeTargetStatus(
                state="not_configured",
                target_count=0,
                last_scrape_at=None,
                last_successful_scrape_at=None,
                scrape_error=None,
            ),
        )

    healthy_result, ready_result, targets_result = await asyncio.gather(
        _get_response(client, "/-/healthy"),
        _get_response(client, "/-/ready"),
        _get_json(client, "/api/v1/targets", params={"state": "active"}),
    )
    connected = any(
        response is not None
        for response in (healthy_result[0], ready_result[0], targets_result.response)
    )
    ready_response, ready_error = ready_result
    if ready_error:
        readiness: ReadinessState = "not_ready" if ready_response is not None else "unavailable"
    elif ready_response is not None and ready_response.is_success:
        readiness = "ready"
    else:
        readiness = "not_ready"

    return TelemetryStatusResponse(
        connectivity="connected" if connected else "unavailable",
        readiness=readiness,
        target=_parse_target_status(targets_result),
    )


def _query_definitions(range_preset: RangePreset) -> tuple[_QueryDefinition, ...]:
    rate_window = _RATE_WINDOWS[range_preset]
    definitions = [
        _QueryDefinition(
            "http_request_rate",
            "http",
            "HTTP requests per second.",
            f"sum(rate(http_requests_total[{rate_window}]))",
        ),
        _QueryDefinition(
            "http_status_breakdown",
            "http",
            "HTTP requests per second by status code.",
            f"sum(rate(http_requests_total[{rate_window}])) by (status)",
        ),
        _QueryDefinition(
            "http_error_rate",
            "http",
            "HTTP 4xx and 5xx requests per second.",
            f'sum(rate(http_requests_total{{status=~"4..|5.."}}[{rate_window}]))',
        ),
        _QueryDefinition(
            "inference_recorded_event_rate",
            "inference",
            "Recorded inference events per second; not live model-server request telemetry.",
            f"sum(rate(inference_requests_total[{rate_window}]))",
        ),
        _QueryDefinition(
            "inference_recorded_breakdown",
            "inference",
            "Recorded inference events per second by provider and status.",
            f"sum(rate(inference_requests_total[{rate_window}])) by (provider, status)",
        ),
        _QueryDefinition(
            "recorded_input_token_rate",
            "tokens",
            "Recorded inference input tokens per second; not model-server generation telemetry.",
            f"sum(rate(input_tokens_total[{rate_window}])) by (provider)",
        ),
        _QueryDefinition(
            "recorded_output_token_rate",
            "tokens",
            "Recorded inference output tokens per second; not model-server generation telemetry.",
            f"sum(rate(output_tokens_total[{rate_window}])) by (provider)",
        ),
    ]

    for percentile, quantile in (("p50", 0.5), ("p95", 0.95), ("p99", 0.99)):
        definitions.append(
            _QueryDefinition(
                f"recorded_inference_latency_{percentile}",
                "latency",
                (
                    "Recorded inference latency histogram percentile in seconds; "
                    "not newly executed model latency."
                ),
                f"histogram_quantile({quantile}, "
                f"sum(rate(inference_request_duration_seconds_bucket[{rate_window}])) "
                "by (le, provider))",
            )
        )

    definitions.extend(
        [
            _QueryDefinition(
                "benchmark_execution_rate",
                "benchmarks",
                "Benchmark executions per second by status, provider, and execution type.",
                f"sum(rate(benchmark_executions_total[{rate_window}])) "
                "by (status, provider, execution_type)",
            ),
            _QueryDefinition(
                "benchmark_execution_count",
                "benchmarks",
                (
                    "Benchmark executions counted over each rate window by status, "
                    "provider, and execution type."
                ),
                f"sum(increase(benchmark_executions_total[{rate_window}])) "
                "by (status, provider, execution_type)",
            ),
            _QueryDefinition(
                "benchmark_processed_request_rate",
                "benchmarks",
                "Processed benchmark requests per second by provider and execution type.",
                f"sum(rate(benchmark_requests_processed_total[{rate_window}])) "
                "by (provider, execution_type)",
            ),
            _QueryDefinition(
                "benchmark_failed_request_rate",
                "benchmarks",
                "Failed benchmark requests per second by provider and execution type.",
                f"sum(rate(benchmark_failed_requests_total[{rate_window}])) "
                "by (provider, execution_type)",
            ),
        ]
    )
    for percentile, quantile in (("p50", 0.5), ("p95", 0.95), ("p99", 0.99)):
        definitions.append(
            _QueryDefinition(
                f"benchmark_request_latency_{percentile}",
                "benchmarks",
                "Benchmark request latency histogram percentile in seconds.",
                f"histogram_quantile({quantile}, "
                f"sum(rate(benchmark_request_latency_seconds_bucket[{rate_window}])) "
                "by (le, provider, execution_type))",
            )
        )
    definitions.extend(
        [
            _QueryDefinition(
                "benchmark_input_tokens_per_second",
                "benchmarks",
                (
                    "Input token throughput gauge from the latest completed benchmark "
                    "by provider and execution type."
                ),
                "benchmark_input_tokens_per_second",
            ),
            _QueryDefinition(
                "benchmark_output_tokens_per_second",
                "benchmarks",
                (
                    "Output token throughput gauge from the latest completed benchmark "
                    "by provider and execution type."
                ),
                "benchmark_output_tokens_per_second",
            ),
        ]
    )
    return tuple(definitions)


def _parse_matrix(data: dict[str, object]) -> list[TelemetrySeries] | None:
    result_data = data.get("data")
    if (
        not isinstance(result_data, dict)
        or result_data.get("resultType") != "matrix"
        or not isinstance(result_data.get("result"), list)
    ):
        return None

    series: list[TelemetrySeries] = []
    for item in result_data["result"]:
        if not isinstance(item, dict) or not isinstance(item.get("metric"), dict):
            return None
        metric = item["metric"]
        if not all(
            isinstance(key, str) and isinstance(value, str) for key, value in metric.items()
        ):
            return None
        values = item.get("values")
        if not isinstance(values, list):
            return None

        samples: list[TelemetrySample] = []
        for sample in values:
            if not isinstance(sample, list) or len(sample) != 2:
                return None
            timestamp_value, raw_value = sample
            if isinstance(timestamp_value, bool) or not isinstance(
                timestamp_value, (int, float, str)
            ):
                return None
            if not isinstance(raw_value, str):
                return None
            try:
                timestamp = datetime.fromtimestamp(float(timestamp_value), tz=UTC)
                value = float(raw_value)
            except (OSError, OverflowError, TypeError, ValueError):
                return None
            if math.isfinite(value):
                samples.append(TelemetrySample(timestamp=timestamp, value=value))
        if samples:
            series.append(TelemetrySeries(labels=metric, samples=samples))
    return series


async def _run_query(
    client: httpx.AsyncClient,
    definition: _QueryDefinition,
    start: datetime,
    end: datetime,
    step_seconds: int,
) -> TelemetryMeasurement:
    result = await _get_json(
        client,
        "/api/v1/query_range",
        params={
            "query": definition.expression,
            "start": start.isoformat(),
            "end": end.isoformat(),
            "step": str(step_seconds),
        },
    )
    if result.error or result.data is None:
        status: MeasurementStatus = (
            "unavailable"
            if result.response is None or result.response.status_code >= 500
            else "query_failed"
        )
        return TelemetryMeasurement(
            name=definition.name,
            category=definition.category,
            description=definition.description,
            status=status,
            series=[],
            error=result.error or _QUERY_FAILED,
        )

    series = _parse_matrix(result.data)
    if series is None:
        return TelemetryMeasurement(
            name=definition.name,
            category=definition.category,
            description=definition.description,
            status="query_failed",
            series=[],
            error=_INVALID_RESPONSE,
        )
    if not series:
        return TelemetryMeasurement(
            name=definition.name,
            category=definition.category,
            description=definition.description,
            status="no_samples",
            series=[],
            error=None,
        )
    return TelemetryMeasurement(
        name=definition.name,
        category=definition.category,
        description=definition.description,
        status="success",
        series=series,
        error=None,
    )


@router.get("/overview", response_model=TelemetryOverviewResponse)
async def get_telemetry_overview(
    client: Annotated[httpx.AsyncClient | None, Depends(get_prometheus_client)],
    range_preset: Annotated[RangePreset, Query(alias="range")] = "1h",
) -> TelemetryOverviewResponse:
    end = datetime.now(UTC)
    start = end - timedelta(seconds=_RANGE_SECONDS[range_preset])
    step_seconds = _QUERY_STEPS[range_preset]
    if client is None:
        measurements = [
            TelemetryMeasurement(
                name=definition.name,
                category=definition.category,
                description=definition.description,
                status="unavailable",
                series=[],
                error="Prometheus is not configured.",
            )
            for definition in _query_definitions(range_preset)
        ]
    else:
        definitions = _query_definitions(range_preset)
        measurements = list(
            await asyncio.gather(
                *(
                    _run_query(client, definition, start, end, step_seconds)
                    for definition in definitions
                )
            )
        )
    return TelemetryOverviewResponse(
        range=range_preset,
        start=start,
        end=end,
        step_seconds=step_seconds,
        measurements=measurements,
    )
