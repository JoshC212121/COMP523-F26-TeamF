"""Cache Scrydex card lookups for one day.

Revision ID: 20261106_000008
Revises: 20260427_000007
Create Date: 2026-11-06 00:00:08.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261106_000008"
down_revision = "20260427_000007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "scrydex_lookup_cache",
        sa.Column("cache_key", sa.String(), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("cache_key"),
    )


def downgrade() -> None:
    op.drop_table("scrydex_lookup_cache")
