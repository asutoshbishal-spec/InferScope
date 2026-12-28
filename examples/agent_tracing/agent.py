"""Export a simulated OpenTelemetry agent trace to InferScope."""

import argparse
import base64
import binascii
import json
import os
from collections.abc import Sequence
from typing import Literal
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from google.protobuf.json_format import MessageToDict
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.common.trace_encoder import encode_spans
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, SpanExporter, SpanExportResult
from opentelemetry.trace import Status, StatusCode

DemoScenario = Literal["success", "recovered-error", "failed"]
DEMO_SCENARIOS: tuple[DemoScenario, ...] = ("success", "recovered-error", "failed")


def _otlp_json_value(value: object) -> object:
    """Convert protobuf JSON IDs from base64 to OTLP's hex ID representation."""
    if isinstance(value, list):
        return [_otlp_json_value(item) for item in value]
    if not isinstance(value, dict):
        return value

    result: dict[str, object] = {}
    expected_lengths = {"traceId": 16, "spanId": 8, "parentSpanId": 8}
    for key, item in value.items():
        expected_length = expected_lengths.get(key)
        if expected_length is not None and isinstance(item, str):
            try:
                raw_id = base64.b64decode(item, validate=True)
            except (ValueError, binascii.Error):
                raw_id = b""
            if len(raw_id) == expected_length:
                result[key] = raw_id.hex()
                continue
        result[key] = _otlp_json_value(item)
    return result


class OTLPHTTPJSONSpanExporter(SpanExporter):
    """Serialize SDK spans with OpenTelemetry's generated OTLP encoder as HTTP JSON."""

    def __init__(self, endpoint: str, timeout: float = 10) -> None:
        self.endpoint = endpoint
        self.timeout = timeout
        self.last_error: str | None = None

    def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        request_message = encode_spans(spans)
        payload = MessageToDict(request_message, use_integers_for_enums=True)
        body = json.dumps(_otlp_json_value(payload)).encode("utf-8")
        request = Request(
            self.endpoint,
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(request, timeout=self.timeout) as response:
                if response.status < 200 or response.status >= 300:
                    self.last_error = f"InferScope returned HTTP {response.status}"
                    return SpanExportResult.FAILURE
                response.read()
        except HTTPError as error:
            self.last_error = f"InferScope returned HTTP {error.code}"
            return SpanExportResult.FAILURE
        except (URLError, TimeoutError, OSError) as error:
            self.last_error = type(error).__name__
            return SpanExportResult.FAILURE
        self.last_error = None
        return SpanExportResult.SUCCESS


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Send a simulated agent trace to InferScope.")
    parser.add_argument(
        "--scenario",
        choices=DEMO_SCENARIOS,
        default="recovered-error",
        help="success, a recovered tool error, or a terminal agent failure",
    )
    scenario: DemoScenario = parser.parse_args(argv).scenario
    endpoint = os.getenv(
        "INFERSCOPE_OTLP_ENDPOINT",
        "http://127.0.0.1:8000/api/v1/traces/ingest",
    )
    provider = TracerProvider(
        resource=Resource.create(
            {
                "service.name": "inferscope-sample-agent",
                "service.version": "1.0.0",
                "deployment.environment": "local-demo",
            }
        )
    )
    exporter = OTLPHTTPJSONSpanExporter(endpoint=endpoint, timeout=10)
    provider.add_span_processor(BatchSpanProcessor(exporter, schedule_delay_millis=100))
    trace.set_tracer_provider(provider)
    tracer = trace.get_tracer("inferscope.sample.agent", "1.0.0")
    trace_id: str | None = None

    try:
        with tracer.start_as_current_span(
            "agent.run", record_exception=True, set_status_on_exception=True
        ) as run_span:
            trace_id = f"{run_span.get_span_context().trace_id:032x}"
            run_span.set_attribute("agent.name", "research-assistant")
            run_span.set_attribute("agent.workflow", "document-question-answering")
            run_span.set_attribute("agent.scenario", scenario)
            run_span.set_attribute("agent.execution.simulated", True)
            run_span.set_attribute("agent.input.characters", 84)

            with tracer.start_as_current_span("agent.plan") as plan_span:
                plan_span.set_attribute("agent.plan.steps", 3)
                plan_span.set_attribute("agent.plan.strategy", "retrieve-then-synthesize")
                plan_span.set_status(Status(StatusCode.OK))

            with tracer.start_as_current_span("agent.retrieve_context") as retrieval_span:
                retrieval_span.set_attribute("retrieval.backend", "local-document-index")
                retrieval_span.set_attribute("retrieval.top_k", 3)
                retrieval_span.set_attribute(
                    "retrieval.document_ids", ["doc-17", "doc-23", "doc-41"]
                )
                retrieval_span.set_status(Status(StatusCode.OK))

            tool_failure: RuntimeError | None = None
            with tracer.start_as_current_span("agent.execute_tool") as tool_span:
                tool_span.set_attribute("tool.name", "document_lookup")
                tool_span.set_attribute("tool.call.index", 1)
                if scenario == "failed":
                    try:
                        raise RuntimeError("Demonstration tool failure; agent could not complete")
                    except RuntimeError as error:
                        tool_span.record_exception(error)
                        tool_span.set_status(Status(StatusCode.ERROR, str(error)))
                        tool_span.set_attribute("tool.recovered", False)
                        tool_failure = error
                elif scenario == "recovered-error":
                    try:
                        raise RuntimeError("Demonstration tool timeout; fallback was used")
                    except RuntimeError as error:
                        tool_span.record_exception(error)
                        tool_span.set_status(Status(StatusCode.ERROR, str(error)))
                        tool_span.set_attribute("tool.recovered", True)
                else:
                    tool_span.set_status(Status(StatusCode.OK))

            if tool_failure is not None:
                run_span.record_exception(tool_failure)
                run_span.set_attribute("agent.outcome", "failed")
                run_span.set_status(Status(StatusCode.ERROR, str(tool_failure)))
            else:
                with tracer.start_as_current_span("agent.synthesize_response") as response_span:
                    response_span.set_attribute("response.format", "text")
                    response_span.set_attribute("response.grounded_documents", 3)
                    response_span.set_status(Status(StatusCode.OK))
                run_span.set_attribute(
                    "agent.outcome",
                    "success" if scenario == "success" else "completed_with_tool_error",
                )
                run_span.set_status(Status(StatusCode.OK))

        if not provider.force_flush(timeout_millis=10_000):
            raise RuntimeError("Timed out while flushing OpenTelemetry spans to InferScope")
        if exporter.last_error:
            raise RuntimeError(f"OpenTelemetry export failed: {exporter.last_error}")
        if trace_id is None:
            raise RuntimeError("OpenTelemetry did not create a trace context")
        print(f"Sent scenario {scenario} to InferScope (trace ID {trace_id})")
    finally:
        provider.shutdown()


if __name__ == "__main__":
    main()
