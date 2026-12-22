from datetime import datetime
from typing import Literal

from pydantic import BaseModel

RangePreset = Literal["15m", "1h", "6h", "24h", "7d"]
ConnectivityState = Literal["connected", "unavailable", "not_configured"]
ReadinessState = Literal["ready", "not_ready", "unavailable", "not_configured"]
TargetHealthState = Literal["healthy", "unhealthy", "missing", "unavailable", "not_configured"]
MeasurementStatus = Literal["success", "no_samples", "query_failed", "unavailable"]
MeasurementCategory = Literal["http", "inference", "tokens", "latency", "benchmarks"]


class InferScopeTargetStatus(BaseModel):
    job: Literal["inferscope"] = "inferscope"
    state: TargetHealthState
    target_count: int
    last_scrape_at: datetime | None
    last_successful_scrape_at: datetime | None
    scrape_error: str | None


class TelemetryStatusResponse(BaseModel):
    connectivity: ConnectivityState
    readiness: ReadinessState
    target: InferScopeTargetStatus


class TelemetrySample(BaseModel):
    timestamp: datetime
    value: float


class TelemetrySeries(BaseModel):
    labels: dict[str, str]
    samples: list[TelemetrySample]


class TelemetryMeasurement(BaseModel):
    name: str
    category: MeasurementCategory
    description: str
    status: MeasurementStatus
    series: list[TelemetrySeries]
    error: str | None


class TelemetryOverviewResponse(BaseModel):
    range: RangePreset
    start: datetime
    end: datetime
    step_seconds: int
    measurements: list[TelemetryMeasurement]
