"""add index for the user list order

Revision ID: 1ea4c6f7e284
Revises: 213446ee247d
Create Date: 2026-12-30 02:29:27.783601

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "1ea4c6f7e284"
down_revision: str | Sequence[str] | None = "213446ee247d"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    # CONCURRENTLY builds the index while the table stays writable; a plain CREATE INDEX blocks
    # writes to users for the whole build. It can't run inside a transaction.
    with op.get_context().autocommit_block():
        op.create_index(
            "ix_users_created_at_id",
            "users",
            ["created_at", "id"],
            unique=False,
            postgresql_concurrently=True,
        )


def downgrade() -> None:
    """Downgrade schema."""
    with op.get_context().autocommit_block():
        op.drop_index("ix_users_created_at_id", table_name="users", postgresql_concurrently=True)
