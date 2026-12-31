"""Add durable benchmark queue leases, retries, and worker heartbeats.

Revision ID: d19f0c6a7812
Revises: c74d9a6e130f
Create Date: 2026-12-28 16:10:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import context, op

revision: str = "d19f0c6a7812"
down_revision: str | Sequence[str] | None = "c74d9a6e130f"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "benchmark_runs",
        sa.Column("attempt_count", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column(
        "benchmark_runs",
        sa.Column("max_attempts", sa.Integer(), server_default="3", nullable=False),
    )
    op.add_column("benchmark_runs", sa.Column("worker_id", sa.String(128), nullable=True))
    op.add_column("benchmark_runs", sa.Column("lease_token", sa.String(36), nullable=True))
    op.add_column(
        "benchmark_runs", sa.Column("heartbeat_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "benchmark_runs", sa.Column("next_retry_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column("benchmark_runs", sa.Column("idempotency_key", sa.String(128), nullable=True))
    op.add_column("benchmark_runs", sa.Column("retry_of_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "fk_benchmark_runs_retry_of_id",
        "benchmark_runs",
        "benchmark_runs",
        ["retry_of_id"],
        ["id"],
        ondelete="SET NULL",
    )

    op.drop_constraint("ck_benchmark_runs_status", "benchmark_runs", type_="check")
    op.create_check_constraint(
        "ck_benchmark_runs_status",
        "benchmark_runs",
        "status IN ('queued', 'running', 'retrying', 'completed', 'failed', 'cancelled')",
    )
    op.create_check_constraint(
        "ck_benchmark_runs_attempt_bounds",
        "benchmark_runs",
        "attempt_count >= 0 AND max_attempts >= 1 AND attempt_count <= max_attempts",
    )
    op.create_index(
        "ix_benchmark_runs_ready",
        "benchmark_runs",
        ["status", "next_retry_at", "created_at"],
    )
    op.create_index("ix_benchmark_runs_lease", "benchmark_runs", ["status", "heartbeat_at"])
    op.create_unique_constraint(
        "uq_benchmark_runs_idempotency_key", "benchmark_runs", ["idempotency_key"]
    )

    op.create_table(
        "benchmark_workers",
        sa.Column("worker_id", sa.String(128), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("current_job_id", sa.Integer(), nullable=True),
        sa.Column(
            "started_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("heartbeat_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("stopped_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('starting', 'idle', 'busy', 'stopping', 'stopped')",
            name="ck_benchmark_workers_status",
        ),
        sa.ForeignKeyConstraint(["current_job_id"], ["benchmark_runs.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("worker_id"),
    )
    op.create_index("ix_benchmark_workers_heartbeat", "benchmark_workers", ["heartbeat_at"])


def downgrade() -> None:
    if not context.is_offline_mode():
        bind = op.get_bind()
        outstanding = bind.scalar(
            sa.text(
                "SELECT count(*) FROM benchmark_runs "
                "WHERE status IN ('running', 'retrying', 'cancelled')"
            )
        )
        if outstanding:
            raise RuntimeError(
                "Cannot downgrade durable benchmark jobs while running, retrying, or cancelled "
                "rows exist. "
                "Resolve or archive those rows explicitly first."
            )
    op.drop_index("ix_benchmark_workers_heartbeat", table_name="benchmark_workers")
    op.drop_table("benchmark_workers")
    op.drop_constraint("uq_benchmark_runs_idempotency_key", "benchmark_runs", type_="unique")
    op.drop_index("ix_benchmark_runs_lease", table_name="benchmark_runs")
    op.drop_index("ix_benchmark_runs_ready", table_name="benchmark_runs")
    op.drop_constraint("ck_benchmark_runs_attempt_bounds", "benchmark_runs", type_="check")
    op.drop_constraint("ck_benchmark_runs_status", "benchmark_runs", type_="check")
    op.create_check_constraint(
        "ck_benchmark_runs_status",
        "benchmark_runs",
        "status IN ('queued', 'running', 'completed', 'failed')",
    )
    op.drop_constraint("fk_benchmark_runs_retry_of_id", "benchmark_runs", type_="foreignkey")
    op.drop_column("benchmark_runs", "retry_of_id")
    op.drop_column("benchmark_runs", "idempotency_key")
    op.drop_column("benchmark_runs", "next_retry_at")
    op.drop_column("benchmark_runs", "heartbeat_at")
    op.drop_column("benchmark_runs", "lease_token")
    op.drop_column("benchmark_runs", "worker_id")
    op.drop_column("benchmark_runs", "max_attempts")
    op.drop_column("benchmark_runs", "attempt_count")
