import json
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from google.protobuf.json_format import ParseError
from opentelemetry.proto.trace.v1.trace_pb2 import Span as OtlpSpan
from opentelemetry.proto.trace.v1.trace_pb2 import Status as OtlpStatus
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.database.dependencies import get_db
from app.models.trace import Trace
from app.schemas.trace import (
    OtelExportResponse,
    SpanResponse,
    TraceDetailResponse,
    TraceListResponse,
    TraceStatsResponse,
    TraceSummary,
)
from app.services.trace_service import (
    get_trace_detail,
    get_trace_stats,
    parse_otlp_request,
    persist_spans,
    sanitize_attribute_mapping,
    sanitize_exception_text,
)

router = APIRouter()
DbSession = Annotated[Session, Depends(get_db)]
MAX_OTLP_REQUEST_BYTES = 2 * 1024 * 1024


async def _read_otlp_json(request: Request) -> object:
    content_length = request.headers.get("content-length")
    if content_length is not None:
        try:
            declared_length = int(content_length)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid Content-Length header") from exc
        if declared_length < 0:
            raise HTTPException(status_code=400, detail="Invalid Content-Length header")
        if declared_length > MAX_OTLP_REQUEST_BYTES:
            raise HTTPException(status_code=413, detail="OTLP request exceeds the 2 MiB limit")

    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > MAX_OTLP_REQUEST_BYTES:
            raise HTTPException(status_code=413, detail="OTLP request exceeds the 2 MiB limit")
        body.extend(chunk)

    try:
        return json.loads(body.decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ValueError("request body must be valid UTF-8 JSON") from exc


@router.post(
    "/traces/ingest",
    response_model=OtelExportResponse,
    status_code=status.HTTP_200_OK,
    tags=["Agent Traces"],
    summary="Ingest OTLP HTTP JSON traces",
)
async def ingest_traces(request: Request, db: DbSession) -> OtelExportResponse:
    content_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if content_type != "application/json":
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="OTLP HTTP JSON ingestion requires Content-Type: application/json",
        )
    try:
        payload = await _read_otlp_json(request)
        spans = await run_in_threadpool(parse_otlp_request, payload)
    except (ParseError, ValueError, TypeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid OTLP trace request: {sanitize_exception_text(str(exc))[:300]}",
        ) from exc
    await run_in_threadpool(persist_spans, db, spans)
    return OtelExportResponse()


@router.get(
    "/traces/",
    response_model=TraceListResponse,
    tags=["Agent Traces"],
    summary="List persisted trace summaries",
)
def list_traces(
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
    search: Annotated[str | None, Query(max_length=200)] = None,
    service_name: Annotated[str | None, Query(max_length=200)] = None,
    status_filter: Annotated[Literal["UNSET", "OK", "ERROR"] | None, Query(alias="status")] = None,
    operation_name: Annotated[str | None, Query(max_length=200)] = None,
    min_duration_ms: Annotated[float | None, Query(ge=0)] = None,
    max_duration_ms: Annotated[float | None, Query(ge=0)] = None,
    start_time_from: datetime | None = None,
    start_time_to: datetime | None = None,
    errors_only: bool = False,
    sort_by: Literal["start_time", "duration"] = "start_time",
    sort_order: Literal["asc", "desc"] = "desc",
) -> TraceListResponse:
    if min_duration_ms is not None and max_duration_ms is not None:
        if min_duration_ms > max_duration_ms:
            raise HTTPException(status_code=422, detail="min_duration_ms exceeds max_duration_ms")
    if start_time_from and start_time_to and start_time_from > start_time_to:
        raise HTTPException(status_code=422, detail="start_time_from must not exceed start_time_to")
    for value in (start_time_from, start_time_to):
        if value is not None and value.tzinfo is None:
            raise HTTPException(status_code=422, detail="Time filters must include a timezone")

    statement = select(Trace)
    if search and (search_term := search.strip()):
        pattern = f"%{search_term}%"
        statement = statement.where(
            or_(
                Trace.trace_id.ilike(pattern),
                Trace.service_name.ilike(pattern),
                Trace.operation_name.ilike(pattern),
            )
        )
    if service_name:
        statement = statement.where(Trace.service_name.ilike(f"%{service_name}%"))
    if status_filter:
        statement = statement.where(Trace.status == status_filter)
    if operation_name:
        statement = statement.where(Trace.operation_name.ilike(f"%{operation_name}%"))
    if min_duration_ms is not None:
        statement = statement.where(Trace.duration_ms >= min_duration_ms)
    if max_duration_ms is not None:
        statement = statement.where(Trace.duration_ms <= max_duration_ms)
    if start_time_from is not None:
        statement = statement.where(Trace.start_time >= start_time_from)
    if start_time_to is not None:
        statement = statement.where(Trace.start_time <= start_time_to)
    if errors_only:
        statement = statement.where(Trace.error_count > 0)

    total = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
    order_column = Trace.duration_ms if sort_by == "duration" else Trace.start_time
    order = (
        order_column.asc().nullslast() if sort_order == "asc" else order_column.desc().nullslast()
    )
    items = list(
        db.scalars(statement.order_by(order, Trace.trace_id).limit(limit).offset(offset)).all()
    )
    return TraceListResponse(
        items=[TraceSummary.model_validate(trace) for trace in items],
        total=total,
        limit=limit,
        offset=offset,
        has_more=offset + len(items) < total,
    )


@router.get(
    "/traces/stats",
    response_model=TraceStatsResponse,
    tags=["Agent Traces"],
    summary="Get database-derived trace statistics",
)
def trace_stats(db: DbSession) -> TraceStatsResponse:
    return TraceStatsResponse(**get_trace_stats(db))


@router.get(
    "/traces/{trace_id}",
    response_model=TraceDetailResponse,
    tags=["Agent Traces"],
    summary="Retrieve a trace and all persisted spans and events",
)
def trace_detail(trace_id: str, db: DbSession) -> TraceDetailResponse:
    trace = get_trace_detail(db, trace_id)
    if trace is None:
        raise HTTPException(status_code=404, detail="Trace not found")

    ordered_spans = sorted(
        trace.spans,
        key=lambda span: (span.start_time is None, span.start_time, span.span_id),
    )
    spans = [
        SpanResponse(
            span_id=span.span_id,
            parent_span_id=span.parent_span_id,
            name=span.name,
            kind=span.kind,
            kind_name=OtlpSpan.SpanKind.Name(span.kind),
            status_code=span.status_code,
            status=OtlpStatus.StatusCode.Name(span.status_code),
            status_message=(
                sanitize_exception_text(span.status_message) if span.status_message else None
            ),
            start_time=span.start_time,
            end_time=span.end_time,
            duration_ms=span.duration_ms,
            attributes=sanitize_attribute_mapping(span.attributes),
            resource_attributes=sanitize_attribute_mapping(span.resource_attributes),
            scope_attributes=sanitize_attribute_mapping(span.scope_attributes),
            events=[
                {
                    "id": event.id,
                    "name": event.name,
                    "timestamp": event.timestamp,
                    "attributes": sanitize_attribute_mapping(event.attributes),
                }
                for event in sorted(span.events, key=lambda item: item.event_index)
            ],
        )
        for span in ordered_spans
    ]
    return TraceDetailResponse(
        **TraceSummary.model_validate(trace).model_dump(),
        resource_attributes=sanitize_attribute_mapping(trace.resource_attributes),
        created_at=trace.created_at,
        updated_at=trace.updated_at,
        spans=spans,
    )
