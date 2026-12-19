import json
import re
import time
from dataclasses import dataclass
from typing import Protocol

import httpx
from app.core.config import settings


@dataclass(frozen=True)
class BenchmarkRequest:
    input_tokens: int
    output_tokens: int
    simulated_latency_ms: float


@dataclass(frozen=True)
class BenchmarkResponse:
    time_to_first_token_ms: float | None
    input_tokens: int | None = None
    output_tokens: int | None = None
    token_usage_available: bool | None = None


class BenchmarkProviderError(Exception):
    """A provider failure with a safe, user-facing diagnostic."""

    def __init__(self, diagnostic: str) -> None:
        super().__init__(diagnostic)
        self.diagnostic = diagnostic


class BenchmarkProvider(Protocol):
    provider_name: str
    execution_type: str

    def execute(self, request: BenchmarkRequest) -> BenchmarkResponse: ...


class SimulatedBenchmarkProvider:
    provider_name = "simulated"
    execution_type = "SIMULATED"

    def execute(self, request: BenchmarkRequest) -> BenchmarkResponse:
        started = time.perf_counter()
        time.sleep(request.simulated_latency_ms / 1000)
        first_token_ms = (time.perf_counter() - started) * 1000
        return BenchmarkResponse(
            time_to_first_token_ms=first_token_ms,
            input_tokens=request.input_tokens,
            output_tokens=request.output_tokens,
            token_usage_available=True,
        )


class VLLMBenchmarkProvider:
    provider_name = "vllm"
    execution_type = "REAL"

    def __init__(
        self,
        server_url: str,
        model_name: str,
        timeout_seconds: float | None = None,
    ) -> None:
        self.server_url = server_url.rstrip("/")
        self.model_name = model_name
        self.timeout_seconds = (
            settings.vllm_request_timeout_seconds if timeout_seconds is None else timeout_seconds
        )
        if self.timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be greater than zero")

    def execute(self, request: BenchmarkRequest) -> BenchmarkResponse:
        prompt = "benchmark " * request.input_tokens
        payload = {
            "model": self.model_name,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": request.output_tokens,
            "stream": True,
            "stream_options": {"include_usage": True},
        }
        headers = {}
        if settings.vllm_api_key:
            headers["Authorization"] = f"Bearer {settings.vllm_api_key.get_secret_value()}"

        started = time.perf_counter()
        first_token_ms: float | None = None
        input_tokens: int | None = None
        output_tokens: int | None = None
        saw_chunk = False
        saw_done = False
        try:
            with httpx.Client(timeout=self.timeout_seconds) as client:
                with client.stream(
                    "POST",
                    f"{self.server_url}/chat/completions",
                    json=payload,
                    headers=headers,
                ) as response:
                    if not response.is_success:
                        raise BenchmarkProviderError(_http_error_diagnostic(response))
                    for line in response.iter_lines():
                        if not line.startswith("data:"):
                            continue
                        data = line[5:].strip()
                        if data == "[DONE]":
                            saw_done = True
                            break
                        try:
                            chunk = json.loads(data)
                        except json.JSONDecodeError as exc:
                            raise BenchmarkProviderError(
                                "Invalid JSON in vLLM streaming response."
                            ) from exc
                        if not isinstance(chunk, dict):
                            raise BenchmarkProviderError("Invalid vLLM streaming response.")
                        saw_chunk = True
                        usage = chunk.get("usage")
                        if usage is not None:
                            if not isinstance(usage, dict):
                                raise BenchmarkProviderError(
                                    "Invalid token usage in vLLM response."
                                )
                            input_tokens = usage.get("prompt_tokens")
                            output_tokens = usage.get("completion_tokens")
                            if not _valid_token_count(input_tokens) or not _valid_token_count(
                                output_tokens
                            ):
                                raise BenchmarkProviderError(
                                    "Invalid token usage in vLLM response."
                                )

                        choices = chunk.get("choices")
                        if not isinstance(choices, list):
                            raise BenchmarkProviderError(
                                "Invalid choices in vLLM streaming response."
                            )
                        if choices:
                            choice = choices[0]
                            if not isinstance(choice, dict):
                                raise BenchmarkProviderError(
                                    "Invalid choice in vLLM streaming response."
                                )
                            delta = choice.get("delta", {})
                            if not isinstance(delta, dict):
                                raise BenchmarkProviderError(
                                    "Invalid delta in vLLM streaming response."
                                )
                            content = delta.get("content")
                            if content is not None and not isinstance(content, str):
                                raise BenchmarkProviderError(
                                    "Invalid content in vLLM streaming response."
                                )
                            if content and first_token_ms is None:
                                first_token_ms = (time.perf_counter() - started) * 1000
        except BenchmarkProviderError:
            raise
        except httpx.TimeoutException as exc:
            raise BenchmarkProviderError(
                f"vLLM request timed out ({type(exc).__name__}; timeout {self.timeout_seconds:g}s)."
            ) from exc
        except httpx.ConnectError as exc:
            detail = _safe_detail(str(exc))
            diagnostic = "Could not connect to the vLLM server."
            if detail:
                diagnostic += f" {detail}"
            raise BenchmarkProviderError(diagnostic) from exc
        except httpx.TransportError as exc:
            raise BenchmarkProviderError(
                f"vLLM streaming response was interrupted ({type(exc).__name__})."
            ) from exc
        except httpx.HTTPError as exc:
            raise BenchmarkProviderError(
                f"vLLM streaming response could not be read ({type(exc).__name__})."
            ) from exc

        if not saw_chunk or not saw_done:
            raise BenchmarkProviderError(
                "Incomplete vLLM streaming response (missing data or [DONE])."
            )
        if first_token_ms is None and request.output_tokens > 0:
            raise BenchmarkProviderError("vLLM streaming response contained no generated content.")
        return BenchmarkResponse(
            time_to_first_token_ms=first_token_ms,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            token_usage_available=input_tokens is not None and output_tokens is not None,
        )


def _valid_token_count(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


_RESPONSE_DETAIL_LIMIT = 180


def _http_error_diagnostic(response: httpx.Response) -> str:
    detail = _response_detail(response)
    diagnostic = f"vLLM returned HTTP {response.status_code}."
    if detail:
        diagnostic += f" Response: {detail}"
    return diagnostic


def _response_detail(response: httpx.Response) -> str:
    body = bytearray()
    try:
        for chunk in response.iter_bytes():
            remaining = 1024 - len(body)
            body.extend(chunk[:remaining])
            if len(body) >= 1024:
                break
    except httpx.HTTPError:
        return ""

    text = body.decode("utf-8", errors="replace").strip()
    if not text:
        return ""

    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        detail = text
    else:
        detail = _find_error_message(parsed) or text
    return _safe_detail(detail)[:_RESPONSE_DETAIL_LIMIT]


def _find_error_message(value: object) -> str | None:
    if isinstance(value, dict):
        for key in ("message", "detail", "error"):
            item = value.get(key)
            if isinstance(item, str):
                return item
            nested = _find_error_message(item)
            if nested:
                return nested
    elif isinstance(value, list):
        for item in value:
            nested = _find_error_message(item)
            if nested:
                return nested
    return None


def _safe_detail(value: str) -> str:
    detail = value.replace("\r", " ").replace("\n", " ")
    detail = re.sub(r"(?i)\bbearer\s+\S+", "Bearer [REDACTED]", detail)
    detail = re.sub(
        r"(?i)(?<![\w-])(authorization|api[_-]?key|access[_-]?token|refresh[_-]?token|"
        r"token|password|secret)"
        r"([\"']?\s*[:=]\s*[\"']?)[^,\s\"'}]+",
        r"\1\2[REDACTED]",
        detail,
    )
    detail = re.sub(r"(https?://)[^/@\s]+:[^/@\s]+@", r"\1[REDACTED]@", detail)
    api_key = settings.vllm_api_key.get_secret_value() if settings.vllm_api_key else None
    if api_key:
        detail = detail.replace(api_key, "[REDACTED]")
    return detail[:_RESPONSE_DETAIL_LIMIT]
