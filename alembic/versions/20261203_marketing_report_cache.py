"""Add RLS-protected pre-computed marketing report cache.

Revision ID: 20261203_marketing_report_cache
Revises: 20261203_lead_warming_lifecycle
Create Date: 2026-12-03 20:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

import src.core.database.session
from alembic import op

revision: str = "20261203_marketing_report_cache"
down_revision: str | Sequence[str] | None = "20261203_lead_warming_lifecycle"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "marketing_report_cache",
        sa.Column("id", src.core.database.session.GUID(), nullable=False),
        sa.Column(
            "user_id",
            src.core.database.session.GUID(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("report", sa.JSON(), nullable=False),
        sa.Column(
            "generated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", name="uq_marketing_report_cache_user_id"),
    )
    op.create_index(
        "ix_marketing_report_cache_user_id",
        "marketing_report_cache",
        ["user_id"],
        unique=False,
    )

    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("ALTER TABLE marketing_report_cache ENABLE ROW LEVEL SECURITY;")
        op.execute("ALTER TABLE marketing_report_cache FORCE ROW LEVEL SECURITY;")
        op.execute(
            """
            CREATE POLICY tenant_isolation_policy ON marketing_report_cache
            FOR ALL
            USING (
                user_id::text = NULLIF(current_setting('app.current_tenant_id', true), '')::text
                OR NULLIF(current_setting('app.rls_bypass', true), '') = 'on'
            )
            WITH CHECK (
                user_id::text = NULLIF(current_setting('app.current_tenant_id', true), '')::text
                OR NULLIF(current_setting('app.rls_bypass', true), '') = 'on'
            );
            """
        )
        op.execute(
            """
            DO $$
            BEGIN
                IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'leadflow_reader') THEN
                    GRANT SELECT ON marketing_report_cache TO leadflow_reader;
                END IF;
                IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'leadflow_writer') THEN
                    GRANT SELECT, INSERT, UPDATE, DELETE ON marketing_report_cache TO leadflow_writer;
                END IF;
            END
            $$;
            """
        )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("DROP POLICY IF EXISTS tenant_isolation_policy ON marketing_report_cache;")
        op.execute("ALTER TABLE marketing_report_cache DISABLE ROW LEVEL SECURITY;")
    op.drop_index(
        "ix_marketing_report_cache_user_id",
        table_name="marketing_report_cache",
    )
    op.drop_table("marketing_report_cache")
