"""merge p19 team inbox sla migration

Revision ID: a21df32b24b4
Revises: 20261204_team_inbox_sla, 4831065d536b
Create Date: 2026-12-04 01:45:35.032885

"""

from collections.abc import Sequence

# revision identifiers, used by Alembic.
revision: str = "a21df32b24b4"
down_revision: str | Sequence[str] | None = ("20261204_team_inbox_sla", "4831065d536b")
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""


def downgrade() -> None:
    """Downgrade schema."""
