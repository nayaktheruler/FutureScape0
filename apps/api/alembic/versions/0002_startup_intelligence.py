"""Add startup decision intelligence tables.

Revision ID: 0002_startup_intelligence
Revises: 0001_initial_schema
Create Date: 2026-12-25
"""
from __future__ import annotations

from alembic import op

from app.core.database import Base
import app.models  # noqa: F401

revision = "0002_startup_intelligence"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind, checkfirst=True)


def downgrade() -> None:
    pass
