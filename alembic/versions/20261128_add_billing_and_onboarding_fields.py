"""add_billing_and_onboarding_fields

Revision ID: b7c8d9e0f1a2
Revises: f6f86d3120ee
Create Date: 2026-11-28 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b7c8d9e0f1a2"
down_revision: str | Sequence[str] | None = "f6f86d3120ee"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("users", sa.Column("trial_ends_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("users", sa.Column("meshulam_transaction_id", sa.String(), nullable=True))
    op.add_column("users", sa.Column("meshulam_process_token", sa.String(), nullable=True))

    op.add_column("business_profiles", sa.Column("operating_hours", sa.Text(), nullable=True))
    op.add_column("business_profiles", sa.Column("location_service_area", sa.Text(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("business_profiles", "location_service_area")
    op.drop_column("business_profiles", "operating_hours")

    op.drop_column("users", "meshulam_process_token")
    op.drop_column("users", "meshulam_transaction_id")
    op.drop_column("users", "trial_ends_at")
