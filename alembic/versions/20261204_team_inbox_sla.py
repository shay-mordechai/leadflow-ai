"""Add team inbox routing, private notes, and SLA configuration.

Revision ID: 20261204_team_inbox_sla
Revises: 20261203_marketing_report_cache
Create Date: 2026-12-04 00:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

import src.core.database.session
from alembic import op

revision: str = "20261204_team_inbox_sla"
down_revision: str | Sequence[str] | None = "20261203_marketing_report_cache"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("business_profiles") as batch_op:
        batch_op.add_column(
            sa.Column("sla_target_minutes", sa.Integer(), server_default="15", nullable=False)
        )

    op.create_table(
        "team_members",
        sa.Column("id", src.core.database.session.GUID(), nullable=False),
        sa.Column("tenant_id", src.core.database.session.GUID(), nullable=False),
        sa.Column("display_name", sa.String(length=100), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["users.id"], name="fk_team_members_tenant_id", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_team_members_tenant_id_id"),
    )
    op.create_index("ix_team_members_tenant_id", "team_members", ["tenant_id"], unique=False)
    op.create_index("ix_team_members_is_active", "team_members", ["is_active"], unique=False)

    with op.batch_alter_table("leads") as batch_op:
        batch_op.add_column(sa.Column("assigned_agent_id", src.core.database.session.GUID()))
        batch_op.create_unique_constraint("uq_leads_user_id_id", ["user_id", "id"])
        batch_op.create_foreign_key(
            "fk_leads_assigned_agent_tenant",
            "team_members",
            ["user_id", "assigned_agent_id"],
            ["tenant_id", "id"],
        )
        batch_op.create_index("ix_leads_assigned_agent_id", ["assigned_agent_id"], unique=False)

    op.create_table(
        "internal_notes",
        sa.Column("id", src.core.database.session.GUID(), nullable=False),
        sa.Column("tenant_id", src.core.database.session.GUID(), nullable=False),
        sa.Column("lead_id", src.core.database.session.GUID(), nullable=False),
        sa.Column("author_agent_id", src.core.database.session.GUID(), nullable=True),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["users.id"], name="fk_internal_notes_tenant_id", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "lead_id"],
            ["leads.user_id", "leads.id"],
            name="fk_internal_notes_lead_tenant",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "author_agent_id"],
            ["team_members.tenant_id", "team_members.id"],
            name="fk_internal_notes_author_agent_tenant",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_internal_notes_tenant_id", "internal_notes", ["tenant_id"], unique=False)
    op.create_index("ix_internal_notes_lead_id", "internal_notes", ["lead_id"], unique=False)
    op.create_index(
        "ix_internal_notes_tenant_lead_created",
        "internal_notes",
        ["tenant_id", "lead_id", "created_at"],
        unique=False,
    )

    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for table in ("team_members", "internal_notes"):
            op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;")
            op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY;")
            op.execute(
                f"""
                CREATE POLICY tenant_isolation_policy ON {table}
                FOR ALL
                USING (
                    tenant_id::text =
                    NULLIF(current_setting('app.current_tenant_id', true), '')::text
                )
                WITH CHECK (
                    tenant_id::text =
                    NULLIF(current_setting('app.current_tenant_id', true), '')::text
                );
                """
            )
        op.execute(
            """
            DO $$
            BEGIN
                IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'leadflow_reader') THEN
                    GRANT SELECT ON team_members, internal_notes TO leadflow_reader;
                END IF;
                IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'leadflow_writer') THEN
                    GRANT SELECT, INSERT, UPDATE, DELETE ON team_members, internal_notes TO leadflow_writer;
                END IF;
            END
            $$;
            """
        )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for table in ("internal_notes", "team_members"):
            op.execute(f"DROP POLICY IF EXISTS tenant_isolation_policy ON {table};")
            op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY;")

    op.drop_index("ix_internal_notes_tenant_lead_created", table_name="internal_notes")
    op.drop_index("ix_internal_notes_lead_id", table_name="internal_notes")
    op.drop_index("ix_internal_notes_tenant_id", table_name="internal_notes")
    op.drop_table("internal_notes")

    with op.batch_alter_table("leads") as batch_op:
        batch_op.drop_index("ix_leads_assigned_agent_id")
        batch_op.drop_constraint("fk_leads_assigned_agent_tenant", type_="foreignkey")
        batch_op.drop_constraint("uq_leads_user_id_id", type_="unique")
        batch_op.drop_column("assigned_agent_id")

    op.drop_index("ix_team_members_is_active", table_name="team_members")
    op.drop_index("ix_team_members_tenant_id", table_name="team_members")
    op.drop_table("team_members")

    with op.batch_alter_table("business_profiles") as batch_op:
        batch_op.drop_column("sla_target_minutes")
