"""add call_analyses table with rls

Revision ID: 20261202_call_analyses
Revises: c8d9e0f1a2b3
Create Date: 2026-12-02 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

import src.core.database.session
from alembic import op

revision: str = "20261202_call_analyses"
down_revision: str | Sequence[str] | None = "c8d9e0f1a2b3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "call_analyses",
        sa.Column("id", src.core.database.session.GUID(), nullable=False),
        sa.Column("user_id", src.core.database.session.GUID(), nullable=False),
        sa.Column("call_sid", sa.String(), nullable=False),
        sa.Column("from_number", sa.String(), nullable=False),
        sa.Column("to_number", sa.String(), nullable=False),
        sa.Column("transcript", sa.Text(), nullable=False),
        sa.Column("call_summary", sa.Text(), nullable=True),
        sa.Column("unresolved_question", sa.Text(), nullable=True),
        sa.Column(
            "should_send_whatsapp", sa.Boolean(), nullable=False, server_default=sa.text("false")
        ),
        sa.Column("whatsapp_topic", sa.String(), nullable=True),
        sa.Column("whatsapp_answer", sa.Text(), nullable=True),
        sa.Column(
            "requires_human_approval", sa.Boolean(), nullable=False, server_default=sa.text("true")
        ),
        sa.Column("confidence_score", sa.Float(), nullable=False, server_default=sa.text("0.0")),
        sa.Column("diagnostic_followup_questions", sa.JSON(), nullable=True),
        sa.Column("status", sa.String(), nullable=False, server_default=sa.text("'PROCESSED'")),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=True,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("call_analyses", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_call_analyses_user_id"), ["user_id"], unique=False)
        batch_op.create_index(batch_op.f("ix_call_analyses_call_sid"), ["call_sid"], unique=True)
        batch_op.create_index(batch_op.f("ix_call_analyses_status"), ["status"], unique=False)

    op.execute("ALTER TABLE call_analyses ENABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE call_analyses FORCE ROW LEVEL SECURITY;")
    op.execute("""
        CREATE POLICY tenant_isolation_policy ON call_analyses
        FOR ALL
        USING (user_id = nullif(current_setting('app.current_tenant_id', true), '')::uuid)
        WITH CHECK (user_id = nullif(current_setting('app.current_tenant_id', true), '')::uuid);
    """)


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS tenant_isolation_policy ON call_analyses;")
    op.execute("ALTER TABLE call_analyses DISABLE ROW LEVEL SECURITY;")
    with op.batch_alter_table("call_analyses", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_call_analyses_status"))
        batch_op.drop_index(batch_op.f("ix_call_analyses_call_sid"))
        batch_op.drop_index(batch_op.f("ix_call_analyses_user_id"))
    op.drop_table("call_analyses")
