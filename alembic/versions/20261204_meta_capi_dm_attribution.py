"""Persist Meta DM attribution and CAPI credentials.

Revision ID: 20261204_meta_capi_dm
Revises: 20261203_marketing_report_cache
Create Date: 2026-12-04 00:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261204_meta_capi_dm"
down_revision: str | Sequence[str] | None = "20261203_marketing_report_cache"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("business_profiles") as batch_op:
        batch_op.add_column(sa.Column("meta_pixel_id", sa.String(), nullable=True))
        batch_op.add_column(sa.Column("meta_capi_access_token", sa.Text(), nullable=True))

    with op.batch_alter_table("leads") as batch_op:
        batch_op.add_column(sa.Column("meta_sender_id", sa.String(), nullable=True))
        batch_op.add_column(sa.Column("ctwa_clid", sa.String(), nullable=True))
        batch_op.create_index("ix_leads_meta_sender_id", ["meta_sender_id"], unique=False)


def downgrade() -> None:
    with op.batch_alter_table("leads") as batch_op:
        batch_op.drop_index("ix_leads_meta_sender_id")
        batch_op.drop_column("ctwa_clid")
        batch_op.drop_column("meta_sender_id")

    with op.batch_alter_table("business_profiles") as batch_op:
        batch_op.drop_column("meta_capi_access_token")
        batch_op.drop_column("meta_pixel_id")
