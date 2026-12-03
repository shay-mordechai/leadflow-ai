"""add telephony lead source

Revision ID: 20261204_telephony_lead_source
Revises: 20261203_marketing_report_cache
Create Date: 2026-12-04 00:00:00.000000
"""

from collections.abc import Sequence

from alembic import op

revision: str = "20261204_telephony_lead_source"
down_revision: str | Sequence[str] | None = "20261203_marketing_report_cache"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute("ALTER TYPE leadsource ADD VALUE IF NOT EXISTS 'TELEPHONY'")


def downgrade() -> None:
    # PostgreSQL enum labels cannot be removed safely without rewriting stored data.
    pass
