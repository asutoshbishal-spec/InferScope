"""add missing benchmark integrity constraints

Revision ID: 408ae95317d6
Revises: b54edcfb647e
Create Date: 2026-12-22 17:08:21.059997

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import context, op

# revision identifiers, used by Alembic.
revision: str = "408ae95317d6"
down_revision: str | Sequence[str] | None = "b54edcfb647e"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add the intended benchmark integrity checks without changing records."""
    if not context.is_offline_mode():
        bind = op.get_bind()
        invalid_results = bind.scalar(
            sa.text(
                "SELECT count(*) FROM benchmark_runs "
                "WHERE successful_requests + failed_requests > request_count"
            )
        )
        invalid_configuration = bind.scalar(
            sa.text(
                "SELECT count(*) FROM benchmark_runs "
                "WHERE input_tokens < 0 OR output_tokens < 0 OR simulated_latency_ms < 0"
            )
        )
        if invalid_results or invalid_configuration:
            raise RuntimeError(
                "Cannot add benchmark integrity constraints: "
                f"{invalid_results} row(s) violate request totals and "
                f"{invalid_configuration} row(s) have negative configuration values. "
                "Resolve those records explicitly, then rerun the migration."
            )

    op.create_check_constraint(
        "ck_benchmark_runs_results_within_request_count",
        "benchmark_runs",
        "successful_requests + failed_requests <= request_count",
    )
    op.create_check_constraint(
        "ck_benchmark_runs_nonnegative_configuration",
        "benchmark_runs",
        "input_tokens >= 0 AND output_tokens >= 0 AND simulated_latency_ms >= 0",
    )


def downgrade() -> None:
    """Remove only the two benchmark constraints added by this revision."""
    op.drop_constraint(
        "ck_benchmark_runs_nonnegative_configuration",
        "benchmark_runs",
        type_="check",
    )
    op.drop_constraint(
        "ck_benchmark_runs_results_within_request_count",
        "benchmark_runs",
        type_="check",
    )
