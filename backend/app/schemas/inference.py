from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

InferenceStatus = Literal["queued", "running", "completed", "failed"]


class InferenceRequestCreate(BaseModel):
    provider: str = Field(min_length=1, max_length=100)
    model_name: str = Field(min_length=1, max_length=255)
    status: InferenceStatus

    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)

    time_to_first_token_ms: float | None = Field(default=None, ge=0)
    total_latency_ms: float | None = Field(default=None, ge=0)


class InferenceRequestResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    provider: str
    model_name: str
    status: InferenceStatus
    input_tokens: int
    output_tokens: int
    time_to_first_token_ms: float | None
    total_latency_ms: float | None
    created_at: datetime
