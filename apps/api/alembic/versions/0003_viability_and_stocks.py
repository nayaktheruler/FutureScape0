"""Add business viability, ML registry, and stock intelligence tables.

Revision ID: 0003_viability_and_stocks
Revises: 0002_startup_intelligence
Create Date: 2026-12-25
"""
from __future__ import annotations

from alembic import op

from app.core.database import Base
import app.models  # noqa: F401

revision = "0003_viability_and_stocks"
down_revision = "0002_startup_intelligence"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind, checkfirst=True)


def downgrade() -> None:
    pass
