"""Add password reset timestamp to users.

Revision ID: 4c8d9e0f1a2b
Revises: 3b7c8d9e0f1a
Create Date: 2026-12-04
"""
from alembic import op
import sqlalchemy as sa

revision = "4c8d9e0f1a2b"
down_revision = "3b7c8d9e0f1a"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("password_reset_sent_at", sa.DateTime(timezone=True), nullable=True))


def downgrade():
    op.drop_column("users", "password_reset_sent_at")
