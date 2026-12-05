"""add durable AI Model Lab storage cleanup queue

Revision ID: d5e7a1c9b204
Revises: c4d8e2a91f70
Create Date: 2026-12-05
"""
from alembic import op
import sqlalchemy as sa


revision = "d5e7a1c9b204"
down_revision = "c4d8e2a91f70"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "ml_lab_storage_deletions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("object_keys", sa.JSON(), nullable=False),
        sa.Column("storage_prefix", sa.String(length=500), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="pending"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_error", sa.String(length=1000), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("processed_at", sa.DateTime(), nullable=True),
    )
    op.create_index(
        "ix_ml_lab_storage_deletions_status",
        "ml_lab_storage_deletions",
        ["status"],
    )


def downgrade():
    op.drop_index(
        "ix_ml_lab_storage_deletions_status",
        table_name="ml_lab_storage_deletions",
    )
    op.drop_table("ml_lab_storage_deletions")
