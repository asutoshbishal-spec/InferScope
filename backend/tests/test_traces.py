import base64
from collections.abc import Callable, Iterator
from uuid import uuid4

import pytest
from app.database.session import SessionLocal
from app.main import app
from app.models.trace import Span, SpanEvent, Trace
from app.services.trace_service import (
    get_trace_stats,
    parse_otlp_request,
    persist_spans,
    sanitize_attribute_mapping,
    sanitize_exception_text,
)
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from examples.agent_tracing.agent import _otlp_json_value

client = TestClient(app)


def test_sample_exporter_uses_standard_otlp_json_hex_ids() -> None:
    trace_id = "a1" * 16
    span_id = "b2" * 8
    parent_span_id = "c3" * 8
    payload = {
        "traceId": base64.b64encode(bytes.fromhex(trace_id)).decode("ascii"),
        "scopeSpans": [
            {
                "spans": [
                    {
                        "spanId": base64.b64encode(bytes.fromhex(span_id)).decode("ascii"),
                        "parentSpanId": base64.b64encode(bytes.fromhex(parent_span_id)).decode(
                            "ascii"
                        ),
                    }
                ]
            }
        ],
    }

    converted = _otlp_json_value(payload)

    assert converted["traceId"] == trace_id
    assert converted["scopeSpans"][0]["spans"][0]["spanId"] == span_id
    assert converted["scopeSpans"][0]["spans"][0]["parentSpanId"] == parent_span_id


def make_span(
    trace_id: str,
    span_id: str,
    *,
    name: str = "agent.run",
    parent_span_id: str | None = None,
    start: int = 1_000_000_000,
    end: int = 1_100_000_000,
    status: int = 1,
    attributes: list[dict[str, object]] | None = None,
    events: list[dict[str, object]] | None = None,
) -> dict[str, object]:
    span: dict[str, object] = {
        "traceId": trace_id,
        "spanId": span_id,
        "name": name,
        "kind": 1,
        "startTimeUnixNano": str(start),
        "endTimeUnixNano": str(end),
        "status": {"code": status},
        "attributes": attributes or [],
        "events": events or [],
    }
    if parent_span_id:
        span["parentSpanId"] = parent_span_id
    return span


def make_payload(
    spans: list[dict[str, object]],
    *,
    service: str = "trace-test-service",
    scope_name: str = "trace.test.instrumentation",
) -> dict[str, object]:
    return {
        "resourceSpans": [
            {
                "resource": {
                    "attributes": [
                        {"key": "service.name", "value": {"stringValue": service}},
                        {"key": "deployment.environment", "value": {"stringValue": "test"}},
                    ]
                },
                "scopeSpans": [
                    {
                        "scope": {
                            "name": scope_name,
                            "version": "1.2.3",
                            "attributes": [{"key": "scope.enabled", "value": {"boolValue": True}}],
                        },
                        "schemaUrl": "https://opentelemetry.io/schemas/1.30.0",
                        "spans": spans,
                    }
                ],
            }
        ]
    }


@pytest.fixture
def trace_ids() -> Iterator[Callable[[], str]]:
    created: list[str] = []

    def new_id() -> str:
        trace_id = uuid4().hex
        created.append(trace_id)
        return trace_id

    yield new_id
    db = SessionLocal()
    try:
        db.execute(delete(Trace).where(Trace.trace_id.in_(created)))
        db.commit()
    finally:
        db.close()


def test_parse_otlp_multiple_resources_scopes_and_structured_values() -> None:
    trace_id = uuid4().hex
    second_trace_id = uuid4().hex
    payload = make_payload(
        [
            make_span(
                trace_id,
                "a" * 16,
                attributes=[
                    {"key": "attempt", "value": {"intValue": "3"}},
                    {
                        "key": "retrieval.ids",
                        "value": {"arrayValue": {"values": [{"stringValue": "doc-1"}]}},
                    },
                    {
                        "key": "tool.config",
                        "value": {
                            "kvlistValue": {
                                "values": [{"key": "top_k", "value": {"intValue": "4"}}]
                            }
                        },
                    },
                ],
                events=[
                    {
                        "name": "exception",
                        "timeUnixNano": "1050000000",
                        "attributes": [
                            {"key": "exception.type", "value": {"stringValue": "ValueError"}}
                        ],
                    }
                ],
            )
        ],
        service="service-one",
    )
    payload["resourceSpans"].append(
        {
            "resource": {
                "attributes": [{"key": "service.name", "value": {"stringValue": "service-two"}}]
            },
            "scopeSpans": [
                {
                    "scope": {"name": "second.scope"},
                    "spans": [make_span(second_trace_id, "b" * 16)],
                }
            ],
        }
    )

    parsed = parse_otlp_request(payload)

    assert len(parsed) == 2
    assert parsed[0].trace_id == trace_id
    assert parsed[0].attributes == {
        "attempt": 3,
        "retrieval.ids": ["doc-1"],
        "tool.config": {"top_k": 4},
    }
    assert parsed[0].events[0].attributes["exception.type"] == "ValueError"
    assert parsed[0].resource_attributes["service.name"] == "service-one"
    assert parsed[0].scope_attributes["name"] == "trace.test.instrumentation"
    assert parsed[1].resource_attributes["service.name"] == "service-two"


def test_otlp_empty_request_and_content_type_validation() -> None:
    response = client.post("/api/v1/traces/ingest", json={})
    assert response.status_code == 200
    assert response.json() == {"partialSuccess": {"rejectedSpans": 0, "errorMessage": ""}}

    response = client.post(
        "/api/v1/traces/ingest",
        content="{}",
        headers={"Content-Type": "application/x-protobuf"},
    )
    assert response.status_code == 415


@pytest.mark.parametrize(
    "span",
    [
        make_span("0" * 32, "a" * 16),
        make_span(uuid4().hex, "0" * 16),
        make_span(uuid4().hex, "a" * 16, parent_span_id="0" * 16),
    ],
)
def test_invalid_otlp_ids_are_rejected(span: dict[str, object]) -> None:
    response = client.post("/api/v1/traces/ingest", json=make_payload([span]))
    assert response.status_code == 400
    assert "non-zero" in response.json()["detail"]


def test_invalid_json_payload_is_rejected() -> None:
    response = client.post(
        "/api/v1/traces/ingest",
        content="not-json",
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 400

    invalid_utf8 = client.post(
        "/api/v1/traces/ingest",
        content=b"\xff",
        headers={"Content-Type": "application/json"},
    )
    assert invalid_utf8.status_code == 400


def test_oversized_otlp_request_is_rejected_before_parsing() -> None:
    response = client.post(
        "/api/v1/traces/ingest",
        content=b" " * (2 * 1024 * 1024 + 1),
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 413


def test_exception_diagnostics_redact_paths_and_credentials() -> None:
    trace_id = uuid4().hex
    parsed = parse_otlp_request(
        make_payload(
            [
                make_span(
                    trace_id,
                    "d" * 16,
                    attributes=[
                        {
                            "key": "exception.stacktrace",
                            "value": {
                                "stringValue": (
                                    'Traceback: File "C:\\Users\\asutosh\\InferScope\\agent.py", '
                                    "line 12; api_key=private-value"
                                )
                            },
                        },
                        {
                            "key": "exception.message",
                            "value": {
                                "stringValue": "Could not read /home/asutosh/private/config.json"
                            },
                        },
                        {
                            "key": "http.request.header.authorization",
                            "value": {"stringValue": "Bearer private-token"},
                        },
                        {
                            "key": "agent.note",
                            "value": {"stringValue": "api_key=another-private-value"},
                        },
                    ],
                )
            ]
        )
    )

    attributes = parsed[0].attributes

    stacktrace = attributes["exception.stacktrace"]
    assert isinstance(stacktrace, str)
    assert "C:\\Users" not in stacktrace
    assert "agent.py" in stacktrace
    assert "private-value" not in stacktrace
    assert attributes["exception.message"] == "Could not read <path>/config.json"
    assert attributes["http.request.header.authorization"] == "[REDACTED]"
    assert attributes["agent.note"] == "api_key=[REDACTED]"
    assert "C:\\Users" not in sanitize_exception_text('File "C:\\Users\\me\\run.py"')
    assert "private-bearer-value" not in sanitize_exception_text(
        "Authorization: Bearer private-bearer-value"
    )
    assert "db-secret" not in sanitize_exception_text("Database at postgresql://user:db-secret@db")

    stored = sanitize_attribute_mapping(
        {
            "exception.stacktrace": 'File "C:\\Users\\me\\old.py", line 4',
            "api_key": "historical-secret",
            "nested": {"password": "nested-secret"},
        }
    )
    assert "C:\\Users" not in stored["exception.stacktrace"]
    assert stored["api_key"] == "[REDACTED]"
    assert stored["nested"]["password"] == "[REDACTED]"


@pytest.mark.parametrize(
    "key",
    [
        "api-key",
        "access-token",
        "refresh-token",
        "client-secret",
        "private-key",
        "connection-string",
        "database-url",
        "proxy-authorization",
        "apiKey",
        "accessToken",
        "refreshToken",
        "clientSecret",
        "privateKey",
        "connectionString",
        "databaseUrl",
        "proxyAuthorization",
        "APIKey",
        "APIKEY",
        "ACCESSTOKEN",
        "REFRESHTOKEN",
        "CLIENTSECRET",
        "PRIVATEKEY",
        "DATABASEURL",
        "CONNECTIONSTRING",
        "config.api-key",
        "http.request.header.proxy-authorization",
        "span.attributes.connection-string",
    ],
)
def test_sensitive_attribute_keys_are_redacted_after_normalization(key: str) -> None:
    sanitized = sanitize_attribute_mapping({key: "secret-value"})

    assert sanitized[key] == "[REDACTED]"


@pytest.mark.parametrize(
    "key",
    [
        "agent.token_count",
        "agent.tokenCount",
        "cache.key",
        "request.count",
        "token_count",
    ],
)
def test_harmless_attribute_keys_are_not_redacted(key: str) -> None:
    sanitized = sanitize_attribute_mapping({key: "visible-value"})

    assert sanitized[key] == "visible-value"


def test_nested_attribute_dictionaries_are_sanitized() -> None:
    sanitized = sanitize_attribute_mapping(
        {
            "outer": {
                "api-key": "nested-secret",
                "inner": [{"accessToken": "list-secret", "ok": "visible"}],
                "harmless": {"agent.token_count": 3},
            }
        }
    )

    assert sanitized["outer"]["api-key"] == "[REDACTED]"
    assert sanitized["outer"]["inner"][0]["accessToken"] == "[REDACTED]"
    assert sanitized["outer"]["inner"][0]["ok"] == "visible"
    assert sanitized["outer"]["harmless"]["agent.token_count"] == 3


def test_parse_otlp_redacts_sensitive_attribute_keys_before_persistence() -> None:
    trace_id = uuid4().hex
    parsed = parse_otlp_request(
        make_payload(
            [
                make_span(
                    trace_id,
                    "b" * 16,
                    attributes=[
                        {"key": "api-key", "value": {"stringValue": "secret-value"}},
                        {"key": "accessToken", "value": {"stringValue": "secret-value"}},
                        {
                            "key": "config",
                            "value": {
                                "kvlistValue": {
                                    "values": [
                                        {
                                            "key": "connection-string",
                                            "value": {"stringValue": "secret-value"},
                                        }
                                    ]
                                }
                            },
                        },
                        {"key": "agent.token_count", "value": {"intValue": "7"}},
                    ],
                )
            ]
        )
    )

    attributes = parsed[0].attributes
    assert attributes["api-key"] == "[REDACTED]"
    assert attributes["accessToken"] == "[REDACTED]"
    assert attributes["config"]["connection-string"] == "[REDACTED]"
    assert attributes["agent.token_count"] == 7


def test_trace_detail_sanitizes_historical_stored_attributes(
    trace_ids: Callable[[], str],
) -> None:
    trace_id = trace_ids()
    span_id = "f" * 16
    db = SessionLocal()
    try:
        trace = Trace(
            trace_id=trace_id,
            service_name="historical-service",
            operation_name="agent.run",
            status="OK",
            span_count=1,
            error_count=0,
            resource_attributes={
                "service.name": "historical-service",
                "api-key": "trace-secret",
            },
        )
        db.add(trace)
        db.flush()
        span = Span(
            trace_id=trace_id,
            span_id=span_id,
            name="agent.run",
            kind=1,
            status_code=1,
            attributes={
                "access-token": "span-secret",
                "clientSecret": "camel-secret",
                "config": {"private-key": "nested-secret"},
                "agent.token_count": 11,
            },
            resource_attributes={"database-url": "resource-secret"},
            scope_attributes={"attributes": {"proxy-authorization": "scope-secret"}},
        )
        db.add(span)
        db.flush()
        db.add(
            SpanEvent(
                trace_id=trace_id,
                span_id=span_id,
                event_index=0,
                name="log",
                attributes={"refresh-token": "event-secret", "cache.key": "visible"},
            )
        )
        db.commit()
    finally:
        db.close()

    response = client.get(f"/api/v1/traces/{trace_id}")

    assert response.status_code == 200
    detail = response.json()
    assert detail["resource_attributes"]["api-key"] == "[REDACTED]"
    stored_span = detail["spans"][0]
    assert stored_span["attributes"]["access-token"] == "[REDACTED]"
    assert stored_span["attributes"]["clientSecret"] == "[REDACTED]"
    assert stored_span["attributes"]["config"]["private-key"] == "[REDACTED]"
    assert stored_span["attributes"]["agent.token_count"] == 11
    assert stored_span["resource_attributes"]["database-url"] == "[REDACTED]"
    assert stored_span["scope_attributes"]["attributes"]["proxy-authorization"] == "[REDACTED]"
    assert stored_span["events"][0]["attributes"]["refresh-token"] == "[REDACTED]"
    assert stored_span["events"][0]["attributes"]["cache.key"] == "visible"


def test_incremental_and_duplicate_ingestion_preserves_relationships_and_events(
    trace_ids: Callable[[], str],
) -> None:
    trace_id = trace_ids()
    root_id = "1" * 16
    child_id = "2" * 16
    exception_event = {
        "name": "exception",
        "timeUnixNano": "1150000000",
        "attributes": [
            {"key": "exception.type", "value": {"stringValue": "RuntimeError"}},
            {"key": "exception.message", "value": {"stringValue": "tool unavailable"}},
        ],
    }

    first = client.post(
        "/api/v1/traces/ingest",
        json=make_payload([make_span(trace_id, root_id, name="agent.run", end=1_500_000_000)]),
    )
    assert first.status_code == 200
    assert client.get(f"/api/v1/traces/{trace_id}").json()["span_count"] == 1

    second = client.post(
        "/api/v1/traces/ingest",
        json=make_payload(
            [
                make_span(
                    trace_id,
                    child_id,
                    name="agent.execute_tool",
                    parent_span_id=root_id,
                    start=1_050_000_000,
                    end=1_250_000_000,
                    status=2,
                    events=[exception_event],
                )
            ]
        ),
    )
    assert second.status_code == 200

    retry = client.post(
        "/api/v1/traces/ingest",
        json=make_payload(
            [
                make_span(
                    trace_id,
                    child_id,
                    name="agent.execute_tool",
                    parent_span_id=root_id,
                    start=1_050_000_000,
                    end=1_250_000_000,
                    status=2,
                    events=[exception_event],
                )
            ]
        ),
    )
    assert retry.status_code == 200

    detail_response = client.get(f"/api/v1/traces/{trace_id}")
    assert detail_response.status_code == 200
    detail = detail_response.json()
    assert detail["span_count"] == 2
    assert detail["error_count"] == 1
    assert detail["status"] == "OK"
    assert detail["operation_name"] == "agent.run"
    assert detail["duration_ms"] == pytest.approx(500)
    child = next(span for span in detail["spans"] if span["span_id"] == child_id)
    assert child["parent_span_id"] == root_id
    assert child["status"] == "STATUS_CODE_ERROR"
    assert child["events"][0]["name"] == "exception"
    assert child["events"][0]["attributes"]["exception.message"] == "tool unavailable"
    assert child["scope_attributes"]["version"] == "1.2.3"
    assert detail["resource_attributes"]["service.name"] == "trace-test-service"


def test_unset_root_remains_unset_when_child_span_fails(trace_ids: Callable[[], str]) -> None:
    trace_id = trace_ids()
    response = client.post(
        "/api/v1/traces/ingest",
        json=make_payload(
            [
                make_span(trace_id, "7" * 16, name="agent.run", status=0),
                make_span(
                    trace_id,
                    "8" * 16,
                    name="agent.tool",
                    parent_span_id="7" * 16,
                    status=2,
                ),
            ]
        ),
    )
    assert response.status_code == 200

    detail = client.get(f"/api/v1/traces/{trace_id}").json()
    assert detail["status"] == "UNSET"
    assert detail["error_count"] == 1
    assert next(span for span in detail["spans"] if span["span_id"] == "7" * 16)["status"] == (
        "STATUS_CODE_UNSET"
    )


def test_error_root_marks_terminal_trace_failure(trace_ids: Callable[[], str]) -> None:
    trace_id = trace_ids()
    response = client.post(
        "/api/v1/traces/ingest",
        json=make_payload(
            [
                make_span(trace_id, "9" * 16, name="agent.run", status=2),
                make_span(
                    trace_id,
                    "a" * 16,
                    name="agent.plan",
                    parent_span_id="9" * 16,
                    status=1,
                ),
            ]
        ),
    )
    assert response.status_code == 200

    detail = client.get(f"/api/v1/traces/{trace_id}").json()
    assert detail["status"] == "ERROR"
    assert detail["error_count"] == 1


def test_trace_listing_filters_sorting_and_pagination(trace_ids: Callable[[], str]) -> None:
    entries = [
        ("agent.plan", 100_000_000, 1, "service-alpha"),
        ("agent.retrieve_context", 250_000_000, 1, "service-alpha"),
        ("agent.execute_tool", 450_000_000, 2, "service-beta"),
    ]
    for index, (name, duration, status, service) in enumerate(entries, start=3):
        client.post(
            "/api/v1/traces/ingest",
            json=make_payload(
                [
                    make_span(
                        trace_ids(),
                        f"{index:016x}",
                        name=name,
                        end=1_000_000_000 + duration,
                        status=status,
                    )
                ],
                service=service,
            ),
        ).raise_for_status()

    page = client.get(
        "/api/v1/traces/?search=service-alpha&service_name=service-alpha&limit=1&offset=0&sort_by=duration&sort_order=asc"
    )
    assert page.status_code == 200
    assert page.json()["total"] == 2
    assert page.json()["has_more"] is True
    assert page.json()["items"][0]["operation_name"] == "agent.plan"

    assert client.get("/api/v1/traces/?offset=1000001").status_code == 422

    filtered = client.get(
        "/api/v1/traces/?service_name=service-beta&status=ERROR&errors_only=true&min_duration_ms=400&max_duration_ms=500&operation_name=execute"
    )
    assert filtered.status_code == 200
    assert filtered.json()["total"] == 1
    assert filtered.json()["items"][0]["error_count"] == 1


def test_trace_detail_unknown_returns_404() -> None:
    response = client.get(f"/api/v1/traces/{uuid4().hex}")
    assert response.status_code == 404


def test_stats_are_database_derived(trace_ids: Callable[[], str]) -> None:
    trace_id = trace_ids()
    before = client.get("/api/v1/traces/stats").json()
    response = client.post(
        "/api/v1/traces/ingest",
        json=make_payload(
            [
                make_span(
                    trace_id,
                    "3" * 16,
                    name="agent.run",
                    end=2_000_000_000,
                    status=2,
                ),
                make_span(
                    trace_id,
                    "4" * 16,
                    name="agent.tool",
                    parent_span_id="3" * 16,
                    start=1_100_000_000,
                    end=1_400_000_000,
                    status=1,
                ),
            ]
        ),
    )
    assert response.status_code == 200
    stats = client.get("/api/v1/traces/stats").json()
    assert stats["total_traces"] == before["total_traces"] + 1
    assert stats["total_spans"] == before["total_spans"] + 2
    assert stats["error_traces"] == before["error_traces"] + 1
    assert stats["error_spans"] == before["error_spans"] + 1
    assert stats["average_duration_ms"] is not None
    assert stats["p95_duration_ms"] is not None
    assert stats["distinct_services"] >= before["distinct_services"]


def test_empty_stats_measurements_are_unavailable() -> None:
    class EmptyResult:
        def __init__(self, row: tuple[object, ...]) -> None:
            self.row = row

        def one(self) -> tuple[object, ...]:
            return self.row

        def all(self) -> list[object]:
            return []

    class EmptySession:
        calls = 0

        def execute(self, _statement: object) -> EmptyResult:
            self.calls += 1
            if self.calls == 1:
                return EmptyResult((0, 0))
            if self.calls == 2:
                return EmptyResult((0, 0, None, None, 0))
            return EmptyResult(())

    stats = get_trace_stats(EmptySession())  # type: ignore[arg-type]
    assert stats["total_traces"] == 0
    assert stats["total_spans"] == 0
    assert stats["average_duration_ms"] is None
    assert stats["p95_duration_ms"] is None
    assert stats["recent_activity"] == []


def test_persistence_failure_rolls_back_entire_ingestion(
    trace_ids: Callable[[], str], monkeypatch: pytest.MonkeyPatch
) -> None:
    import app.services.trace_service as service

    trace_id = trace_ids()
    parsed = parse_otlp_request(make_payload([make_span(trace_id, "5" * 16)]))

    def fail_summary(_db: object, _trace_id: str) -> None:
        raise RuntimeError("injected summary failure")

    monkeypatch.setattr(service, "_refresh_summary", fail_summary)
    db = SessionLocal()
    try:
        with pytest.raises(RuntimeError, match="injected summary failure"):
            persist_spans(db, parsed)
    finally:
        db.close()

    verify = SessionLocal()
    try:
        assert verify.scalar(select(Trace).where(Trace.trace_id == trace_id)) is None
        assert verify.scalar(select(Span).where(Span.trace_id == trace_id)) is None
    finally:
        verify.close()


def test_foreign_key_cascades_trace_children(trace_ids: Callable[[], str]) -> None:
    trace_id = trace_ids()
    payload = make_payload(
        [
            make_span(
                trace_id,
                "6" * 16,
                events=[{"name": "log", "timeUnixNano": "1050000000"}],
            )
        ]
    )
    assert client.post("/api/v1/traces/ingest", json=payload).status_code == 200
    db = SessionLocal()
    try:
        db.execute(delete(Trace).where(Trace.trace_id == trace_id))
        db.commit()
        assert db.scalar(select(Span).where(Span.trace_id == trace_id)) is None
        assert db.scalar(select(SpanEvent).where(SpanEvent.trace_id == trace_id)) is None
    finally:
        db.close()
