"""add appointments table and columns for lead warming lifecycle with rls

Revision ID: 20261203_lead_warming_lifecycle
Revises: 20261202_call_analyses
Create Date: 2026-12-03 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

import src.core.database.session
from alembic import op

revision: str = "20261203_lead_warming_lifecycle"
down_revision: str | Sequence[str] | None = "20261202_call_analyses"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. Create appointments table
    op.create_table(
        "appointments",
        sa.Column("id", src.core.database.session.GUID(), nullable=False),
        sa.Column("user_id", src.core.database.session.GUID(), nullable=False),
        sa.Column("lead_id", src.core.database.session.GUID(), nullable=False),
        sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(), nullable=False, server_default=sa.text("'CONFIRMED'")),
        sa.Column("service_name", sa.String(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("reminder_sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=True,
        ),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["lead_id"], ["leads.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("appointments", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_appointments_user_id"), ["user_id"], unique=False)
        batch_op.create_index(batch_op.f("ix_appointments_lead_id"), ["lead_id"], unique=False)
        batch_op.create_index(
            batch_op.f("ix_appointments_scheduled_at"), ["scheduled_at"], unique=False
        )
        batch_op.create_index(batch_op.f("ix_appointments_status"), ["status"], unique=False)
        batch_op.create_index(
            batch_op.f("ix_appointments_reminder_sent_at"), ["reminder_sent_at"], unique=False
        )

    op.execute("ALTER TABLE appointments ENABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE appointments FORCE ROW LEVEL SECURITY;")
    op.execute("""
        CREATE POLICY tenant_isolation_policy ON appointments
        FOR ALL
        USING (user_id = nullif(current_setting('app.current_tenant_id', true), '')::uuid)
        WITH CHECK (user_id = nullif(current_setting('app.current_tenant_id', true), '')::uuid);
    """)

    # 2. Add diagnostic columns to leads
    with op.batch_alter_table("leads", schema=None) as batch_op:
        batch_op.add_column(sa.Column("diagnostic_question", sa.Text(), nullable=True))
        batch_op.add_column(sa.Column("diagnostic_answer", sa.Text(), nullable=True))
        batch_op.add_column(
            sa.Column("diagnostic_sent_at", sa.DateTime(timezone=True), nullable=True)
        )

    # 3. Add lifecycle columns to call_analyses
    with op.batch_alter_table("call_analyses", schema=None) as batch_op:
        batch_op.add_column(sa.Column("lead_id", src.core.database.session.GUID(), nullable=True))
        batch_op.add_column(
            sa.Column("outcome", sa.String(), server_default=sa.text("'UNKNOWN'"), nullable=True)
        )
        batch_op.add_column(sa.Column("primary_pain_point", sa.Text(), nullable=True))
        batch_op.add_column(
            sa.Column("value_drop_sent_at", sa.DateTime(timezone=True), nullable=True)
        )
        batch_op.create_foreign_key(
            "fk_call_analyses_lead_id", "leads", ["lead_id"], ["id"], ondelete="SET NULL"
        )
        batch_op.create_index(batch_op.f("ix_call_analyses_lead_id"), ["lead_id"], unique=False)
        batch_op.create_index(batch_op.f("ix_call_analyses_outcome"), ["outcome"], unique=False)
        batch_op.create_index(
            batch_op.f("ix_call_analyses_value_drop_sent_at"), ["value_drop_sent_at"], unique=False
        )


def downgrade() -> None:
    with op.batch_alter_table("call_analyses", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_call_analyses_value_drop_sent_at"))
        batch_op.drop_index(batch_op.f("ix_call_analyses_outcome"))
        batch_op.drop_index(batch_op.f("ix_call_analyses_lead_id"))
        batch_op.drop_constraint("fk_call_analyses_lead_id", type_="foreignkey")
        batch_op.drop_column("value_drop_sent_at")
        batch_op.drop_column("primary_pain_point")
        batch_op.drop_column("outcome")
        batch_op.drop_column("lead_id")

    with op.batch_alter_table("leads", schema=None) as batch_op:
        batch_op.drop_column("diagnostic_sent_at")
        batch_op.drop_column("diagnostic_answer")
        batch_op.drop_column("diagnostic_question")

    op.execute("DROP POLICY IF EXISTS tenant_isolation_policy ON appointments;")
    op.execute("ALTER TABLE appointments DISABLE ROW LEVEL SECURITY;")
    with op.batch_alter_table("appointments", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_appointments_reminder_sent_at"))
        batch_op.drop_index(batch_op.f("ix_appointments_status"))
        batch_op.drop_index(batch_op.f("ix_appointments_scheduled_at"))
        batch_op.drop_index(batch_op.f("ix_appointments_lead_id"))
        batch_op.drop_index(batch_op.f("ix_appointments_user_id"))
    op.drop_table("appointments")
