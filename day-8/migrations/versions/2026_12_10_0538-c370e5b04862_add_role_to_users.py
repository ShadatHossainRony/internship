"""add role to users

Revision ID: c370e5b04862
Revises: c2ac0cd3914f
Create Date: 2026-12-10 05:38:01.337151

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c370e5b04862"
down_revision: str | Sequence[str] | None = "c2ac0cd3914f"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


# Created and dropped by hand: add_column doesn't manage PostgreSQL enum types.
user_role = sa.Enum("member", "admin", name="user_role")


def upgrade() -> None:
    """Upgrade schema."""
    user_role.create(op.get_bind(), checkfirst=True)
    # Existing users become members; only an admin can promote someone.
    op.add_column(
        "users",
        sa.Column("role", user_role, server_default="member", nullable=False),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("users", "role")
    user_role.drop(op.get_bind(), checkfirst=True)
