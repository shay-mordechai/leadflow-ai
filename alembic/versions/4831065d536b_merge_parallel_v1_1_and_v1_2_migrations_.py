"""merge parallel v1.1 and v1.2 migrations (p17, p18, p19)

Revision ID: 4831065d536b
Revises: 20261204_meta_capi_dm, 20261204_telephony_lead_source
Create Date: 2026-12-04 01:39:03.363225

"""

from collections.abc import Sequence

# revision identifiers, used by Alembic.
revision: str = "4831065d536b"
down_revision: str | Sequence[str] | None = (
    "20261204_meta_capi_dm",
    "20261204_telephony_lead_source",
)
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""


def downgrade() -> None:
    """Downgrade schema."""
