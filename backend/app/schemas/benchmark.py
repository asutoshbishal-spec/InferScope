from datetime import datetime
from typing import Literal

from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field, model_validator

BenchmarkStatus = Literal["queued", "running", "retrying", "completed", "failed", "cancelled"]
BenchmarkProviderName = Literal["simulated", "vllm"]
BenchmarkExecutionType = Literal["SIMULATED", "REAL"]


class BenchmarkCreate(BaseModel):
    benchmark_name: str = Field(default="Local simulated benchmark", min_length=1, max_length=100)
    provider: BenchmarkProviderName = "simulated"
    model_name: str = Field(default="simulated-model", min_length=1, max_length=255)
    execution_type: BenchmarkExecutionType = "SIMULATED"
    server_url: AnyHttpUrl | None = Field(default=None, max_length=2048)
    request_count: int = Field(default=10, ge=1, le=10000)
    concurrency: int = Field(default=1, ge=1, le=64)
    input_tokens: int = Field(default=128, ge=0, le=1000000)
    output_tokens: int = Field(default=128, ge=0, le=1000000)
    simulated_latency_ms: float = Field(default=50, ge=0, le=60000)

    @model_validator(mode="after")
    def validate_provider_configuration(self) -> "BenchmarkCreate":
        if self.provider == "simulated":
            if self.execution_type != "SIMULATED" or self.server_url is not None:
                raise ValueError(
                    "simulated provider requires SIMULATED execution and no server URL"
                )
        else:
            if self.execution_type != "REAL" or self.server_url is None:
                raise ValueError("vLLM provider requires REAL execution and a server URL")
            if (
                self.server_url.username
                or self.server_url.password
                or self.server_url.query
                or self.server_url.fragment
            ):
                raise ValueError("vLLM server URL cannot contain credentials, query, or fragment")
        return self


class BenchmarkRunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    benchmark_name: str
    provider: str
    model_name: str
    execution_type: str
    server_url: str | None
    status: BenchmarkStatus
    request_count: int
    concurrency: int
    input_tokens: int
    output_tokens: int
    simulated_latency_ms: float
    successful_requests: int
    failed_requests: int
    average_latency_ms: float | None
    minimum_latency_ms: float | None
    maximum_latency_ms: float | None
    p50_latency_ms: float | None
    p95_latency_ms: float | None
    p99_latency_ms: float | None
    requests_per_second: float | None
    input_tokens_per_second: float | None
    output_tokens_per_second: float | None
    tokens_per_second: float | None
    time_to_first_token_ms: float | None
    execution_duration_seconds: float | None
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime
    error_message: str | None


class BenchmarkStatusResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    status: BenchmarkStatus
    started_at: datetime | None
    completed_at: datetime | None


class BenchmarkResultsResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    status: BenchmarkStatus
    execution_type: str
    request_count: int
    successful_requests: int
    failed_requests: int
    average_latency_ms: float | None
    minimum_latency_ms: float | None
    maximum_latency_ms: float | None
    p50_latency_ms: float | None
    p95_latency_ms: float | None
    p99_latency_ms: float | None
    requests_per_second: float | None
    input_tokens_per_second: float | None
    output_tokens_per_second: float | None
    tokens_per_second: float | None
    time_to_first_token_ms: float | None
    execution_duration_seconds: float | None
    error_message: str | None
