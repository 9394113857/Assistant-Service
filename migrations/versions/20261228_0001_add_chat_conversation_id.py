"""add isolated conversation identifiers to chat sessions

Revision ID: 20261228_0001
Revises: f2a8c6d91e43
Create Date: 2026-12-28
"""
from alembic import op
import sqlalchemy as sa


revision = "20261228_0001"
down_revision = "f2a8c6d91e43"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "chat_sessions",
        sa.Column("conversation_id", sa.String(length=36), nullable=True),
    )
    op.create_index(
        "ix_chat_sessions_conversation_id",
        "chat_sessions",
        ["conversation_id"],
        unique=True,
    )


def downgrade():
    op.drop_index("ix_chat_sessions_conversation_id", table_name="chat_sessions")
    op.drop_column("chat_sessions", "conversation_id")
