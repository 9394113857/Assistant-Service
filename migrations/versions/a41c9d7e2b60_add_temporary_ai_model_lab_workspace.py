"""add temporary AI Model Lab workspace

Revision ID: a41c9d7e2b60
Revises: 7c1f4a9b2d30
Create Date: 2026-12-04
"""
from alembic import op
import sqlalchemy as sa


revision = "a41c9d7e2b60"
down_revision = "7c1f4a9b2d30"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "ml_lab_sessions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="active"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("ended_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_ml_lab_sessions_user_id", "ml_lab_sessions", ["user_id"])
    op.create_index("ix_ml_lab_sessions_status", "ml_lab_sessions", ["status"])
    op.create_index("ix_ml_lab_sessions_expires_at", "ml_lab_sessions", ["expires_at"])

    op.create_table(
        "ml_lab_projects",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("session_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=False, server_default=""),
        sa.Column("task_type", sa.String(length=40), nullable=False, server_default="image_classification"),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="draft"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["session_id"], ["ml_lab_sessions.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_ml_lab_projects_session_id", "ml_lab_projects", ["session_id"])
    op.create_index("ix_ml_lab_projects_user_id", "ml_lab_projects", ["user_id"])

    op.create_table(
        "ml_lab_classes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("project_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=60), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["project_id"], ["ml_lab_projects.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("project_id", "name", name="uq_ml_lab_class_project_name"),
    )
    op.create_index("ix_ml_lab_classes_project_id", "ml_lab_classes", ["project_id"])
    op.create_index("ix_ml_lab_classes_user_id", "ml_lab_classes", ["user_id"])


def downgrade():
    op.drop_index("ix_ml_lab_classes_user_id", table_name="ml_lab_classes")
    op.drop_index("ix_ml_lab_classes_project_id", table_name="ml_lab_classes")
    op.drop_table("ml_lab_classes")
    op.drop_index("ix_ml_lab_projects_user_id", table_name="ml_lab_projects")
    op.drop_index("ix_ml_lab_projects_session_id", table_name="ml_lab_projects")
    op.drop_table("ml_lab_projects")
    op.drop_index("ix_ml_lab_sessions_expires_at", table_name="ml_lab_sessions")
    op.drop_index("ix_ml_lab_sessions_status", table_name="ml_lab_sessions")
    op.drop_index("ix_ml_lab_sessions_user_id", table_name="ml_lab_sessions")
    op.drop_table("ml_lab_sessions")
