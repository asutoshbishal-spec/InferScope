"""Baseline existing InferScope database schema.

Revision ID: b54edcfb647e
Revises:
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b54edcfb647e"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "inference_requests",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("provider", sa.String(length=100), nullable=False),
        sa.Column("model_name", sa.String(length=255), nullable=False),
        sa.Column("status", sa.String(length=50), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=False),
        sa.Column("output_tokens", sa.Integer(), nullable=False),
        sa.Column("time_to_first_token_ms", sa.Float(), nullable=True),
        sa.Column("total_latency_ms", sa.Float(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_inference_requests_id",
        "inference_requests",
        ["id"],
        unique=False,
    )

    op.create_table(
        "benchmark_runs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("benchmark_name", sa.String(length=100), nullable=False),
        sa.Column("provider", sa.String(length=50), nullable=False),
        sa.Column("model_name", sa.String(length=255), nullable=False),
        sa.Column("execution_type", sa.String(length=30), nullable=False),
        sa.Column("server_url", sa.String(length=2048), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("request_count", sa.Integer(), nullable=False),
        sa.Column("concurrency", sa.Integer(), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=False),
        sa.Column("output_tokens", sa.Integer(), nullable=False),
        sa.Column("simulated_latency_ms", sa.Float(), nullable=False),
        sa.Column("successful_requests", sa.Integer(), nullable=False),
        sa.Column("failed_requests", sa.Integer(), nullable=False),
        sa.Column("average_latency_ms", sa.Float(), nullable=True),
        sa.Column("minimum_latency_ms", sa.Float(), nullable=True),
        sa.Column("maximum_latency_ms", sa.Float(), nullable=True),
        sa.Column("p50_latency_ms", sa.Float(), nullable=True),
        sa.Column("p95_latency_ms", sa.Float(), nullable=True),
        sa.Column("p99_latency_ms", sa.Float(), nullable=True),
        sa.Column("requests_per_second", sa.Float(), nullable=True),
        sa.Column("input_tokens_per_second", sa.Float(), nullable=True),
        sa.Column("output_tokens_per_second", sa.Float(), nullable=True),
        sa.Column("tokens_per_second", sa.Float(), nullable=True),
        sa.Column("time_to_first_token_ms", sa.Float(), nullable=True),
        sa.Column("execution_duration_seconds", sa.Float(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_message", sa.String(length=500), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('queued', 'running', 'completed', 'failed')",
            name="ck_benchmark_runs_status",
        ),
        sa.CheckConstraint(
            "request_count > 0 AND concurrency > 0",
            name="ck_benchmark_runs_positive_workload",
        ),
        sa.CheckConstraint(
            "successful_requests >= 0 AND failed_requests >= 0",
            name="ck_benchmark_runs_nonnegative_results",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_benchmark_runs_id",
        "benchmark_runs",
        ["id"],
        unique=False,
    )
    op.create_index(
        "ix_benchmark_runs_created_at",
        "benchmark_runs",
        ["created_at"],
        unique=False,
    )
    op.create_index(
        "ix_benchmark_runs_status",
        "benchmark_runs",
        ["status"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_table("benchmark_runs")
    op.drop_table("inference_requests")
