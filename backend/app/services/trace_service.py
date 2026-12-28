import base64
import math
import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from google.protobuf.json_format import ParseDict
from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import ExportTraceServiceRequest
from opentelemetry.proto.trace.v1.trace_pb2 import Span as OtlpSpan
from opentelemetry.proto.trace.v1.trace_pb2 import Status as OtlpStatus
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session, selectinload

from app.models.trace import Span, SpanEvent, Trace

_QUOTED_ABSOLUTE_PATH = re.compile(
    r"(?P<quote>['\"])(?P<path>(?:[A-Za-z]:[\\/]|\\\\|/(?!/))[^'\"\r\n]*?)(?P=quote)"
)
_ABSOLUTE_PATH = re.compile(r"(?<![\w:>/])(?:[A-Za-z]:[\\/]|\\\\|/(?!/))[^\s,;\"'<>]+")
_SENSITIVE_ASSIGNMENT = re.compile(
    r"(?i)\b((?:[a-z0-9_]*_)?(?:api[_-]?key|access[_-]?token|refresh[_-]?token|"
    r"client[_-]?secret|private[_-]?key|secret[_-]?access[_-]?key|database[_-]?url|"
    r"connection[_-]?string|"
    r"authorization|password|passwd|secret|credential|credentials|dsn|token))"
    r"(\s*[:=]\s*)(?:Bearer\s+)?(\"[^\"]*\"|'[^']*'|[^\s,;]+)"
)
_BEARER_CREDENTIAL = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]+")
_URL_CREDENTIAL = re.compile(r"(?i)\b(https?|postgres(?:ql)?|redis)://[^/\s:@]+:[^/\s@]+@")
_SENSITIVE_KEY_PARTS = {
    "authorization",
    "cookie",
    "credential",
    "credentials",
    "dsn",
    "password",
    "passwd",
    "secret",
}
_SENSITIVE_KEY_PAIRS = frozenset(
    {
        "access_key",
        "access_token",
        "api_key",
        "client_secret",
        "connection_string",
        "database_url",
        "private_key",
        "proxy_authorization",
        "refresh_token",
    }
)
_CONCATENATED_UPPER_SENSITIVE_KEYS = frozenset(
    {
        "APIKEY",
        "ACCESSTOKEN",
        "REFRESHTOKEN",
        "CLIENTSECRET",
        "PRIVATEKEY",
        "DATABASEURL",
        "CONNECTIONSTRING",
    }
)
_CAMEL_CASE_BOUNDARY = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")


def _path_basename(path: str) -> str:
    trimmed_path = path.rstrip(".,;)")
    basename = re.split(r"[\\/]", trimmed_path)[-1]
    return f"<path>/{basename}" if basename else "<path>"


def sanitize_exception_text(value: str) -> str:
    """Remove absolute local paths and credential-like values from diagnostics."""
    value = _QUOTED_ABSOLUTE_PATH.sub(
        lambda match: (
            f"{match.group('quote')}{_path_basename(match.group('path'))}{match.group('quote')}"
        ),
        value,
    )
    value = _ABSOLUTE_PATH.sub(lambda match: _path_basename(match.group()), value)
    value = _SENSITIVE_ASSIGNMENT.sub(r"\1\2[REDACTED]", value)
    value = _BEARER_CREDENTIAL.sub("Bearer [REDACTED]", value)
    return _URL_CREDENTIAL.sub(r"\1://[REDACTED]@", value)


def _normalize_attribute_key(key: str) -> str:
    camel_normalized = _CAMEL_CASE_BOUNDARY.sub("_", key)
    return re.sub(r"[._-]+", "_", camel_normalized).lower()


def _is_sensitive_attribute(key: str) -> bool:
    if any(segment in _CONCATENATED_UPPER_SENSITIVE_KEYS for segment in re.split(r"[._-]+", key)):
        return True

    normalized = _normalize_attribute_key(key)
    parts = {part for part in normalized.split("_") if part}
    if parts & _SENSITIVE_KEY_PARTS:
        return True
    return any(pair in normalized for pair in _SENSITIVE_KEY_PAIRS) or (
        "token" in parts and "count" not in parts
    )


def _sanitize_attribute_value(value: Any, *, exception_diagnostic: bool = False) -> Any:
    if isinstance(value, str):
        if exception_diagnostic:
            return sanitize_exception_text(value)
        safe_value = _SENSITIVE_ASSIGNMENT.sub(r"\1\2[REDACTED]", value)
        safe_value = _BEARER_CREDENTIAL.sub("Bearer [REDACTED]", safe_value)
        return _URL_CREDENTIAL.sub(r"\1://[REDACTED]@", safe_value)
    if isinstance(value, list):
        return [
            _sanitize_attribute_value(item, exception_diagnostic=exception_diagnostic)
            for item in value
        ]
    if isinstance(value, dict):
        return {
            key: (
                "[REDACTED]"
                if isinstance(key, str) and _is_sensitive_attribute(key)
                else _sanitize_attribute_value(item, exception_diagnostic=exception_diagnostic)
            )
            for key, item in value.items()
        }
    return value


@dataclass(frozen=True)
class ParsedEvent:
    name: str
    timestamp: datetime | None
    attributes: dict[str, Any]


@dataclass(frozen=True)
class ParsedSpan:
    trace_id: str
    span_id: str
    parent_span_id: str | None
    name: str
    kind: int
    status_code: int
    status_message: str | None
    start_time: datetime | None
    end_time: datetime | None
    duration_ms: float | None
    attributes: dict[str, Any]
    resource_attributes: dict[str, Any]
    scope_attributes: dict[str, Any]
    events: list[ParsedEvent]


def _timestamp(unix_nano: int) -> datetime | None:
    if unix_nano == 0:
        return None
    try:
        return datetime.fromtimestamp(unix_nano // 1_000_000_000, tz=UTC) + timedelta(
            microseconds=(unix_nano % 1_000_000_000) // 1_000
        )
    except (OverflowError, OSError, ValueError) as error:
        raise ValueError("OTLP timestamp is outside the supported datetime range") from error


def _any_value(value: Any) -> Any:
    selected = value.WhichOneof("value")
    if selected == "string_value":
        return value.string_value
    if selected == "bool_value":
        return value.bool_value
    if selected == "int_value":
        return value.int_value
    if selected == "double_value":
        number = value.double_value
        if not math.isfinite(number):
            return str(number)
        return number
    if selected == "bytes_value":
        return {"bytes_base64": base64.b64encode(value.bytes_value).decode("ascii")}
    if selected == "array_value":
        return [_any_value(item) for item in value.array_value.values]
    if selected == "kvlist_value":
        return _attributes(value.kvlist_value.values)
    return None


def _attributes(key_values: Any) -> dict[str, Any]:
    return sanitize_attribute_mapping({item.key: _any_value(item.value) for item in key_values})


def sanitize_attribute_mapping(attributes: dict[str, Any]) -> dict[str, Any]:
    """Sanitize incoming or stored OTLP attributes before persistence or display."""
    safe_attributes = {}
    for key, value in attributes.items():
        if _is_sensitive_attribute(key):
            safe_attributes[key] = "[REDACTED]"
        else:
            safe_attributes[key] = _sanitize_attribute_value(
                value,
                exception_diagnostic=key in {"exception.message", "exception.stacktrace"},
            )
    return safe_attributes


def _normalize_otlp_json_ids(value: Any) -> Any:
    """Adapt OTLP's hex JSON IDs to protobuf JSON's base64 bytes mapping."""
    if isinstance(value, list):
        return [_normalize_otlp_json_ids(item) for item in value]
    if not isinstance(value, dict):
        return value
    normalized: dict[str, Any] = {}
    for key, item in value.items():
        expected_hex_length = {"traceId": 32, "spanId": 16, "parentSpanId": 16}.get(key)
        if (
            expected_hex_length is not None
            and isinstance(item, str)
            and len(item) == expected_hex_length
        ):
            try:
                decoded = bytes.fromhex(item)
            except ValueError:
                pass
            else:
                normalized[key] = base64.b64encode(decoded).decode("ascii")
                continue
        normalized[key] = _normalize_otlp_json_ids(item)
    return normalized


def _parse_span(
    span: OtlpSpan,
    resource_attributes: dict[str, Any],
    scope_attributes: dict[str, Any],
) -> ParsedSpan:
    if len(span.trace_id) != 16 or not any(span.trace_id):
        raise ValueError("Every OTLP span must have a non-zero 16-byte traceId")
    if len(span.span_id) != 8 or not any(span.span_id):
        raise ValueError("Every OTLP span must have a non-zero 8-byte spanId")
    if span.parent_span_id and (len(span.parent_span_id) != 8 or not any(span.parent_span_id)):
        raise ValueError("An OTLP parentSpanId must be an 8-byte non-zero ID")
    if span.kind not in OtlpSpan.SpanKind.values():
        raise ValueError(f"Unsupported OTLP span kind: {span.kind}")
    if span.status.code not in OtlpStatus.StatusCode.values():
        raise ValueError(f"Unsupported OTLP status code: {span.status.code}")

    start_time = _timestamp(span.start_time_unix_nano)
    end_time = _timestamp(span.end_time_unix_nano)
    if (
        span.start_time_unix_nano
        and span.end_time_unix_nano
        and span.end_time_unix_nano < span.start_time_unix_nano
    ):
        raise ValueError("OTLP span endTimeUnixNano precedes startTimeUnixNano")
    duration_ms = (
        (span.end_time_unix_nano - span.start_time_unix_nano) / 1_000_000
        if span.start_time_unix_nano and span.end_time_unix_nano
        else None
    )

    events = [
        ParsedEvent(
            name=event.name,
            timestamp=_timestamp(event.time_unix_nano),
            attributes=_attributes(event.attributes),
        )
        for event in span.events
    ]
    return ParsedSpan(
        trace_id=span.trace_id.hex(),
        span_id=span.span_id.hex(),
        parent_span_id=span.parent_span_id.hex() if span.parent_span_id else None,
        name=span.name,
        kind=span.kind,
        status_code=span.status.code,
        status_message=sanitize_exception_text(span.status.message) or None,
        start_time=start_time,
        end_time=end_time,
        duration_ms=duration_ms,
        attributes=_attributes(span.attributes),
        resource_attributes=resource_attributes,
        scope_attributes=scope_attributes,
        events=events,
    )


def parse_otlp_request(payload: object) -> list[ParsedSpan]:
    """Validate and parse OTLP JSON with the generated OpenTelemetry protobuf schema."""
    if not isinstance(payload, dict):
        raise ValueError("OTLP request body must be a JSON object")
    request = ParseDict(_normalize_otlp_json_ids(payload), ExportTraceServiceRequest())
    parsed: list[ParsedSpan] = []
    for resource_spans in request.resource_spans:
        resource_attributes = _attributes(resource_spans.resource.attributes)
        for scope_spans in resource_spans.scope_spans:
            scope_attributes = {
                "name": scope_spans.scope.name or None,
                "version": scope_spans.scope.version or None,
                "schema_url": scope_spans.schema_url or resource_spans.schema_url or None,
                "attributes": _attributes(scope_spans.scope.attributes),
            }
            parsed.extend(
                _parse_span(span, resource_attributes, scope_attributes)
                for span in scope_spans.spans
            )
    return parsed


def persist_spans(db: Session, spans: list[ParsedSpan]) -> int:
    """Atomically upsert a batch of spans and refresh summaries for touched traces."""
    if not spans:
        return 0

    trace_ids = sorted({span.trace_id for span in spans})
    with db.begin():
        for trace_id in trace_ids:
            db.execute(
                pg_insert(Trace)
                .values(trace_id=trace_id, resource_attributes={})
                .on_conflict_do_nothing(index_elements=[Trace.trace_id])
            )
            db.scalar(select(Trace).where(Trace.trace_id == trace_id).with_for_update())

        for span in spans:
            values = {
                "trace_id": span.trace_id,
                "span_id": span.span_id,
                "parent_span_id": span.parent_span_id,
                "name": span.name,
                "kind": span.kind,
                "status_code": span.status_code,
                "status_message": span.status_message,
                "start_time": span.start_time,
                "end_time": span.end_time,
                "duration_ms": span.duration_ms,
                "attributes": span.attributes,
                "resource_attributes": span.resource_attributes,
                "scope_attributes": span.scope_attributes,
            }
            db.execute(
                pg_insert(Span)
                .values(**values)
                .on_conflict_do_update(
                    constraint="uq_spans_trace_id_span_id",
                    set_={
                        key: value
                        for key, value in values.items()
                        if key not in {"trace_id", "span_id"}
                    },
                )
            )
            db.execute(
                delete(SpanEvent).where(
                    SpanEvent.trace_id == span.trace_id,
                    SpanEvent.span_id == span.span_id,
                )
            )
            db.add_all(
                SpanEvent(
                    trace_id=span.trace_id,
                    span_id=span.span_id,
                    event_index=index,
                    name=event.name,
                    timestamp=event.timestamp,
                    attributes=event.attributes,
                )
                for index, event in enumerate(span.events)
            )

        for trace_id in trace_ids:
            _refresh_summary(db, trace_id)
    return len(spans)


def _refresh_summary(db: Session, trace_id: str) -> None:
    summary = db.execute(
        select(
            func.count(Span.id),
            func.count(Span.id).filter(Span.status_code == OtlpStatus.STATUS_CODE_ERROR),
            func.min(Span.start_time),
            func.max(Span.end_time),
        ).where(Span.trace_id == trace_id)
    ).one()
    total, errors, start_time, end_time = summary
    root = db.scalar(
        select(Span)
        .where(Span.trace_id == trace_id, Span.parent_span_id.is_(None))
        .order_by(Span.start_time.asc().nulls_last(), Span.span_id)
        .limit(1)
    )
    earliest = root or db.scalar(
        select(Span)
        .where(Span.trace_id == trace_id)
        .order_by(Span.start_time.asc().nulls_last(), Span.span_id)
        .limit(1)
    )
    trace = db.scalar(select(Trace).where(Trace.trace_id == trace_id))
    assert trace is not None

    trace.span_count = total
    trace.error_count = errors
    trace.status = (
        OtlpStatus.StatusCode.Name(root.status_code).removeprefix("STATUS_CODE_")
        if root is not None
        else None
    )
    trace.start_time = start_time
    trace.end_time = end_time
    trace.duration_ms = (
        (end_time - start_time).total_seconds() * 1000
        if start_time is not None and end_time is not None and end_time >= start_time
        else None
    )
    trace.operation_name = root.name if root is not None else None
    resource_attributes = earliest.resource_attributes if earliest is not None else {}
    root_attributes = root.resource_attributes if root is not None else resource_attributes
    trace.resource_attributes = root_attributes
    service_name = root_attributes.get("service.name")
    if not isinstance(service_name, str):
        service_name = resource_attributes.get("service.name")
    trace.service_name = service_name if isinstance(service_name, str) else None
    trace.updated_at = datetime.now(UTC)


def get_trace_stats(db: Session) -> dict[str, Any]:
    total_spans, error_spans = db.execute(
        select(
            func.count(Span.id),
            func.count(Span.id).filter(Span.status_code == OtlpStatus.STATUS_CODE_ERROR),
        )
    ).one()
    total_traces, error_traces, average, p95, services = db.execute(
        select(
            func.count(Trace.id),
            func.count(Trace.id).filter(Trace.status == "ERROR"),
            func.avg(Trace.duration_ms),
            func.percentile_cont(0.95).within_group(Trace.duration_ms),
            func.count(func.distinct(Trace.service_name)),
        )
    ).one()
    now = datetime.now(UTC)
    since = now - timedelta(hours=24)
    bucket = func.date_trunc("hour", Trace.start_time)
    activity = db.execute(
        select(bucket.label("timestamp"), func.count(Trace.id))
        .where(Trace.start_time >= since, Trace.start_time <= now)
        .group_by(bucket)
        .order_by(bucket)
    ).all()
    return {
        "total_traces": total_traces,
        "total_spans": total_spans,
        "error_traces": error_traces,
        "error_spans": error_spans,
        "average_duration_ms": float(average) if average is not None else None,
        "p95_duration_ms": float(p95) if p95 is not None else None,
        "distinct_services": services,
        "recent_activity": [
            {"timestamp": timestamp, "count": count} for timestamp, count in activity
        ],
    }


def get_trace_detail(db: Session, trace_id: str) -> Trace | None:
    return db.scalar(
        select(Trace)
        .where(Trace.trace_id == trace_id.lower())
        .options(selectinload(Trace.spans).selectinload(Span.events))
    )
