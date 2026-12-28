"""add agent trace storage

Revision ID: 8f068d7dd880
Revises: 408ae95317d6
Create Date: 2026-12-22

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "8f068d7dd880"
down_revision: str | Sequence[str] | None = "408ae95317d6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "traces",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("trace_id", sa.String(length=32), nullable=False),
        sa.Column("service_name", sa.Text(), nullable=True),
        sa.Column("operation_name", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=8), nullable=True),
        sa.Column("start_time", sa.DateTime(timezone=True), nullable=True),
        sa.Column("end_time", sa.DateTime(timezone=True), nullable=True),
        sa.Column("duration_ms", sa.Float(), nullable=True),
        sa.Column("span_count", sa.Integer(), nullable=False),
        sa.Column("error_count", sa.Integer(), nullable=False),
        sa.Column("resource_attributes", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("trace_id", name="uq_traces_trace_id"),
    )
    op.create_index("ix_traces_duration_ms", "traces", ["duration_ms"], unique=False)
    op.create_index(
        "ix_traces_service_start", "traces", ["service_name", "start_time"], unique=False
    )
    op.create_index("ix_traces_start_time", "traces", ["start_time"], unique=False)
    op.create_index("ix_traces_status_start", "traces", ["status", "start_time"], unique=False)

    op.create_table(
        "spans",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("trace_id", sa.String(length=32), nullable=False),
        sa.Column("span_id", sa.String(length=16), nullable=False),
        sa.Column("parent_span_id", sa.String(length=16), nullable=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("kind", sa.Integer(), nullable=False),
        sa.Column("status_code", sa.Integer(), nullable=False),
        sa.Column("status_message", sa.Text(), nullable=True),
        sa.Column("start_time", sa.DateTime(timezone=True), nullable=True),
        sa.Column("end_time", sa.DateTime(timezone=True), nullable=True),
        sa.Column("duration_ms", sa.Float(), nullable=True),
        sa.Column("attributes", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("resource_attributes", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("scope_attributes", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["trace_id"], ["traces.trace_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("trace_id", "span_id", name="uq_spans_trace_id_span_id"),
    )
    op.create_index("ix_spans_status", "spans", ["status_code"], unique=False)
    op.create_index("ix_spans_trace_parent", "spans", ["trace_id", "parent_span_id"], unique=False)
    op.create_index("ix_spans_trace_start", "spans", ["trace_id", "start_time"], unique=False)

    op.create_table(
        "span_events",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("trace_id", sa.String(length=32), nullable=False),
        sa.Column("span_id", sa.String(length=16), nullable=False),
        sa.Column("event_index", sa.Integer(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=True),
        sa.Column("attributes", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["trace_id", "span_id"],
            ["spans.trace_id", "spans.span_id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("trace_id", "span_id", "event_index", name="uq_span_events_position"),
    )
    op.create_index(
        "ix_span_events_trace_timestamp",
        "span_events",
        ["trace_id", "timestamp"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_span_events_trace_timestamp", table_name="span_events")
    op.drop_table("span_events")
    op.drop_index("ix_spans_trace_start", table_name="spans")
    op.drop_index("ix_spans_trace_parent", table_name="spans")
    op.drop_index("ix_spans_status", table_name="spans")
    op.drop_table("spans")
    op.drop_index("ix_traces_status_start", table_name="traces")
    op.drop_index("ix_traces_start_time", table_name="traces")
    op.drop_index("ix_traces_service_start", table_name="traces")
    op.drop_index("ix_traces_duration_ms", table_name="traces")
    op.drop_table("traces")
