"""make AI Model Lab projects durable across sessions

Revision ID: c4d8e2a91f70
Revises: b72f4c91d6a3
Create Date: 2026-12-05
"""
from alembic import op
import sqlalchemy as sa


revision = "c4d8e2a91f70"
down_revision = "b72f4c91d6a3"
branch_labels = None
depends_on = None


def upgrade():
    # Existing project rows and their integer user_id ownership are preserved.
    # Ending/deleting a session must never delete a user's projects.
    op.drop_constraint(
        "ml_lab_projects_session_id_fkey",
        "ml_lab_projects",
        type_="foreignkey",
    )
    op.alter_column(
        "ml_lab_projects",
        "session_id",
        existing_type=sa.Integer(),
        nullable=True,
    )
    op.create_foreign_key(
        "fk_ml_lab_projects_session_id_ml_lab_sessions",
        "ml_lab_projects",
        "ml_lab_sessions",
        ["session_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade():
    bind = op.get_bind()
    orphaned = bind.execute(
        sa.text("SELECT COUNT(*) FROM ml_lab_projects WHERE session_id IS NULL")
    ).scalar_one()
    if orphaned:
        raise RuntimeError(
            "Cannot downgrade: durable AI Model Lab projects have NULL session_id"
        )
    op.drop_constraint(
        "fk_ml_lab_projects_session_id_ml_lab_sessions",
        "ml_lab_projects",
        type_="foreignkey",
    )
    op.alter_column(
        "ml_lab_projects",
        "session_id",
        existing_type=sa.Integer(),
        nullable=False,
    )
    op.create_foreign_key(
        "ml_lab_projects_session_id_fkey",
        "ml_lab_projects",
        "ml_lab_sessions",
        ["session_id"],
        ["id"],
        ondelete="CASCADE",
    )
