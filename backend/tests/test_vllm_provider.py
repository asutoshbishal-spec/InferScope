import json

import httpx
import pytest
from app.core.config import settings
from app.providers import benchmark as provider_module
from app.providers.benchmark import (
    BenchmarkProviderError,
    BenchmarkRequest,
    VLLMBenchmarkProvider,
)
from pydantic import SecretStr


def _mock_provider_client(monkeypatch, handler):
    real_client = httpx.Client
    observed_timeout = {}

    def create_client(*, timeout):
        observed_timeout["value"] = timeout
        return real_client(transport=httpx.MockTransport(handler), timeout=timeout)

    monkeypatch.setattr(provider_module.httpx, "Client", create_client)
    return observed_timeout


def _stream_response() -> httpx.Response:
    events = [
        {"choices": [{"delta": {"role": "assistant"}}]},
        {"choices": [{"delta": {"content": "hello"}}]},
        {
            "choices": [],
            "usage": {"prompt_tokens": 17, "completion_tokens": 3},
        },
        "[DONE]",
    ]
    body = "".join(
        f"data: {event if isinstance(event, str) else json.dumps(event)}\n\n" for event in events
    )
    return httpx.Response(200, text=body)


def test_vllm_provider_streaming_ttft_usage_and_auth(monkeypatch) -> None:
    monkeypatch.setattr(settings, "vllm_api_key", SecretStr("test-secret"))
    requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return _stream_response()

    observed_timeout = _mock_provider_client(monkeypatch, handler)
    result = VLLMBenchmarkProvider(
        "http://localhost:8000/v1/", "test-model", timeout_seconds=4.5
    ).execute(BenchmarkRequest(input_tokens=5, output_tokens=7, simulated_latency_ms=0))

    assert str(requests[0].url) == "http://localhost:8000/v1/chat/completions"
    assert requests[0].headers["authorization"] == "Bearer test-secret"
    payload = json.loads(requests[0].content)
    assert payload["model"] == "test-model"
    assert payload["messages"][0]["content"] == "benchmark " * 5
    assert payload["stream"] is True
    assert payload["stream_options"] == {"include_usage": True}
    assert observed_timeout["value"] == 4.5
    assert result.time_to_first_token_ms is not None
    assert result.time_to_first_token_ms > 0
    assert result.input_tokens == 17
    assert result.output_tokens == 3
    assert result.token_usage_available is True


def test_vllm_provider_uses_configured_timeout_without_auth(monkeypatch) -> None:
    monkeypatch.setattr(settings, "vllm_api_key", None)
    monkeypatch.setattr(settings, "vllm_request_timeout_seconds", 2.75)
    requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return _stream_response()

    observed_timeout = _mock_provider_client(monkeypatch, handler)
    VLLMBenchmarkProvider("http://localhost:8000/v1", "test-model").execute(
        BenchmarkRequest(input_tokens=1, output_tokens=1, simulated_latency_ms=0)
    )

    assert observed_timeout["value"] == 2.75
    assert "authorization" not in requests[0].headers


@pytest.mark.parametrize("error_type", [httpx.ReadTimeout, httpx.ConnectError])
def test_vllm_provider_propagates_timeout_and_connection_failures(monkeypatch, error_type) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        message = "Connection refused" if error_type is httpx.ConnectError else "request timed out"
        raise error_type(message, request=request)

    _mock_provider_client(monkeypatch, handler)
    with pytest.raises(BenchmarkProviderError) as error:
        VLLMBenchmarkProvider("http://localhost:8000/v1", "test-model").execute(
            BenchmarkRequest(input_tokens=1, output_tokens=1, simulated_latency_ms=0)
        )
    expected_detail = "Connection refused" if error_type is httpx.ConnectError else "timed out"
    assert expected_detail.lower() in error.value.diagnostic.lower()


@pytest.mark.parametrize(
    "body",
    [
        "data: {not-json}\n\ndata: [DONE]\n\n",
        'data: {"choices": [], "usage": {"prompt_tokens": -1, "completion_tokens": 1}}\n\n'
        "data: [DONE]\n\n",
        'data: {"choices": "invalid"}\n\ndata: [DONE]\n\n',
        'data: {"choices": []}\n\n',
    ],
)
def test_vllm_provider_rejects_invalid_or_incomplete_streams(monkeypatch, body) -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text=body)

    _mock_provider_client(monkeypatch, handler)
    with pytest.raises(BenchmarkProviderError):
        VLLMBenchmarkProvider("http://localhost:8000/v1", "test-model").execute(
            BenchmarkRequest(input_tokens=1, output_tokens=1, simulated_latency_ms=0)
        )


def test_vllm_provider_reports_http_status_and_safe_response_detail(monkeypatch) -> None:
    monkeypatch.setattr(settings, "vllm_api_key", SecretStr("private-test-key"))

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            503,
            json={
                "error": {
                    "message": (
                        "unavailable; api_key=private-test-key; token=other-secret; "
                        "Authorization: Bearer header-secret"
                    )
                }
            },
        )

    _mock_provider_client(monkeypatch, handler)
    with pytest.raises(BenchmarkProviderError) as error:
        VLLMBenchmarkProvider("http://localhost:8000/v1", "test-model").execute(
            BenchmarkRequest(input_tokens=1, output_tokens=1, simulated_latency_ms=0)
        )
    assert "HTTP 503" in error.value.diagnostic
    assert "unavailable" in error.value.diagnostic
    assert "private-test-key" not in error.value.diagnostic
    assert "other-secret" not in error.value.diagnostic
    assert "header-secret" not in error.value.diagnostic
    assert "[REDACTED]" in error.value.diagnostic


def test_vllm_provider_reports_interrupted_stream(monkeypatch) -> None:
    class InterruptedStream(httpx.SyncByteStream):
        def __iter__(self):
            yield b'data: {"choices":[{"delta":{"content":"partial"}}]}\n\n'
            raise httpx.RemoteProtocolError("connection reset during streaming")

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, stream=InterruptedStream())

    _mock_provider_client(monkeypatch, handler)
    with pytest.raises(BenchmarkProviderError) as error:
        VLLMBenchmarkProvider("http://localhost:8000/v1", "test-model").execute(
            BenchmarkRequest(input_tokens=1, output_tokens=1, simulated_latency_ms=0)
        )

    assert "interrupted" in error.value.diagnostic
    assert "RemoteProtocolError" in error.value.diagnostic


def test_vllm_provider_supports_prefill_only_usage(monkeypatch) -> None:
    body = (
        'data: {"choices": [], "usage": {"prompt_tokens": 5, "completion_tokens": 0}}\n\n'
        "data: [DONE]\n\n"
    )

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text=body)

    _mock_provider_client(monkeypatch, handler)
    result = VLLMBenchmarkProvider("http://localhost:8000/v1", "test-model").execute(
        BenchmarkRequest(input_tokens=5, output_tokens=0, simulated_latency_ms=0)
    )

    assert result.time_to_first_token_ms is None
    assert result.input_tokens == 5
    assert result.output_tokens == 0
