from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

TraceStatus = Literal["UNSET", "OK", "ERROR"]


class TraceSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    trace_id: str
    service_name: str | None
    operation_name: str | None
    status: TraceStatus | None
    start_time: datetime | None
    end_time: datetime | None
    duration_ms: float | None
    span_count: int
    error_count: int


class TraceListResponse(BaseModel):
    items: list[TraceSummary]
    total: int
    limit: int
    offset: int
    has_more: bool


class SpanEventResponse(BaseModel):
    id: int
    name: str
    timestamp: datetime | None
    attributes: dict[str, Any]


class SpanResponse(BaseModel):
    span_id: str
    parent_span_id: str | None
    name: str
    kind: int
    kind_name: str
    status_code: int
    status: str
    status_message: str | None
    start_time: datetime | None
    end_time: datetime | None
    duration_ms: float | None
    attributes: dict[str, Any]
    resource_attributes: dict[str, Any]
    scope_attributes: dict[str, Any]
    events: list[SpanEventResponse]


class TraceDetailResponse(TraceSummary):
    resource_attributes: dict[str, Any]
    created_at: datetime
    updated_at: datetime
    spans: list[SpanResponse]


class TraceActivityPoint(BaseModel):
    timestamp: datetime
    count: int


class TraceStatsResponse(BaseModel):
    total_traces: int
    total_spans: int
    error_traces: int
    error_spans: int
    average_duration_ms: float | None
    p95_duration_ms: float | None
    distinct_services: int
    recent_activity: list[TraceActivityPoint]


class OtelPartialSuccess(BaseModel):
    rejectedSpans: int = 0
    errorMessage: str = ""


class OtelExportResponse(BaseModel):
    partialSuccess: OtelPartialSuccess = OtelPartialSuccess()
