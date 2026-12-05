"""add durable worker lease fields to AI Model Lab training runs

Revision ID: e91f6a2c4b80
Revises: c4d8e2a91f70
Create Date: 2026-12-05
"""
from alembic import op
import sqlalchemy as sa


revision = "e91f6a2c4b80"
down_revision = "c4d8e2a91f70"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "ml_lab_training_runs",
        sa.Column("worker_id", sa.String(length=160), nullable=True),
    )
    op.add_column(
        "ml_lab_training_runs",
        sa.Column("heartbeat_at", sa.DateTime(), nullable=True),
    )
    op.add_column(
        "ml_lab_training_runs",
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_index(
        "ix_ml_lab_training_runs_status_created_at",
        "ml_lab_training_runs",
        ["status", "created_at"],
    )


def downgrade():
    op.drop_index(
        "ix_ml_lab_training_runs_status_created_at",
        table_name="ml_lab_training_runs",
    )
    op.drop_column("ml_lab_training_runs", "attempts")
    op.drop_column("ml_lab_training_runs", "heartbeat_at")
    op.drop_column("ml_lab_training_runs", "worker_id")
