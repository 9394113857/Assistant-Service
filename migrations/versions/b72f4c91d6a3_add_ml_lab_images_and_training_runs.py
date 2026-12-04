"""add AI Model Lab images and training runs

Revision ID: b72f4c91d6a3
Revises: a41c9d7e2b60
Create Date: 2026-12-05
"""
from alembic import op
import sqlalchemy as sa


revision = "b72f4c91d6a3"
down_revision = "a41c9d7e2b60"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "ml_lab_images",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("project_id", sa.Integer(), nullable=False),
        sa.Column("class_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("storage_key", sa.String(length=500), nullable=False, unique=True),
        sa.Column("thumbnail_key", sa.String(length=500), nullable=False, unique=True),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=False),
        sa.Column("file_size", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["project_id"], ["ml_lab_projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["class_id"], ["ml_lab_classes.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_ml_lab_images_project_id", "ml_lab_images", ["project_id"])
    op.create_index("ix_ml_lab_images_class_id", "ml_lab_images", ["class_id"])
    op.create_index("ix_ml_lab_images_user_id", "ml_lab_images", ["user_id"])

    op.create_table(
        "ml_lab_training_runs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("project_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="queued"),
        sa.Column("progress", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("message", sa.String(length=500), nullable=False, server_default="Queued for training"),
        sa.Column("accuracy", sa.Float(), nullable=True),
        sa.Column("loss", sa.Float(), nullable=True),
        sa.Column("model_key", sa.String(length=500), nullable=True),
        sa.Column("class_names", sa.JSON(), nullable=False),
        sa.Column("metrics", sa.JSON(), nullable=False),
        sa.Column("error", sa.String(length=1000), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("started_at", sa.DateTime(), nullable=True),
        sa.Column("completed_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["project_id"], ["ml_lab_projects.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_ml_lab_training_runs_project_id", "ml_lab_training_runs", ["project_id"])
    op.create_index("ix_ml_lab_training_runs_user_id", "ml_lab_training_runs", ["user_id"])


def downgrade():
    op.drop_index("ix_ml_lab_training_runs_user_id", table_name="ml_lab_training_runs")
    op.drop_index("ix_ml_lab_training_runs_project_id", table_name="ml_lab_training_runs")
    op.drop_table("ml_lab_training_runs")
    op.drop_index("ix_ml_lab_images_user_id", table_name="ml_lab_images")
    op.drop_index("ix_ml_lab_images_class_id", table_name="ml_lab_images")
    op.drop_index("ix_ml_lab_images_project_id", table_name="ml_lab_images")
    op.drop_table("ml_lab_images")
