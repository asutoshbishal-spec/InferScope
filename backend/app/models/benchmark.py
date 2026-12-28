from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Float,
    Index,
    Integer,
    String,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class BenchmarkRun(Base):
    __tablename__ = "benchmark_runs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued', 'running', 'completed', 'failed')",
            name="ck_benchmark_runs_status",
        ),
        CheckConstraint(
            "request_count > 0 AND concurrency > 0",
            name="ck_benchmark_runs_positive_workload",
        ),
        CheckConstraint(
            "successful_requests >= 0 AND failed_requests >= 0",
            name="ck_benchmark_runs_nonnegative_results",
        ),
        CheckConstraint(
            "successful_requests + failed_requests <= request_count",
            name="ck_benchmark_runs_results_within_request_count",
        ),
        CheckConstraint(
            "input_tokens >= 0 AND output_tokens >= 0 AND simulated_latency_ms >= 0",
            name="ck_benchmark_runs_nonnegative_configuration",
        ),
        Index("ix_benchmark_runs_created_at", "created_at"),
        Index("ix_benchmark_runs_status", "status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    benchmark_name: Mapped[str] = mapped_column(String(100), nullable=False)
    provider: Mapped[str] = mapped_column(String(50), nullable=False)
    model_name: Mapped[str] = mapped_column(String(255), nullable=False)
    execution_type: Mapped[str] = mapped_column(String(30), nullable=False)
    server_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="queued")

    request_count: Mapped[int] = mapped_column(Integer, nullable=False)
    concurrency: Mapped[int] = mapped_column(Integer, nullable=False)
    input_tokens: Mapped[int] = mapped_column(Integer, nullable=False)
    output_tokens: Mapped[int] = mapped_column(Integer, nullable=False)
    simulated_latency_ms: Mapped[float] = mapped_column(Float, nullable=False)

    successful_requests: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed_requests: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    average_latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    minimum_latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    maximum_latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    p50_latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    p95_latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    p99_latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    requests_per_second: Mapped[float | None] = mapped_column(Float, nullable=True)
    input_tokens_per_second: Mapped[float | None] = mapped_column(Float, nullable=True)
    output_tokens_per_second: Mapped[float | None] = mapped_column(Float, nullable=True)
    tokens_per_second: Mapped[float | None] = mapped_column(Float, nullable=True)
    time_to_first_token_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    execution_duration_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)

    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error_message: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
