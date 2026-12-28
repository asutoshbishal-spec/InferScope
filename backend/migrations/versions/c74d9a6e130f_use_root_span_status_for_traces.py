"""use root span status for trace outcomes

Revision ID: c74d9a6e130f
Revises: 8f068d7dd880
Create Date: 2026-12-28
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c74d9a6e130f"
down_revision: str | Sequence[str] | None = "8f068d7dd880"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Make the root span authoritative while retaining all span-level errors."""
    op.execute(
        sa.text(
            """
            UPDATE traces AS t
            SET status = (
                SELECT CASE root.status_code
                    WHEN 0 THEN 'UNSET'
                    WHEN 1 THEN 'OK'
                    WHEN 2 THEN 'ERROR'
                    ELSE 'UNSET'
                END
                FROM spans AS root
                WHERE root.trace_id = t.trace_id
                  AND root.parent_span_id IS NULL
                ORDER BY root.start_time ASC NULLS LAST, root.span_id
                LIMIT 1
            )
            """
        )
    )


def downgrade() -> None:
    """Restore the former any-span error aggregation."""
    op.execute(
        sa.text(
            """
            UPDATE traces AS t
            SET status = CASE
                WHEN EXISTS (
                    SELECT 1 FROM spans AS s
                    WHERE s.trace_id = t.trace_id AND s.status_code = 2
                ) THEN 'ERROR'
                WHEN EXISTS (
                    SELECT 1 FROM spans AS s
                    WHERE s.trace_id = t.trace_id AND s.status_code = 1
                ) THEN 'OK'
                WHEN EXISTS (
                    SELECT 1 FROM spans AS s WHERE s.trace_id = t.trace_id
                ) THEN 'UNSET'
                ELSE NULL
            END
            """
        )
    )
