"""store original source URL for imported AI Model Lab images

Revision ID: f2a8c6d91e43
Revises: e91f6a2c4b80
Create Date: 2026-12-05
"""
from alembic import op
import sqlalchemy as sa


revision = "f2a8c6d91e43"
down_revision = "e91f6a2c4b80"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "ml_lab_images",
        sa.Column("source_url", sa.String(length=2048), nullable=True),
    )


def downgrade():
    op.drop_column("ml_lab_images", "source_url")
